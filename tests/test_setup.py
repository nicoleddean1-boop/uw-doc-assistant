import shutil

from uw_doc_assistant.config import get_api_key, load_config


def test_config_loads():
    cfg = load_config()
    assert cfg["seed"] == 42
    assert cfg["llm"]["temperature"] == 0
    assert cfg["llm"]["provider"] in {"anthropic", "openai"}


def test_missing_key_returns_none(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("uw_doc_assistant.config.load_dotenv", lambda *a, **k: None)
    assert get_api_key("openai") is None


def test_tesseract_installed():
    assert shutil.which("tesseract") is not None
