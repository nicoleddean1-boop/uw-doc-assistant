"""Extraction tests. No real LLM is ever called: HTTP is intercepted by a mock transport."""

import json
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from uw_doc_assistant.config import load_config
from uw_doc_assistant.extract.llm import StructuredLLM
from uw_doc_assistant.extract.prompts import VARIANTS, system_prompt, user_message
from uw_doc_assistant.extract.run import extract_document, invalid_pages
from uw_doc_assistant.extract.schema import Extraction, ExtractionWithReasoning
from uw_doc_assistant.redact import RedactedDocument, RedactedPage

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "recorded_extraction.json").read_text())
ANSWER = {k: v for k, v in FIXTURE.items() if not k.startswith("_")}


def claude_cfg():
    cfg = load_config()
    cfg["llm"].update(provider="anthropic", model="claude-opus-5-6", effort="medium")
    return cfg


def fake_anthropic(answer: dict, stop_reason: str = "end_turn", sink: list | None = None):
    def handler(request: httpx2.Request) -> httpx2.Response:
        if sink is not None:
            sink.append({"url": str(request.url), "body": json.loads(request.content)})
        return httpx2.Response(
            200,
            json={
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": "claude-opus-5-6",
                "content": [{"type": "text", "text": json.dumps(answer)}],
                "stop_reason": stop_reason,
                "stop_sequence": None,
                "usage": {"input_tokens": 2000, "output_tokens": 700},
            },
        )

    return anthropic.Anthropic(
        api_key="not-a-real-key",
        base_url="https://api.anthropic.com",
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    )


@pytest.fixture
def doc():
    return RedactedDocument(
        doc_id="doc_x",
        pages=[
            RedactedPage(
                page_no=1,
                text="Patient <PERSON>\nHTN (since 2019)\ns/p appendectomy 2012",
                method="text",
            ),
            RedactedPage(
                page_no=2, text="Lisinopril 10 mg qd. BP 134/82. BMI 28.4.", method="text"
            ),
        ],
    )


def test_schema_accepts_fixture_and_rejects_bad_status():
    Extraction(**ANSWER)
    bad = json.loads(json.dumps(ANSWER))
    bad["diagnoses"][0]["status"] = "maybe"
    with pytest.raises(ValueError):
        Extraction(**bad)


def test_schema_has_no_keywords_claude_rejects():
    s = json.dumps(Extraction.model_json_schema())
    assert "nullable" not in s and "x-" not in s


def test_cot_variant_drops_reasoning():
    e = ExtractionWithReasoning(reasoning="two BP readings; repeat is current", **ANSWER)
    assert "reasoning" not in e.to_extraction().model_dump()


def test_prompts_and_page_markers():
    for v in VARIANTS:
        assert "return null" in system_prompt(v)
    assert "152/96" in system_prompt("few_shot")
    msg = user_message(["a", "b"])
    assert "=== PAGE 1 ===\na" in msg and "=== PAGE 2 ===\nb" in msg and "<document>" in msg


def test_anthropic_request_shape_and_parse(tmp_path, doc):
    sink = []
    llm = StructuredLLM(claude_cfg(), cache_dir=tmp_path, client=fake_anthropic(ANSWER, sink=sink))
    extraction, log = extract_document(llm, doc, "zero_shot")
    body = sink[0]["body"]
    assert sink[0]["url"].startswith("https://api.anthropic.com/v1/messages")
    assert body["model"] == "claude-opus-5-6"
    assert "temperature" not in body  # current Claude models reject sampling parameters
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default"
    assert extraction["blood_pressure"]["systolic"] == 134
    assert log["cost_usd"] == pytest.approx(2000 / 1e6 * 4 + 700 / 1e6 * 20)
    assert log["invalid_pages"] == 0


def test_cache_prevents_second_call(tmp_path, doc):
    sink = []
    llm = StructuredLLM(claude_cfg(), cache_dir=tmp_path, client=fake_anthropic(ANSWER, sink=sink))
    extract_document(llm, doc, "zero_shot")
    _, log = extract_document(llm, doc, "zero_shot")
    assert len(sink) == 1 and log["cached"] is True
    extract_document(llm, doc, "zero_shot", repeat=1)  # a consistency repeat is a new call
    assert len(sink) == 2


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_unusable_stop_reasons_give_no_extraction_and_are_not_cached(tmp_path, doc, stop):
    llm = StructuredLLM(claude_cfg(), cache_dir=tmp_path, client=fake_anthropic(ANSWER, stop))
    extraction, log = extract_document(llm, doc, "zero_shot")
    assert extraction is None and log["error"] == f"stop_reason={stop}"
    assert not list(tmp_path.glob("*.json"))


def test_openai_backend_sends_temperature_zero(tmp_path, doc):
    cfg = load_config()
    cfg["llm"].update(provider="openai", model="test-model")
    seen = {}

    def parse(**kw):
        seen.update(kw)
        msg = SimpleNamespace(parsed=kw["response_format"](**ANSWER), refusal=None)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=msg, finish_reason="stop")],
            model="test-model",
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50),
        )

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    extraction, log = extract_document(StructuredLLM(cfg, tmp_path, client=fake), doc, "few_shot")
    assert seen["temperature"] == 0 and log["temperature_sent"] == 0
    assert extraction["medications"][0]["name"] == "lisinopril"


def test_invalid_pages_counts_out_of_range():
    e = json.loads(json.dumps(ANSWER))
    e["bmi"]["source_page"] = 9
    assert invalid_pages(e, 2) == 1


def test_missing_key_is_a_clear_error(tmp_path, monkeypatch, doc):
    monkeypatch.setattr("uw_doc_assistant.extract.llm.get_api_key", lambda p: None)
    with pytest.raises(RuntimeError, match="No API key"):
        extract_document(StructuredLLM(claude_cfg(), tmp_path), doc, "zero_shot")
