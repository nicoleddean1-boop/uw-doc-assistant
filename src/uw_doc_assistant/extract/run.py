"""Run extraction over the redacted documents and save one JSON per document and prompt.

Only text from data/redacted/ is ever sent to the LLM.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from uw_doc_assistant.extract.llm import StructuredLLM
from uw_doc_assistant.extract.prompts import PROMPT_VERSION, system_prompt, user_message
from uw_doc_assistant.extract.schema import Extraction, ExtractionWithReasoning
from uw_doc_assistant.redact import RedactedDocument

CALL_LOG_FIELDS = [
    "doc_id",
    "prompt",
    "repeat",
    "prompt_version",
    "provider",
    "model_requested",
    "model_served",
    "stop_reason",
    "error",
    "input_tokens",
    "output_tokens",
    "latency_s",
    "cost_usd",
    "temperature_sent",
    "cached",
    "invalid_pages",
]


def load_redacted(redacted_dir: Path, doc_id: str) -> RedactedDocument:
    return RedactedDocument(**json.loads((redacted_dir / f"{doc_id}.json").read_text()))


def invalid_pages(extraction: dict, n_pages: int) -> int:
    """Count cited pages outside 1..n_pages (a cheap structural sanity check)."""
    pages = [d["source_page"] for d in extraction["diagnoses"] + extraction["medications"]]
    for k in ("bmi", "smoker_status", "blood_pressure"):
        if extraction.get(k):
            pages.append(extraction[k]["source_page"])
    for v in extraction["dates"].values():
        if v:
            pages.append(v["source_page"])
    return sum(not 1 <= p <= n_pages for p in pages)


def extract_document(
    llm: StructuredLLM, doc: RedactedDocument, variant: str, repeat: int = 0
) -> tuple[dict | None, dict]:
    schema = ExtractionWithReasoning if variant == "chain_of_thought" else Extraction
    res = llm.call(system_prompt(variant), user_message(doc.page_texts()), schema, repeat)
    extraction = None
    if res.parsed is not None:
        if variant == "chain_of_thought":
            extraction = ExtractionWithReasoning(**res.parsed).to_extraction()
            extraction = extraction.model_dump(mode="json")
        else:
            extraction = res.parsed
    log = {
        "doc_id": doc.doc_id,
        "prompt": variant,
        "repeat": repeat,
        "prompt_version": PROMPT_VERSION,
        "provider": llm.provider,
        "model_requested": res.model_requested,
        "model_served": res.model_served,
        "stop_reason": res.stop_reason,
        "error": res.error,
        "input_tokens": res.input_tokens,
        "output_tokens": res.output_tokens,
        "latency_s": res.latency_s,
        "cost_usd": res.cost_usd,
        "temperature_sent": res.temperature_sent,
        "cached": res.cached,
        "invalid_pages": invalid_pages(extraction, len(doc.pages)) if extraction else None,
    }
    return extraction, {**log, "reasoning": (res.parsed or {}).get("reasoning")}


def run_extraction(
    cfg: dict,
    root: Path,
    variant: str,
    doc_ids: list[str] | None = None,
    repeat: int = 0,
    llm: StructuredLLM | None = None,
) -> list[dict]:
    p = cfg["paths"]
    redacted = root / p["redacted_dir"]
    out_dir = root / p["extractions_dir"] / f"{variant}_r{repeat}"
    out_dir.mkdir(parents=True, exist_ok=True)
    llm = llm or StructuredLLM(cfg, cache_dir=root / p["cache_dir"])
    ids = doc_ids or sorted(f.stem for f in redacted.glob("doc_*.json"))
    logs = []
    for doc_id in ids:
        doc = load_redacted(redacted, doc_id)
        extraction, log = extract_document(llm, doc, variant, repeat)
        (out_dir / f"{doc_id}.json").write_text(
            json.dumps({"extraction": extraction, "meta": log}, indent=2) + "\n"
        )
        logs.append(log)
    log_path = root / p["reports_dir"] / "llm_calls.csv"
    new = not log_path.exists()
    with open(log_path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CALL_LOG_FIELDS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(logs)
    return logs
