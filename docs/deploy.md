# Running, deploying and testing (phase 7)

**All data is synthetic. Never upload real patient documents.**

## Command line
```bash
uv run uw-doc generate                      # 15 synthetic PDFs + labels
uv run uw-doc run                           # whole corpus: OCR -> redact -> extract -> rules + summary
uv run uw-doc run --pdf docs/samples/doc_04.pdf   # one PDF end to end, prints JSON (calls the LLM)
uv run uw-doc evaluate [--run-missing] [--judge]  # phase 6 results, figures
```
Steps can also be run one by one: `ingest`, `redact`, `extract --prompt ...`, `summarize`.

## Streamlit app (`app/streamlit_app.py`)
- **Demo tab:** the 15 synthetic reports with saved AI results; facts with quotes and page
  numbers, risk flags, summary, the redacted text with quotes highlighted, the original page
  image, and the score against the answer key. **No API calls, no cost.**
- **Live tab:** upload a synthetic PDF (≤ 10 pages, ≤ 5 MB); the full pipeline runs and only
  redacted text is sent to the LLM. Off unless `APP_PASSWORD` and `OPENAI_API_KEY` are set.
- **Evaluation tab:** the phase 6 table, figures and consistency result.

Local run: `uv run streamlit run app/streamlit_app.py`. For live mode locally, copy
`.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` (git-ignored) and fill it in.

## Deploy on Streamlit Community Cloud (no installs needed)
The app is deployed at **https://uw-doc-assistant.streamlit.app/**. To deploy your own copy:

1. Go to **https://share.streamlit.io** and sign in with GitHub. Allow access to the
   `uw-doc-assistant` repository (private repositories work once you grant access).
2. **Create app** → repository `nicoleddean1-boop/uw-doc-assistant`, branch `main`,
   main file path **`app/streamlit_app.py`**.
3. **Advanced settings** → Python version **3.12** → **Secrets**: paste
   ```toml
   OPENAI_API_KEY = "sk-..."
   APP_PASSWORD = "a-password-you-choose"
   ```
4. **Deploy.** Dependencies come from `requirements.txt` and the system package from
   `packages.txt` (Tesseract OCR). The first start takes several minutes (the spaCy model is
   ~400 MB) and generates the synthetic PDFs once.

Notes:
- The full pipeline peaked at about **850 MB** of memory in testing (the spaCy NER model is most
  of it), so the app needs about 1 GB. If it is stopped for memory, live mode is the cause;
  demo mode needs far less.
- Live mode spends from your OpenAI account (about $0.003 per report with `gpt-4.1-mini`). The
  password and a spend limit on the key keep it safe; demo mode never spends.
- Never put keys in the repository. Secrets live only in Streamlit's Secrets page, `.env` or
  the environment.

## Docker
```bash
docker build -t uw-doc-assistant .

# Demo mode (saved results, no API key needed)
docker run --rm -p 8501:8501 uw-doc-assistant
# open http://localhost:8501

# Live mode: put the secrets in a local .env file, one per line, with no quotes:
#   OPENAI_API_KEY=sk-...
#   APP_PASSWORD=choose-a-password
docker run --rm -p 8501:8501 --env-file .env uw-doc-assistant
```
- `.env` is listed in `.dockerignore`, so secrets are never copied into the image; they are passed
  only at run time. `--env-file` keeps the key out of the shell history (unlike `-e KEY=...`).
- Docker does **not** strip quotes in an env file: `APP_PASSWORD="abc"` makes the password `"abc"`
  with the quotes. Write values without quotes.
- The app reads `APP_PASSWORD` and `OPENAI_API_KEY` from the environment first, then from Streamlit
  secrets.
- All locked dependencies have Linux arm64 wheels, so the image also builds on Apple-silicon Macs.

Status: **built and run on macOS (Apple silicon, Docker Desktop)**: the image built and the app
started at http://localhost:8501. The cloud development session could not build it (its network
blocks the Debian package server needed for `apt-get install tesseract-ocr`), but the same steps
minus apt were checked there: a clean copy with `data/raw` and `data/processed` removed,
`uv sync --frozen --no-dev`, `uw-doc generate` (labels identical to the committed ones), then the
app: doc_04 demo, page images, password box and Evaluation tab all correct. The public live demo
runs on Streamlit Community Cloud, not Docker.

## Continuous integration (`.github/workflows/ci.yml`)
On every push and pull request: install Tesseract, `uv sync`, `ruff check`, `ruff format --check`,
`pytest`. CI has **no API keys**, and an autouse test fixture removes any key, so a test can never
call a real LLM. LLM behaviour is tested with recorded/mocked responses. The Streamlit app is
smoke-tested in demo mode with `streamlit.testing`.
