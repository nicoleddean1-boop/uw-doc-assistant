"""End-to-end processing of one PDF: ingest/OCR -> redact -> extract -> rules -> summary.

Used by `uw-doc run` and the Streamlit app. Only redacted text ever reaches the LLM.
"""

from __future__ import annotations

from pathlib import Path

from uw_doc_assistant.config import ROOT
from uw_doc_assistant.evaluation.grounding import ground_extraction, mark_ocr_uncertain
from uw_doc_assistant.extract.llm import StructuredLLM
from uw_doc_assistant.extract.run import extract_document
from uw_doc_assistant.ingest import ingest_pdf
from uw_doc_assistant.redact import redact_document
from uw_doc_assistant.rules import evaluate_rules, flags_as_dicts
from uw_doc_assistant.summary import check_citations, summarize

MAX_PAGES = 10  # guard for the live demo: refuse anything larger than a short report


def process_pdf(
    pdf_path: Path,
    cfg: dict,
    variant: str | None = None,
    with_summary: bool = True,
    llm: StructuredLLM | None = None,
    root: Path = ROOT,
) -> dict:
    variant = variant or cfg["llm"]["prompt"]
    o = cfg["ocr"]
    doc = ingest_pdf(pdf_path, o["dpi"], o["lang"], o["preprocess"])
    if len(doc.pages) > MAX_PAGES:
        raise ValueError(f"{len(doc.pages)} pages; this demo accepts at most {MAX_PAGES}.")
    red = redact_document(doc, cfg["redaction"]["score_threshold"])
    llm = llm or StructuredLLM(cfg, cache_dir=root / cfg["paths"]["cache_dir"])
    extraction, ext_log = extract_document(llm, red, variant)
    result = {
        "doc_id": doc.doc_id,
        "pages": [
            {
                "page_no": p.page_no,
                "method": p.method,
                "ocr_confidence": p.ocr_confidence,
                "redacted_text": r.text,
                "pii_removed": len(r.spans),
            }
            for p, r in zip(doc.pages, red.pages, strict=True)
        ],
        "extraction": extraction,
        "extraction_meta": ext_log,
        "grounding": ground_extraction(extraction, red.page_texts()) if extraction else [],
        "flags": flags_as_dicts(evaluate_rules(extraction)) if extraction else [],
        "summary": None,
    }
    if with_summary:
        summary, sum_log = summarize(llm, red)
        result["summary"] = summary
        result["summary_meta"] = sum_log
        result["citation_check"] = check_citations(summary, red) if summary else None
    mark_ocr_uncertain(result["grounding"], [p.low_conf_tokens for p in red.pages])
    cost = ext_log["cost_usd"] + (result.get("summary_meta") or {}).get("cost_usd", 0.0)
    result["cost_usd"] = round(cost, 6)
    return result
