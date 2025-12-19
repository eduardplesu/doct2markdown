FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY di_layout_to_markdown.py /app/di_layout_to_markdown.py

# Default entrypoint is overridden by docker compose (but kept for convenience)
ENTRYPOINT ["python", "/app/di_layout_to_markdown.py"]
