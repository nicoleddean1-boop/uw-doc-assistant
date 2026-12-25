"""Measure redaction against the PII written into each synthetic document.

- Leak rate (1 - recall): share of PII items still present after redaction. Names are checked
  token by token; addresses component by component; phone numbers by their last 7 digits.
  Items of 8+ characters also count as leaked on a fuzzy match (partial_ratio >= 90).
  Address parts are also leaked when 2+ of their distinctive tokens (house/flat numbers, street
  words) appear together on one line: this catches partial leaks after OCR damage, e.g.
  "010 <PERSON> Union Apt. 333" (added after the live-app test found that leak).
- Precision: share of redacted spans that really were PII (the rest is over-redaction).
- Clinical content kept: share of labelled fact and trap spans that were findable before
  redaction and are still findable after it. Anything lost here hurts extraction.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from rapidfuzz import fuzz

from uw_doc_assistant.labels import DocLabel
from uw_doc_assistant.ocr_quality import label_spans, norm, span_found
from uw_doc_assistant.synth.render import DATE_STYLES

TITLES = {"Dr", "Mr", "Mrs", "Ms", "Miss", "MD", "PhD", "DDS", "DVM", "Jr.", "Sr.", "II", "III"}
FIELDS = [
    "patient_name",
    "physician_name",
    "clinic_name",
    "dob",
    "address",
    "clinic_address",
    "phone",
    "clinic_phone",
    "mrn",
    "policy_number",
]


def name_tokens(name: str) -> list[str]:
    toks = [t.strip(",.") for t in name.split()]
    out = []
    for t in toks:
        if t in TITLES or len(t) < 3:
            continue
        out.append(t)
        if "-" in t:
            out.extend(p for p in t.split("-") if len(p) >= 3)
    return out


def pii_items(label: DocLabel) -> list[tuple[str, str]]:
    """(field, string) pairs that must not survive redaction."""
    p = label.pii
    items = [("patient_name", t) for t in name_tokens(p.patient_name)]
    items += [("physician_name", t) for t in name_tokens(p.physician_name)]
    items += [("clinic_name", p.clinic_name.split()[0])]
    items += [("dob", fmt(p.dob)) for fmt in DATE_STYLES]
    for field, addr in [("address", p.address), ("clinic_address", p.clinic_address)]:
        items += [(field, "ADDR:" + c.strip()) for c in addr.split(",") if len(c.strip()) >= 3]
    for field, ph in [("phone", p.phone), ("clinic_phone", p.clinic_phone)]:
        items.append((field, "DIGITS:" + re.sub(r"\D", "", ph.split("x")[0])[-7:]))
    items += [("mrn", p.mrn.split()[-1]), ("policy_number", p.policy_number)]
    return items


GENERIC_ADDRESS_WORDS = {
    "apt",
    "suite",
    "flat",
    "studio",
    "unit",
    "box",
    "psc",
    "uss",
    "usns",
    "usnv",
    "dpo",
    "fpo",
    "apo",
    "new",
    "east",
    "west",
    "north",
    "south",
    "lake",
    "port",
}


def address_tokens(part: str) -> list[str]:
    toks = re.findall(r"[A-Za-z0-9]+", part)  # whole words: "HR6", "6LD", "333", "Union"
    return [t for t in toks if len(t) >= 3 and t.lower() not in GENERIC_ADDRESS_WORDS]


def is_present(item: str, text: str) -> bool:
    if item.startswith("ADDR:"):
        part = item[5:]
        if is_present(part, text):
            return True
        toks = address_tokens(part)
        if len(toks) < 2:
            return False
        for line in text.splitlines():
            hits = sum(bool(re.search(rf"(?<!\w){re.escape(t)}(?!\w)", line)) for t in toks)
            if hits >= 2:
                return True
        return False
    if item.startswith("DIGITS:"):
        digits = item[7:]
        return any(digits in re.sub(r"\D", "", line) for line in text.splitlines())
    if re.search(rf"(?<!\w){re.escape(item)}(?!\w)", text):
        return True
    return len(item) >= 8 and fuzz.partial_ratio(item.lower(), text.lower()) >= 90


def span_is_pii(span_text: str, items: list[tuple[str, str]]) -> bool:
    s = norm(span_text)
    digits = re.sub(r"\D", "", s)
    for _, it in items:
        it = it.removeprefix("ADDR:")
        if it.startswith("DIGITS:"):
            if len(digits) >= 7 and it[7:] in digits:
                return True
        elif it in s or (len(s) >= 3 and s in it):
            return True
    return False


def evaluate_redaction(pairs, labels_dir: Path, out_csv: Path) -> dict:
    """pairs: list of (Document before redaction, RedactedDocument after)."""
    rows, leaks, false_pos, lost = [], [], [], []
    for before, after in pairs:
        label = DocLabel(**json.loads((labels_dir / f"{before.doc_id}.json").read_text()))
        items = pii_items(label)
        text_before = "\n".join(p.text for p in before.pages)
        text_after = "\n".join(p.text for p in after.pages)
        kind = "ocr" if before.any_ocr else "text"
        for field in FIELDS:
            its = [i for f, i in items if f == field and is_present(i, text_before)]
            leaked = [i for i in its if is_present(i, text_after)]
            leaks += [(before.doc_id, field, i) for i in leaked]
            rows.append(
                {
                    "doc_id": before.doc_id,
                    "kind": kind,
                    "field": field,
                    "items_in_doc": len(its),
                    "leaked": len(leaked),
                }
            )
        spans = [s for p in after.pages for s in p.spans]
        fp = [s for s in spans if not span_is_pii(s.text, items)]
        false_pos += [(before.doc_id, s.entity, s.text) for s in fp]
        rows.append(
            {
                "doc_id": before.doc_id,
                "kind": kind,
                "field": "_spans_redacted",
                "items_in_doc": len(spans),
                "leaked": len(fp),
            }
        )
        for _, span, pg in label_spans(label):
            if span_found(span, before.pages[pg - 1].text)[1]:
                kept = span_found(span, after.pages[pg - 1].text)[1]
                rows.append(
                    {
                        "doc_id": before.doc_id,
                        "kind": kind,
                        "field": "_clinical_span",
                        "items_in_doc": 1,
                        "leaked": int(not kept),
                    }
                )
                if not kept:
                    lost.append((before.doc_id, span))
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def agg(kind=None, field=None):
        r = [
            x
            for x in rows
            if (kind is None or x["kind"] == kind)
            and (x["field"] == field if field else not x["field"].startswith("_"))
        ]
        n, k = sum(x["items_in_doc"] for x in r), sum(x["leaked"] for x in r)
        return n, k

    summary = {"pii_recall": {}, "by_field": {}}
    for kind in ("text", "ocr", None):
        n, k = agg(kind)
        summary["pii_recall"][kind or "all"] = {
            "items": n,
            "leaked": k,
            "recall": round(1 - k / max(n, 1), 3),
        }
    for field in FIELDS:
        n = sum(x["items_in_doc"] for x in rows if x["field"] == field)
        k = sum(x["leaked"] for x in rows if x["field"] == field)
        summary["by_field"][field] = {"items": n, "leaked": k}
    n, k = agg(field="_spans_redacted")
    summary["precision"] = {"spans_redacted": n, "not_pii": k, "precision": round(1 - k / n, 3)}
    n, k = agg(field="_clinical_span")
    summary["clinical_spans_kept"] = {"spans": n, "lost": k, "rate": round(1 - k / n, 3)}
    summary["examples"] = {"leaks": leaks, "false_positives": false_pos, "clinical_lost": lost}
    return summary


def holdout_check(cfg: dict, seed: int, n: int = 30, n_scans: int = 0) -> dict:
    """Redaction on documents never looked at while writing the recognizers (different seed).

    `n_scans` documents are degraded scans and go through OCR (slower), because OCR damage can
    hide identifiers from the recognizers. Returns the same summary as evaluate_redaction.
    """
    import copy
    import tempfile

    from uw_doc_assistant.ingest import ingest_dir
    from uw_doc_assistant.redact import redact_document
    from uw_doc_assistant.synth.generate import generate

    c = copy.deepcopy(cfg)
    c["seed"], c["data"]["n_documents"], c["data"]["n_scans"] = seed, n, n_scans
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        generate(c, root=root)
        o = c["ocr"]
        docs = ingest_dir(
            root / c["paths"]["raw_dir"], root / "processed", o["dpi"], o["lang"], o["preprocess"]
        )
        pairs = [(d, redact_document(d, c["redaction"]["score_threshold"])) for d in docs]
        return evaluate_redaction(pairs, root / c["paths"]["labels_dir"], root / "holdout.csv")
