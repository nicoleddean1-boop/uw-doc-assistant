"""Measure OCR quality on the scanned documents, against the clean PDF each scan was made from.

Per page we report:
- CER / WER: character / word error rate = edit distance / length of the clean text.
- Evidence recall: share of labelled spans (facts and traps) on that page that can still be
  found in the OCR text, exactly or fuzzily (rapidfuzz partial_ratio >= 90).
The last metric matters most: if a fact's words are garbled, extraction cannot recover them.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pdfplumber
from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from uw_doc_assistant.ingest import Document
from uw_doc_assistant.labels import DocLabel

FUZZY_THRESHOLD = 90


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def cer(ref: str, hyp: str) -> float:
    ref, hyp = norm(ref), norm(hyp)
    return Levenshtein.distance(ref, hyp) / max(len(ref), 1)


def wer(ref: str, hyp: str) -> float:
    r, h = norm(ref).split(), norm(hyp).split()
    return Levenshtein.distance(r, h) / max(len(r), 1)


def label_spans(label: DocLabel) -> list[tuple[str, str, int]]:
    """(kind, span, page) for every fact and trap in a label."""
    f = label.facts
    out = [("diagnosis", d.evidence, d.source_page) for d in f.diagnoses]
    out += [("medication", m.evidence, m.source_page) for m in f.medications]
    for name, obj in [
        ("bmi", f.bmi),
        ("smoker_status", f.smoker_status),
        ("blood_pressure", f.blood_pressure),
        ("exam_date", f.dates.exam_date),
        ("report_date", f.dates.report_date),
    ]:
        if obj is not None:
            out.append((name, obj.evidence, obj.source_page))
    out += [(f"trap:{d.kind}", d.text, d.source_page) for d in label.distractors]
    return out


def span_found(span: str, page_text: str) -> tuple[bool, bool]:
    """(exact match, fuzzy match) of a span in page text, case-insensitive."""
    s, t = norm(span).lower(), norm(page_text).lower()
    exact = s in t
    return exact, exact or fuzz.partial_ratio(s, t) >= FUZZY_THRESHOLD


def evaluate_ocr(
    docs: list[Document], labels_dir: Path, clean_dir: Path, out_csv: Path
) -> list[dict]:
    rows = []
    for doc in docs:
        label = DocLabel(**json.loads((labels_dir / f"{doc.doc_id}.json").read_text()))
        with pdfplumber.open(clean_dir / f"{doc.doc_id}.pdf") as pdf:
            clean_pages = [p.extract_text() or "" for p in pdf.pages]
        spans = label_spans(label)
        for page in doc.pages:
            ref = clean_pages[page.page_no - 1]
            on_page = [s for s in spans if s[2] == page.page_no]
            found = [span_found(s[1], page.text) for s in on_page]
            missed = [s[1] for s, (_, fz) in zip(on_page, found, strict=True) if not fz]
            rows.append(
                {
                    "doc_id": doc.doc_id,
                    "page": page.page_no,
                    "method": page.method,
                    "ocr_confidence": page.ocr_confidence,
                    "low_conf_words": page.low_conf_words,
                    "cer": round(cer(ref, page.text), 4),
                    "wer": round(wer(ref, page.text), 4),
                    "n_spans": len(on_page),
                    "spans_exact": sum(e for e, _ in found),
                    "spans_fuzzy": sum(fz for _, fz in found),
                    "missed_spans": " | ".join(missed),
                }
            )
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rows


def summarise(rows: list[dict]) -> dict[str, dict]:
    out = {}
    for method in ("text", "ocr"):
        r = [x for x in rows if x["method"] == method]
        if not r:
            continue
        n = sum(x["n_spans"] for x in r)
        out[method] = {
            "pages": len(r),
            "mean_cer": round(sum(x["cer"] for x in r) / len(r), 4),
            "mean_wer": round(sum(x["wer"] for x in r) / len(r), 4),
            "span_recall_exact": round(sum(x["spans_exact"] for x in r) / max(n, 1), 3),
            "span_recall_fuzzy": round(sum(x["spans_fuzzy"] for x in r) / max(n, 1), 3),
            "n_spans": n,
        }
        if method == "ocr":
            out[method]["mean_confidence"] = round(sum(x["ocr_confidence"] for x in r) / len(r), 1)
    return out


def run_ocr_study(cfg: dict, root: Path) -> dict:
    """Ingest everything (with the configured preprocessing) and compare raw vs cleaned OCR.

    Writes reports/ocr_quality.csv (per page, both settings) and returns the summaries.
    """
    from uw_doc_assistant.ingest import ingest_dir, ingest_pdf

    p = cfg["paths"]
    raw, labels = root / p["raw_dir"], root / p["labels_dir"]
    o = cfg["ocr"]
    docs = ingest_dir(raw, root / p["processed_dir"], o["dpi"], o["lang"], o["preprocess"])
    scans = [d for d in docs if d.any_ocr]
    other = [
        ingest_pdf(raw / f"{d.doc_id}.pdf", o["dpi"], o["lang"], not o["preprocess"]) for d in scans
    ]
    tmp = root / p["reports_dir"] / ".ocr_tmp.csv"
    rows_cfg = evaluate_ocr(docs, labels, raw / "clean", tmp)
    rows_other = evaluate_ocr(other, labels, raw / "clean", tmp)
    tmp.unlink()
    for r in rows_cfg:
        r["preprocess"] = o["preprocess"] if r["method"] == "ocr" else None
    for r in rows_other:
        r["preprocess"] = not o["preprocess"]
    rows = rows_cfg + [r for r in rows_other if r["method"] == "ocr"]
    out_csv = root / p["reports_dir"] / "ocr_quality.csv"
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return {
        "text_pages": summarise([r for r in rows if r["method"] == "text"]).get("text"),
        "ocr_raw": summarise([r for r in rows if r["preprocess"] is False]).get("ocr"),
        "ocr_preprocessed": summarise([r for r in rows if r["preprocess"] is True]).get("ocr"),
    }
