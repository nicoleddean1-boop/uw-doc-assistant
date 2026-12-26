"""Grounding check and trap detection. No LLM involved.

Grounding: an extracted fact is *grounded* when (1) its evidence quote appears in the redacted
text that was sent to the model, and (2) the extracted value can be read from that quote
(the BP numbers, the BMI number, the drug name and dose, a name or synonym of the diagnosis, the
date in any common format). Anything else counts as a hallucination. A quote that exists but on
a different page than cited is grounded but has a wrong citation (reported separately).

What it cannot catch (by design): a value that really is in the text but is the wrong answer,
e.g. an OCR error ('400meg'), an old dose, a pre-rest BP. Those are caught by comparing with the
truth (metrics.py) and are classified here as traps when they match a labelled distractor.
"""

from __future__ import annotations

import re
from datetime import date

from rapidfuzz import fuzz

from uw_doc_assistant.normalize import SYNONYMS, canonical_condition, canonical_drug


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def iter_facts(extraction: dict):
    """Yield (field, fact) for every extracted fact."""
    for d in extraction["diagnoses"]:
        yield "diagnoses", d
    for m in extraction["medications"]:
        yield "medications", m
    for k in ("bmi", "blood_pressure", "smoker_status"):
        if extraction.get(k):
            yield k, extraction[k]
    for k, v in extraction["dates"].items():
        if v:
            yield k, v


def _date_forms(iso: str) -> list[str]:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return [iso]
    forms = {
        d.isoformat(),
        d.strftime("%m/%d/%Y"),
        d.strftime("%d/%m/%Y"),
        d.strftime("%d %b %Y"),
        d.strftime("%d %B %Y"),
        d.strftime("%B %d, %Y"),
        d.strftime("%b %d, %Y"),
    }
    forms |= {f.replace(" 0", " ").lstrip("0") for f in list(forms)}
    return [f.lower() for f in forms]


def value_in_evidence(fieldname: str, fact: dict) -> bool:
    ev = norm(fact["evidence"])
    if fieldname == "blood_pressure":
        return f"{fact['systolic']}/{fact['diastolic']}" in ev
    if fieldname == "bmi":
        v = float(fact["value"])
        return any(s in ev for s in {f"{v:.1f}", f"{v:g}"})
    if fieldname == "medications":
        name_ok = canonical_drug(fact["name"]) in ev or fact["name"].lower() in ev
        dose = fact.get("dose")
        num = re.match(r"\d+(?:\.\d+)?", dose.strip()) if dose else None
        return name_ok and (num is None or num.group(0) in ev)
    if fieldname == "diagnoses":
        canon = canonical_condition(fact["name"])
        names = {fact["name"].lower(), canon} | {k for k, v in SYNONYMS.items() if v == canon}
        return any(re.search(rf"(?<![a-z]){re.escape(n)}(?![a-z])", ev) for n in names)
    if fieldname in ("exam_date", "report_date"):
        return any(f in ev for f in _date_forms(fact["value"]))
    return True  # smoker_status: a categorical judgement; the quote itself must exist


def ground_extraction(extraction: dict, page_texts: list[str]) -> list[dict]:
    pages = [norm(t) for t in page_texts]
    whole = " ".join(pages)
    out = []
    for fieldname, fact in iter_facts(extraction):
        ev = norm(fact["evidence"])
        found = bool(ev) and ev in whole
        p = fact["source_page"]
        page_ok = 1 <= p <= len(pages) and bool(ev) and ev in pages[p - 1]
        val_ok = value_in_evidence(fieldname, fact)
        out.append(
            {
                "field": fieldname,
                "evidence": fact["evidence"],
                "source_page": p,
                "evidence_found": found,
                "page_ok": page_ok,
                "value_in_evidence": val_ok,
                "grounded": found and val_ok,
            }
        )
    return out


def trap_kind(fp: dict, distractors: list[dict]) -> str | None:
    """If a false positive comes from a labelled distractor, return the distractor's kind."""
    ev = norm(fp.get("evidence", ""))
    text_kinds = ("negation", "family_history", "old_dose", "planned_dose")
    for d in distractors:
        text = norm(d["text"])
        if fp["field"] == "blood_pressure" and d["kind"] == "superseded_bp":
            hit = f"{fp['systolic']}/{fp['diastolic']}" in text
        elif fp["field"] == "bmi" and d["kind"] == "superseded_bmi":
            hit = f"{float(fp['value']):.1f}" in text
        elif fp["field"] in ("diagnoses", "medications") and d["kind"] in text_kinds:
            hit = bool(ev) and (ev in text or text in ev or fuzz.partial_ratio(ev, text) >= 90)
        else:
            hit = False
        if hit:
            return d["kind"]
    return None


def mark_ocr_uncertain(grounding: list[dict], low_conf_tokens_per_page: list[list[str]]) -> None:
    """Add `ocr_uncertain` to each grounding row: its quote contains a word that OCR read with low
    confidence on the cited page (e.g. '400mcg' at confidence 23). Only words with a digit count:
    a doubtful number matters, a doubtful quote mark does not. Such facts must be checked against
    the page image by a person."""
    for r in grounding:
        p = r["source_page"]
        toks = low_conf_tokens_per_page[p - 1] if 1 <= p <= len(low_conf_tokens_per_page) else []
        words = set(re.findall(r"\S+", norm(r["evidence"])))
        r["ocr_uncertain"] = any(
            norm(t) in words or norm(t) in norm(r["evidence"])
            for t in toks
            if any(ch.isdigit() for ch in t)
        )
