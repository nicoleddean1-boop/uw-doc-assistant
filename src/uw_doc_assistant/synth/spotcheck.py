"""Make a readable PDF of a few documents' labels so a person can check them against the PDFs."""

from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from uw_doc_assistant.labels import DocLabel


def fact_rows(lab: DocLabel) -> list[list[str]]:
    f = lab.facts
    rows = [["Field", "True value", "Page", "Evidence (exact text)"]]
    for d in f.diagnoses:
        rows.append([f"diagnosis ({d.status})", d.name, d.source_page, d.evidence])
    for m in f.medications:
        rows.append(["medication", f"{m.name} {m.dose} {m.frequency}", m.source_page, m.evidence])
    for name, obj, val in [
        ("BMI", f.bmi, f.bmi and f.bmi.value),
        ("smoker status", f.smoker_status, f.smoker_status and f.smoker_status.value),
        (
            "blood pressure",
            f.blood_pressure,
            f.blood_pressure and f"{f.blood_pressure.systolic}/{f.blood_pressure.diastolic}",
        ),
        ("exam date", f.dates.exam_date, f.dates.exam_date and f.dates.exam_date.value),
        ("report date", f.dates.report_date, f.dates.report_date and f.dates.report_date.value),
    ]:
        if obj is None:
            rows.append([name, "null (not in document)", "-", "-"])
        else:
            rows.append([name, str(val), obj.source_page, obj.evidence])
    return rows


def make_spotcheck(doc_ids: list[str], labels_dir: Path, out_pdf: Path) -> None:
    ss = getSampleStyleSheet()
    body = ss["BodyText"]
    body.fontSize, body.leading = 9, 11.5

    def tbl(rows, widths):
        cells = [[Paragraph(escape(str(c)), body) for c in r] for r in rows]
        t = Table(cells, colWidths=[w * cm for w in widths], repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6eef7")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        return t

    flow = [
        Paragraph("Phase 1 spot-check: synthetic documents and their labels", ss["Title"]),
        Paragraph(
            "All people, numbers and records here are synthetic (generated). Open each "
            "PDF in docs/samples/ next to its table and check that every value sits on the "
            "stated page, and that each trap is NOT the true value.",
            body,
        ),
    ]
    for k, doc_id in enumerate(doc_ids):
        lab = DocLabel(**json.loads((labels_dir / f"{doc_id}.json").read_text()))
        if k:
            flow.append(PageBreak())
        flow.append(
            Paragraph(
                f"{doc_id}: template '{lab.template}', {lab.n_pages} pages, "
                f"{'SCANNED' if lab.is_scan else 'text PDF'}",
                ss["Heading2"],
            )
        )
        flow.append(tbl(fact_rows(lab), [3.2, 4.0, 1.3, 8.3]))
        flow.append(Spacer(1, 8))
        flow.append(
            Paragraph(
                "Traps (look like facts, must not be extracted as the answer)", ss["Heading3"]
            )
        )
        rows = [["Kind", "Text", "Page"]] + [
            [d.kind, d.text, d.source_page] for d in lab.distractors
        ]
        flow.append(tbl(rows, [3.2, 12.3, 1.3]))
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(
        str(out_pdf), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, invariant=1
    ).build(flow)
