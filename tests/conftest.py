import pytest

from uw_doc_assistant.config import load_config
from uw_doc_assistant.synth.generate import generate


@pytest.fixture(scope="session")
def small_corpus(tmp_path_factory):
    """Four freshly generated documents (one per template, one scanned) in a temp folder."""
    root = tmp_path_factory.mktemp("corpus")
    cfg = load_config()
    cfg["data"]["n_documents"], cfg["data"]["n_scans"] = 4, 1
    return root, generate(cfg, root=root)  # generate() raises if any span is off its page


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Tests must never call a real LLM: remove every key, so a missing mock fails loudly."""
    for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr("uw_doc_assistant.extract.llm.get_api_key", lambda provider: None)
