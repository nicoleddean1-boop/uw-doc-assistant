# uw-doc-assistant: Streamlit demo + CLI. All data is synthetic.
# Build:  docker build -t uw-doc-assistant .
# Run:    docker run --rm -p 8501:8501 uw-doc-assistant                    (demo mode)
#         docker run --rm -p 8501:8501 --env-file .env uw-doc-assistant   (live mode)
#         (.env: KEY=value lines, no quotes; secrets only at run time, never baked into the image)
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "uv>=0.11,<0.12"
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN uv sync --frozen --no-dev \
    && uv run uw-doc generate

EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["uv", "run", "--no-sync", "streamlit", "run", "app/streamlit_app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
