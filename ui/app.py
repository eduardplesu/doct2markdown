import os
import re
import shutil
import time
import uuid
from pathlib import Path

import requests
import streamlit as st

# ---- Config from env (set in compose.yaml) ----
DI_ENDPOINT = os.getenv("DI_ENDPOINT", "http://localhost:5000")
DI_API_KEY = os.getenv("DI_API_KEY")
DI_API_VERSION = os.getenv("DI_API_VERSION", "2024-11-30")
DI_MODEL_ID = os.getenv("DI_MODEL_ID", "prebuilt-layout")

DATA_ROOT = Path("/data/jobs")


def _headers():
    h = {"Accept": "application/json"}
    if DI_API_KEY:
        h["Ocp-Apim-Subscription-Key"] = DI_API_KEY
    return h


def sanitize_for_preview(md: str) -> str:
    """
    DI markdown includes HTML tables (<table>...</table>) and HTML comments
    for headers/footers/page numbers (<!-- PageHeader="..." -->).
    Streamlit can render HTML if unsafe_allow_html=True.
    We remove the comments ONLY for preview to avoid weird artifacts.
    """
    md = re.sub(r"<!--.*?-->", "", md, flags=re.DOTALL)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def analyze_to_markdown(file_bytes: bytes, content_type: str, timeout_sec: int, max_wait_sec: int) -> str:
    url = (
        f"{DI_ENDPOINT.rstrip('/')}"
        f"/documentintelligence/documentModels/{DI_MODEL_ID}:analyze"
        f"?api-version={DI_API_VERSION}"
        f"&outputContentFormat=markdown"
    )

    h = _headers()
    h["Content-Type"] = content_type or "application/octet-stream"

    # POST analyze (async)
    r = requests.post(url, headers=h, data=file_bytes, timeout=timeout_sec)
    if r.status_code != 202:
        raise RuntimeError(f"Analyze POST failed: {r.status_code}\n{r.text}")

    op_loc = r.headers.get("Operation-Location") or r.headers.get("operation-location")
    if not op_loc:
        raise RuntimeError("Missing Operation-Location header in response.")

    # Poll
    start = time.time()
    last_status = None
    while True:
        pr = requests.get(op_loc, headers=_headers(), timeout=timeout_sec)
        if pr.status_code != 200:
            raise RuntimeError(f"Polling failed: {pr.status_code}\n{pr.text}")

        payload = pr.json()
        status = payload.get("status")

        if status != last_status:
            last_status = status

        if status == "succeeded":
            return payload.get("analyzeResult", {}).get("content", "") or ""
        if status in ("failed", "canceled"):
            raise RuntimeError(f"Analysis {status}:\n{pr.text}")

        if time.time() - start > max_wait_sec:
            raise TimeoutError(f"Timed out after {max_wait_sec}s waiting for analysis to finish.")

        time.sleep(1)


def ensure_session_state():
    st.session_state.setdefault("job_id", None)
    st.session_state.setdefault("filename", "")
    st.session_state.setdefault("markdown", "")


def clear_job(job_id: str | None):
    if not job_id:
        return
    job_dir = DATA_ROOT / job_id
    if job_dir.exists():
        shutil.rmtree(job_dir, ignore_errors=True)


def clear_all_jobs():
    if DATA_ROOT.exists():
        shutil.rmtree(DATA_ROOT, ignore_errors=True)
    DATA_ROOT.mkdir(parents=True, exist_ok=True)


# ---- UI ----
st.set_page_config(page_title="Layout → Markdown", layout="wide")
ensure_session_state()

st.title("Document Intelligence Layout → Markdown")
st.caption("Upload → Convert → Preview → Download → Clean")

with st.sidebar:
    st.subheader("Cleanup")
    if st.button("🧹 Clear current job", use_container_width=True):
        clear_job(st.session_state.job_id)
        st.session_state.job_id = None
        st.session_state.filename = ""
        st.session_state.markdown = ""
        st.rerun()

    if st.button("🔥 Clear ALL jobs", use_container_width=True):
        clear_all_jobs()
        st.session_state.job_id = None
        st.session_state.filename = ""
        st.session_state.markdown = ""
        st.rerun()

uploaded = st.file_uploader(
    "Upload a document (PDF, JPG, PNG, DOCX, etc.)",
    type=None,
    accept_multiple_files=False,
)

col1, col2 = st.columns([1, 1])

with col1:
    process = st.button(
        "⚙️ Convert to Markdown",
        type="primary",
        use_container_width=True,
        disabled=(uploaded is None),
    )

with col2:
    show_metadata = st.checkbox("Show header/footer comments in preview", value=False)

# Process
if process and uploaded is not None:
    job_id = uuid.uuid4().hex
    st.session_state.job_id = job_id
    st.session_state.filename = uploaded.name

    job_dir = DATA_ROOT / job_id
    in_dir = job_dir / "input"
    out_dir = job_dir / "output"
    in_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Save input
    (in_dir / uploaded.name).write_bytes(uploaded.getvalue())

    with st.spinner("Processing with Layout model…"):
        md = analyze_to_markdown(
            file_bytes=uploaded.getvalue(),
            content_type=uploaded.type or "application/octet-stream",
            timeout_sec=300,
            max_wait_sec=600,
        )

    st.session_state.markdown = md
    (out_dir / "output.md").write_text(md, encoding="utf-8")

    st.success("Conversion complete.")

st.divider()

# Download (created AFTER state update => works immediately)
st.subheader("Download")
st.download_button(
    "⬇️ Download Markdown",
    data=(st.session_state.markdown or "").encode("utf-8"),
    file_name=(Path(st.session_state.filename).stem or "output") + ".md",
    mime="text/markdown",
    disabled=not bool(st.session_state.markdown),
)

st.divider()

# Preview
st.subheader("Preview")
if st.session_state.markdown:
    preview_md = st.session_state.markdown if show_metadata else sanitize_for_preview(st.session_state.markdown)
    # Allow HTML to render DI's HTML tables (<table>...</table>)
    st.markdown(preview_md, unsafe_allow_html=True)
else:
    st.info("Upload a file and click **Convert to Markdown**.")
