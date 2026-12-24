# uw-doc-assistant: Streamlit demo + CLI. All data is synthetic.
# Build:  docker build -t uw-doc-assistant .
# Run:    docker run -p 8501:8501 -e OPENAI_API_KEY=... -e APP_PASSWORD=... uw-doc-assistant
#         (keys only as environment variables at run time, never baked into the image)
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "uv>=0.11,<0.12"
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --extra openai --no-install-project
COPY . .
RUN uv sync --frozen --no-dev --extra openai \
    && uv run uw-doc generate

EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["uv", "run", "--no-sync", "streamlit", "run", "app/streamlit_app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
