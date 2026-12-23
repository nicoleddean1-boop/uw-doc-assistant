"""Generate the full synthetic corpus: PDFs in data/raw, labels in data/labels.

Run with:  uv run uw-doc generate
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

import pdfplumber
from faker import Faker

from uw_doc_assistant.config import ROOT, load_config
from uw_doc_assistant.labels import DocLabel
from uw_doc_assistant.synth.render import render_document
from uw_doc_assistant.synth.scan import make_scan
from uw_doc_assistant.synth.truth import feature_schedule, make_truth


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def verify_text_pdf(pdf_path: Path, label: DocLabel) -> list[str]:
    """Check page count and that every evidence span is on its labelled page."""
    problems = []
    with pdfplumber.open(pdf_path) as pdf:
        pages = [norm(p.extract_text() or "") for p in pdf.pages]
    if len(pages) != label.n_pages:
        problems.append(f"page count {len(pages)} != {label.n_pages} (content overflowed)")
    f = label.facts
    cited = [
        *f.diagnoses,
        *f.medications,
        f.bmi,
        f.smoker_status,
        f.blood_pressure,
        f.dates.exam_date,
        f.dates.report_date,
        *label.distractors,
    ]
    for c in cited:
        if c is None:
            continue
        span = norm(getattr(c, "evidence", None) or c.text)
        pg = c.source_page
        if pg > len(pages) or span not in pages[pg - 1]:
            problems.append(f"span not on page {pg}: {span!r}")
    return problems


def generate(cfg: dict | None = None, root: Path = ROOT) -> list[DocLabel]:
    cfg = cfg or load_config()
    seed, n, n_scans = cfg["seed"], cfg["data"]["n_documents"], cfg["data"]["n_scans"]
    raw = root / cfg["paths"]["raw_dir"]
    labels_dir = root / cfg["paths"]["labels_dir"]
    labels_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    Faker.seed(seed)
    fake = Faker(["en_GB", "en_US"])
    schedule = feature_schedule(n, n_scans, rng)
    labels = []
    for i, feat in enumerate(schedule):
        doc_rng = random.Random(seed * 1000 + i)
        truth = make_truth(i, feat, doc_rng, fake)
        clean = raw / "clean" / f"{truth['doc_id']}.pdf"
        label = render_document(truth, clean, doc_rng)
        problems = verify_text_pdf(clean, label)
        if problems:
            raise RuntimeError(f"{label.doc_id}: " + "; ".join(problems))
        out = raw / f"{truth['doc_id']}.pdf"
        if label.is_scan:
            make_scan(clean, out, seed=seed * 1000 + i)
        else:
            out.write_bytes(clean.read_bytes())
        (labels_dir / f"{label.doc_id}.json").write_text(
            json.dumps(label.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8"
        )
        labels.append(label)
    return labels
