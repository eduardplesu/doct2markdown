import argparse
import mimetypes
import os
import re
import sys
import time
from pathlib import Path
from typing import Optional, Dict, Any

import requests

# Defaults aligned with Document Intelligence v4.0 GA.
DEFAULT_API_VERSION = os.getenv("DI_API_VERSION", "2024-11-30")
DEFAULT_MODEL_ID = os.getenv("DI_MODEL_ID", "prebuilt-layout")


def guess_content_type(file_path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(file_path))
    if mime:
        return mime
    ext = file_path.suffix.lower()
    return {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
        ".bmp": "image/bmp",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".html": "text/html",
        ".htm": "text/html",
    }.get(ext, "application/octet-stream")


def build_headers(api_key: Optional[str]) -> Dict[str, str]:
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Ocp-Apim-Subscription-Key"] = api_key
    return headers


def post_analyze(
    endpoint: str,
    api_version: str,
    model_id: str,
    file_path: Path,
    api_key: Optional[str],
    output_content_format: str = "markdown",
    timeout_sec: int = 60,
) -> str:
    url = (
        f"{endpoint.rstrip('/')}"
        f"/documentintelligence/documentModels/{model_id}:analyze"
        f"?api-version={api_version}"
        f"&outputContentFormat={output_content_format}"
    )

    headers = build_headers(api_key)
    headers["Content-Type"] = guess_content_type(file_path)

    resp = requests.post(url, headers=headers, data=file_path.read_bytes(), timeout=timeout_sec)
    if resp.status_code != 202:
        raise RuntimeError(f"Analyze POST failed: {resp.status_code}\n{resp.text}")

    op_loc = resp.headers.get("Operation-Location") or resp.headers.get("operation-location")
    if not op_loc:
        raise RuntimeError("Missing Operation-Location header in response.")
    return op_loc


def poll_result(
    operation_location: str,
    api_key: Optional[str],
    timeout_sec: int = 60,
    poll_interval_sec: float = 1.0,
    max_wait_sec: int = 180,
) -> Dict[str, Any]:
    headers = build_headers(api_key)
    start = time.time()
    last_status = None

    while True:
        resp = requests.get(operation_location, headers=headers, timeout=timeout_sec)
        if resp.status_code != 200:
            raise RuntimeError(f"Polling failed: {resp.status_code}\n{resp.text}")

        payload = resp.json()
        status = payload.get("status")

        if status != last_status:
            print(f"Status: {status}")
            last_status = status

        if status == "succeeded":
            return payload
        if status in ("failed", "canceled"):
            raise RuntimeError(f"Analysis did not succeed.\n{resp.text}")

        if (time.time() - start) > max_wait_sec:
            raise TimeoutError(f"Timed out after {max_wait_sec}s waiting for analysis to finish.")

        time.sleep(poll_interval_sec)


def save_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description="Layout 4.0 container: local file -> Markdown.")
    p.add_argument("--file", required=True, help="Local file path to analyze (PDF/image/DOCX/etc.)")
    p.add_argument("--endpoint", default=os.getenv("DI_ENDPOINT", "http://localhost:5000"), help="Container base URL")
    p.add_argument("--api-key", default=os.getenv("DI_API_KEY"), help="API key (if required by your setup)")
    p.add_argument("--api-version", default=DEFAULT_API_VERSION, help="API version (default: 2024-11-30)")
    p.add_argument("--model-id", default=DEFAULT_MODEL_ID, help="Model id (default: prebuilt-layout)")
    p.add_argument("--out-md", default="output.md", help="Output Markdown file path")
    p.add_argument("--timeout-sec", type=int, default=60, help="HTTP timeout in seconds")
    p.add_argument("--max-wait-sec", type=int, default=180, help="Max time to wait for analysis")

    args = p.parse_args()

    file_path = Path(args.file)
    if not file_path.exists():
        print(f"File not found: {file_path}", file=sys.stderr)
        sys.exit(2)

    op_loc = post_analyze(
        endpoint=args.endpoint,
        api_version=args.api_version,
        model_id=args.model_id,
        file_path=file_path,
        api_key=args.api_key,
        output_content_format="markdown",
        timeout_sec=args.timeout_sec,
    )
    print(f"Operation-Location: {op_loc}")

    result = poll_result(
        operation_location=op_loc,
        api_key=args.api_key,
        timeout_sec=args.timeout_sec,
        max_wait_sec=args.max_wait_sec,
    )

    analyze_result = result.get("analyzeResult", {})
    markdown = analyze_result.get("content", "")

    if not markdown:
        print("Warning: analyzeResult.content is empty. Verify outputContentFormat=markdown is supported.", file=sys.stderr)

    out_md = Path(args.out_md)
    save_text(out_md, markdown)
    print(f"Wrote Markdown: {out_md}")

    pages = analyze_result.get("pages", [])
    paragraphs = analyze_result.get("paragraphs", [])
    tables = analyze_result.get("tables", [])
    print(f"Summary: pages={len(pages)}, paragraphs={len(paragraphs)}, tables={len(tables)}")
    print("Look inside Markdown for: <!-- PageBreak -->, <!-- PageHeader=... -->, <!-- PageFooter=... -->, <table>...</table>, ☒/☐")


if __name__ == "__main__":
    main()
