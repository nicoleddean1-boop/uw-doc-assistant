"""Step 2 of generation: write each truth dict as a multi-page PDF in one of four formats.

While writing, the Builder records the exact span and page of every fact (`mark`) and every
look-alike trap (`distract`). Those records become the label's `evidence` and `source_page`.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from uw_doc_assistant.labels import (
    PII,
    BloodPressureLabel,
    BMILabel,
    DateLabel,
    Dates,
    DiagnosisLabel,
    Distractor,
    DocLabel,
    Facts,
    MedicationLabel,
    SmokerLabel,
)
from uw_doc_assistant.synth.vocab import CONDITIONS, FAMILY_HISTORY, FREQ_TEXT, PAST_CONDITIONS

FONTS = {
    "aps": ("Helvetica", "Helvetica-Bold"),
    "letter": ("Times-Roman", "Times-Bold"),
    "soap": ("Helvetica", "Helvetica-Bold"),
    "paramed": ("Courier", "Courier-Bold"),
}

DATE_STYLES = [
    lambda d: d.strftime("%m/%d/%Y"),
    lambda d: d.strftime("%d %b %Y"),
    lambda d: d.isoformat(),
    lambda d: d.strftime("%B %d, %Y").replace(" 0", " "),
]


class Builder:
    """Collects flowables page by page and records where facts are written."""

    def __init__(self, template: str):
        self.font, self.bold = FONTS[template]
        self.pages: list[list] = [[]]
        self.marks: dict = {}
        self.distractors: list[Distractor] = []
        self.s_body = ParagraphStyle("b", fontName=self.font, fontSize=10, leading=13.5)
        self.s_h1 = ParagraphStyle("h1", fontName=self.bold, fontSize=14, leading=18, spaceAfter=6)
        self.s_h2 = ParagraphStyle(
            "h2", fontName=self.bold, fontSize=11, leading=15, spaceBefore=8, spaceAfter=3
        )

    @property
    def page(self) -> int:
        return len(self.pages)

    def new_page(self) -> None:
        self.pages.append([])

    def mark(self, key, text: str) -> str:
        if key in self.marks:
            raise ValueError(f"fact {key} marked twice")
        self.marks[key] = (text, self.page)
        return text

    def distract(self, kind: str, text: str, note: str = "") -> str:
        self.distractors.append(Distractor(kind=kind, text=text, source_page=self.page, note=note))
        return text

    def h1(self, text: str) -> None:
        self.pages[-1].append(Paragraph(escape(text), self.s_h1))

    def h2(self, text: str) -> None:
        self.pages[-1].append(Paragraph(escape(text), self.s_h2))

    def p(self, text: str, label: str | None = None) -> None:
        body = escape(text)
        if label:
            body = f"<font name='{self.bold}'>{escape(label)}</font> {body}"
        self.pages[-1].append(Paragraph(body, self.s_body))

    def gap(self, h: float = 6) -> None:
        self.pages[-1].append(Spacer(1, h))

    def table(self, rows: list[list[str]], widths: list[float], header: bool = True) -> None:
        cells = [[Paragraph(escape(c), self.s_body) for c in r] for r in rows]
        t = Table(cells, colWidths=[w * inch for w in widths], hAlign="LEFT")
        style = [
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]
        if header:
            style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")))
        t.setStyle(TableStyle(style))
        self.pages[-1].append(t)


# ---------------------------------------------------------------- phrase helpers


def dx_phrase(d: dict, rng: random.Random) -> str:
    if d["status"] == "past":
        return rng.choice(PAST_CONDITIONS[d["name"]]).format(year=d["since"])
    alias = rng.choice(CONDITIONS[d["name"]]["aliases"])
    return rng.choice([f"{alias} (since {d['since']})", f"{alias}, diagnosed {d['since']}"])


def med_parts(m: dict, rng: random.Random) -> tuple[str, str, str]:
    name = m["name"].capitalize() if rng.random() < 0.7 else m["name"]
    if m["name"] == "albuterol":
        name = "Albuterol inhaler"
    dose = m["dose"] if rng.random() < 0.7 else m["dose"].replace(" ", "")
    return name, dose, rng.choice(FREQ_TEXT[m["frequency"]])


def med_phrase(m: dict, rng: random.Random) -> str:
    return " ".join(med_parts(m, rng))


def bmi_phrase(b: dict) -> tuple[str, str]:
    """Return (measurement text, BMI evidence span)."""
    if b["imperial"]:
        ft, inch_ = divmod(b["h_in"], 12)
        meas = f"Ht {ft}'{inch_}\" ({b['h_in']} in), Wt {b['w_lb']} lb"
    else:
        meas = f"Ht {b['h_cm']} cm, Wt {b['w_kg']} kg"
    return meas, f"BMI {b['bmi']:.1f}"


def smoker_phrase(value: str | None, rng: random.Random, exam: date) -> str | None:
    if value is None:
        return None
    y = exam.year - rng.randint(2, 12)
    return rng.choice(
        {
            "never": ["Denies tobacco use", "Never smoker", "Non-smoker, never used tobacco"],
            "former": [
                f"Ex-smoker, quit {y} ({rng.randint(5, 30)} pack-years)",
                f"Former smoker, quit in {y}",
            ],
            "current": [
                f"Current smoker, {rng.choice([5, 10, 15, 20])} cigarettes/day",
                "Smokes 1/2 ppd",
                f"Tobacco: yes, 1 ppd x {rng.randint(5, 25)} yrs",
            ],
        }[value]
    )


def bp_str(bp: dict) -> str:
    return f"{bp['systolic']}/{bp['diastolic']}"


def negation_sentence(t: dict) -> str:
    a, b, c = t["negations"]
    return f"No history of {a}, {b} or {c}."


def alcohol_phrase(rng: random.Random) -> str:
    return rng.choice(
        [
            "Alcohol: 4-6 units/week.",
            "Alcohol: social, 2 drinks/week.",
            "Drinks wine occasionally.",
            "Alcohol: none.",
        ]
    )


# ---------------------------------------------------------------- shared sections


def fax_cover(bld: Builder, t: dict, fmt, n_pages: int) -> None:
    bld.h1("FAX COVER SHEET")
    bld.p(t["clinic"], "From:")
    bld.p(t["pii"]["clinic_phone"], "Tel:")
    bld.p("Underwriting Department, Medical Evidence Unit", "To:")
    bld.p(fmt(t["report_date"]), "Date sent:")
    bld.p(f"{n_pages} (including cover)", "Pages:")
    bld.p(
        f"Medical records for {t['pii']['patient_name']}, policy {t['pii']['policy_number']}", "Re:"
    )
    bld.gap(18)
    bld.p(
        "CONFIDENTIALITY NOTICE: This facsimile contains confidential medical information "
        "intended only for the addressee. If received in error, please notify the sender and "
        "destroy all copies."
    )


def lab_page(bld: Builder, t: dict, fmt) -> None:
    names = {d["name"] for d in t["diagnoses"]}
    bld.h1("LABORATORY RESULTS")
    bld.p(f"Collected {fmt(t['exam_date'] - timedelta(days=3))}. Fasting sample.")
    rows = [
        ["Test", "Result", "Reference range"],
        ["HbA1c", "7.6 %" if "type 2 diabetes mellitus" in names else "5.4 %", "< 5.7 %"],
        [
            "Total cholesterol",
            "6.1 mmol/L" if "hyperlipidemia" in names else "4.6 mmol/L",
            "< 5.0 mmol/L",
        ],
        [
            "LDL cholesterol",
            "3.9 mmol/L" if "hyperlipidemia" in names else "2.4 mmol/L",
            "< 3.0 mmol/L",
        ],
        ["eGFR", "88 mL/min/1.73m2", "> 60"],
        ["ALT", "24 U/L", "7-56 U/L"],
        ["TSH", "3.1 mIU/L" if "hypothyroidism" in names else "1.8 mIU/L", "0.4-4.0 mIU/L"],
    ]
    bld.table(rows, [2.2, 1.8, 2.2])
    bld.gap(10)
    bld.p("Results reviewed by the attending physician. No critical values.")


# ---------------------------------------------------------------- templates


def tpl_aps(bld: Builder, t: dict, rng: random.Random, fmt) -> None:
    pii = t["pii"]
    bld.h1("ATTENDING PHYSICIAN'S STATEMENT")
    bld.p("Life & Health Underwriting - Medical Evidence Request")
    bld.gap()
    bld.table(
        [
            ["Patient name", pii["patient_name"]],
            ["Date of birth", fmt(pii["dob"])],
            ["Address", pii["address"]],
            ["Telephone", pii["phone"]],
            ["Medical record no.", pii["mrn"]],
            ["Application / policy no.", pii["policy_number"]],
        ],
        [2.0, 4.6],
        header=False,
    )
    bld.h2("1. Dates of consultation")
    bld.p(f"First seen: {fmt(t['prior_date'])}.")
    bld.p(bld.mark("exam_date", f"Most recent consultation: {fmt(t['exam_date'])}"))
    bld.h2("2. Current diagnoses")
    for d in [d for d in t["diagnoses"] if d["status"] == "current"]:
        bld.p("- " + bld.mark(("dx", d["name"]), dx_phrase(d, rng)))
    bld.h2("3. Past medical history")
    for d in [d for d in t["diagnoses"] if d["status"] == "past"]:
        bld.p("- " + bld.mark(("dx", d["name"]), dx_phrase(d, rng)))
    bld.p(bld.distract("negation", negation_sentence(t)))
    bld.new_page()

    bld.h2("4. Current medications")
    rows = [["Medication", "Dose", "Frequency"]]
    for m in t["medications"]:
        parts = med_parts(m, rng)
        bld.mark(("med", m["name"]), " ".join(parts))
        rows.append(list(parts))
    if len(rows) == 1:
        rows.append(["None", "-", "-"])
    bld.table(rows, [2.6, 1.6, 2.4])
    if t["planned"]:
        pl = t["planned"]
        bld.gap()
        bld.p(
            bld.distract(
                "planned_dose",
                f"Plan: change {pl['name']} to {pl['to_dose']} "
                "at next review if targets not met.",
                "future change, not current",
            )
        )
    bld.h2("5. Vital signs")
    rows = [["Date", "Height / weight", "BMI", "Blood pressure"]]
    if t["bmi_old"] or t["bp_other"]:
        old_meas, old_bmi = bmi_phrase(t["bmi_old"]) if t["bmi_old"] else ("-", "-")
        old_bp = bp_str(t["bp_other"]) if t["bp_other"] else bp_str(t["bp"])
        if t["bmi_old"]:
            bld.distract("superseded_bmi", old_bmi, "earlier visit")
        if t["bp_other"]:
            bld.distract("superseded_bp", old_bp, "earlier visit")
        rows.append([fmt(t["prior_date"]), old_meas, old_bmi, old_bp + " mmHg"])
    meas, bmi_ev = bmi_phrase(t["bmi"]) if t["bmi"] else ("not recorded", "not recorded")
    if t["bmi"]:
        bld.mark("bmi", bmi_ev)
    rows.append([fmt(t["exam_date"]), meas, bmi_ev, bld.mark("bp", bp_str(t["bp"])) + " mmHg"])
    bld.table(rows, [1.4, 2.6, 1.1, 1.5])
    bld.p("Most recent visit shown last.")
    bld.new_page()

    bld.h2("6. Social history")
    sm = smoker_phrase(t["smoker"], rng, t["exam_date"])
    if sm:
        bld.p(bld.mark("smoker", sm) + ".", "Tobacco:")
    bld.p(alcohol_phrase(rng))
    bld.h2("7. Family history")
    for k in t["family"]:
        bld.p("- " + bld.distract("family_history", FAMILY_HISTORY[k], "relative, not applicant"))
    bld.h2("8. Remarks and prognosis")
    bld.p(
        "Conditions are managed in primary care and are stable on current treatment. "
        "Patient is compliant with follow-up."
    )
    bld.gap(14)
    bld.p(f"Signed: {pii['physician_name']}, {t['clinic']}")
    bld.p(f"{t['clinic_address']}. Tel {pii['clinic_phone']}")
    bld.p(bld.mark("report_date", f"Date of report: {fmt(t['report_date'])}"))


def tpl_letter(bld: Builder, t: dict, rng: random.Random, fmt) -> None:
    pii = t["pii"]
    he = "She" if t["sex"] == "F" else "He"
    his = "Her" if t["sex"] == "F" else "His"
    bld.h1(t["clinic"])
    bld.p(f"{t['clinic_address']} | Tel {pii['clinic_phone']}")
    bld.gap(10)
    bld.p(bld.mark("report_date", f"Date: {fmt(t['report_date'])}"))
    bld.p(
        f"Re: {pii['patient_name']}, DOB {fmt(pii['dob'])}, {pii['mrn']}, "
        f"policy {pii['policy_number']}"
    )
    bld.p(f"Address: {pii['address']}. Tel {pii['phone']}.")
    bld.gap(8)
    bld.p("Dear Underwriting Team,")
    bld.p(
        f"Thank you for your request for a medical report. I have known this patient since "
        f"{fmt(t['prior_date'])} and last reviewed them in clinic "
        f"{bld.mark('exam_date', 'on ' + fmt(t['exam_date']))}."
    )
    cur = [d for d in t["diagnoses"] if d["status"] == "current"]
    past = [d for d in t["diagnoses"] if d["status"] == "past"]
    parts = [bld.mark(("dx", d["name"]), dx_phrase(d, rng)) for d in cur]
    bld.p(f"{his} active problems are: " + "; ".join(parts) + ".")
    if past:
        parts = [bld.mark(("dx", d["name"]), dx_phrase(d, rng)) for d in past]
        bld.p(
            f"In the past {he.lower()} has had "
            + "; ".join(parts)
            + ". These are no longer active."
        )
    neg = negation_sentence(t)
    bld.p(bld.distract("negation", f"{he} has no history of" + neg[len("No history of") :]))
    bld.new_page()

    if t["medications"]:
        meds = [bld.mark(("med", m["name"]), med_phrase(m, rng)) for m in t["medications"]]
        bld.p(f"{his} current medications are: " + ", ".join(meds) + ".")
    else:
        bld.p(f"{he} takes no regular medication.")
    if t["planned"]:
        pl = t["planned"]
        bld.p(
            bld.distract(
                "planned_dose",
                f"I intend to change {pl['name']} to {pl['to_dose']} "
                "if control remains suboptimal at the next appointment.",
                "future",
            )
        )
    if t["bp_other"]:
        first = bld.distract("superseded_bp", f"initially {bp_str(t['bp_other'])}", "pre-rest")
        bld.p(
            f"On examination {his.lower()} blood pressure was {first} but settled to "
            f"{bld.mark('bp', bp_str(t['bp']) + ' on repeat after five minutes of rest')}."
        )
    else:
        bld.p(
            f"On examination {his.lower()} blood pressure was "
            f"{bld.mark('bp', bp_str(t['bp']) + ' mmHg')}, pulse 74 regular."
        )
    if t["bmi"]:
        meas, ev = bmi_phrase(t["bmi"])
        bld.p(f"{meas} ({bld.mark('bmi', ev)}).")
        if t["bmi_old"]:
            _, old = bmi_phrase(t["bmi_old"])
            bld.p(
                f"For comparison, {bld.distract('superseded_bmi', old)} was recorded at "
                f"referral on {fmt(t['prior_date'])}."
            )
    sm = smoker_phrase(t["smoker"], rng, t["exam_date"])
    social = (bld.mark("smoker", sm) + ". ") if sm else ""
    bld.p(social + alcohol_phrase(rng), "Social history:")
    fam = [bld.distract("family_history", FAMILY_HISTORY[k]) for k in t["family"]]
    bld.p("; ".join(fam) + ".", "Family history:")
    bld.gap(6)
    bld.p(
        "In summary, the conditions above are reasonably controlled and I am not aware of any "
        "pending investigations or referrals. Please contact me if you require further detail."
    )
    bld.gap(14)
    bld.p("Yours sincerely,")
    bld.p(f"{pii['physician_name']}, General Practitioner")


def tpl_soap(bld: Builder, t: dict, rng: random.Random, fmt) -> None:
    pii = t["pii"]
    cur = [d for d in t["diagnoses"] if d["status"] == "current"]
    past = [d for d in t["diagnoses"] if d["status"] == "past"]
    bld.h1(f"PROGRESS NOTES - {t['clinic']}")
    bld.p(
        f"Patient: {pii['patient_name']} | DOB {fmt(pii['dob'])} | {pii['mrn']} | "
        f"Ph {pii['phone']}"
    )
    bld.p(f"Policy ref {pii['policy_number']}. Provider: {pii['physician_name']}.")
    # earlier visit
    bld.h2(f"Visit: {fmt(t['prior_date'])} (routine review)")
    bld.p("Feels well. No new complaints.", "S:")
    o = []
    if t["bp_other"]:
        o.append("BP " + bld.distract("superseded_bp", bp_str(t["bp_other"]), "earlier visit"))
    if t["bmi_old"]:
        meas, ev = bmi_phrase(t["bmi_old"])
        o.append(f"{meas}, " + bld.distract("superseded_bmi", ev, "earlier visit"))
    bld.p("; ".join(o) + "." if o else "Vitals within normal limits.", "O:")
    bld.p(", ".join(rng.choice(CONDITIONS[d["name"]]["aliases"]) for d in cur) + ".", "A:")
    if t["old_dose"]:
        od = t["old_dose"]
        bld.p(
            bld.distract(
                "old_dose",
                f"Continue {od['name']} {od['dose']} " f"{FREQ_TEXT[od['frequency']][0]}",
                "dose changed since",
            ),
            "P:",
        )
    else:
        bld.p("Continue current treatment. Review in 6-12 months.", "P:")
    if len(cur) + len(past) > 3:
        bld.new_page()
    # current visit
    bld.h2(f"Visit: {bld.mark('exam_date', fmt(t['exam_date']))} (insurance medical review)")
    sm = smoker_phrase(t["smoker"], rng, t["exam_date"])
    bld.p(
        ("Social: " + bld.mark("smoker", sm) + ". " if sm else "")
        + "Reports good exercise tolerance.",
        "S:",
    )
    o = [f"BP {bld.mark('bp', bp_str(t['bp']))}", "HR 72"]
    if t["bmi"]:
        meas, ev = bmi_phrase(t["bmi"])
        o.append(f"{meas}, {bld.mark('bmi', ev)}")
    bld.p("; ".join(o) + ".", "O:")
    bld.p("Assessment:", None)
    for n, d in enumerate(cur, 1):
        bld.p(f"{n}. " + bld.mark(("dx", d["name"]), dx_phrase(d, rng)))
    if past:
        bld.p("; ".join(bld.mark(("dx", d["name"]), dx_phrase(d, rng)) for d in past) + ".", "PMH:")
    bld.p(bld.distract("negation", negation_sentence(t)))
    bld.new_page()
    meds = [bld.mark(("med", m["name"]), med_phrase(m, rng)) for m in t["medications"]]
    bld.p("; ".join(meds) + "." if meds else "None.", "Current meds:")
    if t["old_dose"]:
        bld.p(
            f"Note: {t['old_dose']['name']} dose adjusted since last visit; list above is current."
        )
    if t["planned"]:
        pl = t["planned"]
        bld.p(
            bld.distract(
                "planned_dose",
                f"Consider {pl['name']} {pl['to_dose']} if no improvement " "in 3 months",
                "future",
            ),
            "P:",
        )
    else:
        bld.p("Continue current regimen. Annual review.", "P:")
    fam = [bld.distract("family_history", FAMILY_HISTORY[k]) for k in t["family"]]
    bld.p("; ".join(fam) + ".", "FHx:")
    bld.gap(12)
    signed = bld.mark("report_date", f"Signed on {fmt(t['report_date'])}")
    bld.p(f"Electronically signed by {pii['physician_name']}. {signed}.")


def tpl_paramed(bld: Builder, t: dict, rng: random.Random, fmt) -> None:
    pii = t["pii"]
    cur = [d for d in t["diagnoses"] if d["status"] == "current"]
    past = [d for d in t["diagnoses"] if d["status"] == "past"]
    bld.h1("PARAMEDICAL EXAMINATION REPORT")
    bld.p(f"Examiner: {pii['physician_name']}, {t['clinic']}, Tel {pii['clinic_phone']}")
    bld.table(
        [
            ["Applicant", pii["patient_name"]],
            ["DOB", fmt(pii["dob"])],
            ["Address", pii["address"]],
            ["Phone", pii["phone"]],
            ["ID", pii["mrn"]],
            ["Policy", pii["policy_number"]],
        ],
        [1.6, 5.0],
        header=False,
    )
    bld.gap()
    bld.p(bld.mark("exam_date", f"Date of exam: {fmt(t['exam_date'])}"))
    bld.h2("SECTION A - MEASUREMENTS")
    if t["bmi"]:
        meas, ev = bmi_phrase(t["bmi"])
        bld.p(f"{meas}. {bld.mark('bmi', ev)}")
        if t["bmi_old"]:
            _, old = bmi_phrase(t["bmi_old"])
            bld.p(f"Applicant states prior insurer recorded {bld.distract('superseded_bmi', old)}.")
    else:
        bld.p("Height/weight: applicant declined measurement.")
    if t["bp_other"]:
        bld.p(
            "Reading 1 (on arrival): "
            + bld.distract("superseded_bp", bp_str(t["bp_other"]), "pre-rest")
        )
        bld.p(bld.mark("bp", f"Reading 2 (after 5 min seated rest): {bp_str(t['bp'])}"))
    else:
        bld.p(bld.mark("bp", f"Blood pressure (seated): {bp_str(t['bp'])}"))
    bld.p(f"Pulse: {rng.randint(60, 88)} bpm, regular.")
    bld.new_page()
    bld.h2("SECTION B - MEDICAL HISTORY QUESTIONNAIRE")
    bld.p("Q1. Have you been diagnosed with or treated for any condition in the last 10 years?")
    for d in cur:
        bld.p("    Yes - " + bld.mark(("dx", d["name"]), dx_phrase(d, rng)))
    bld.p("Q2. Any surgery, hospital stay or serious illness in the past?")
    if past:
        for d in past:
            bld.p("    Yes - " + bld.mark(("dx", d["name"]), dx_phrase(d, rng)))
    else:
        bld.p("    No")
    a, b, c = t["negations"]
    bld.p(f"Q3. Ever had {a}, {b} or {c}?")
    bld.p("    " + bld.distract("negation", f"No - denies {a}, {b} or {c}"))
    bld.p("Q4. Tobacco or nicotine use?")
    sm = smoker_phrase(t["smoker"], rng, t["exam_date"])
    bld.p("    " + (bld.mark("smoker", sm) if sm else "(not answered)"))
    bld.p("Q5. Current medications (name, dose, frequency):")
    for m in t["medications"]:
        bld.p("    " + bld.mark(("med", m["name"]), med_phrase(m, rng)))
    if not t["medications"]:
        bld.p("    None")
    if t["planned"]:
        pl = t["planned"]
        bld.p(
            "    "
            + bld.distract(
                "planned_dose",
                f"Applicant says doctor plans to change {pl['name']} " f"to {pl['to_dose']}",
                "future",
            )
        )
    bld.p("Q6. Family history of heart disease, cancer or diabetes before 65?")
    for k in t["family"]:
        bld.p("    " + bld.distract("family_history", FAMILY_HISTORY[k]))
    bld.gap(12)
    bld.p("I confirm the answers above were given by the applicant and recorded accurately.")
    bld.p(bld.mark("report_date", f"Report completed {fmt(t['report_date'])}"))


TEMPLATE_FUNCS = {"aps": tpl_aps, "letter": tpl_letter, "soap": tpl_soap, "paramed": tpl_paramed}


# ---------------------------------------------------------------- build


def render_document(t: dict, out_pdf: Path, rng: random.Random) -> DocLabel:
    """Write one PDF and return its label (evidence spans and pages filled in)."""
    fmt = rng.choice(DATE_STYLES)
    bld = Builder(t["template"])
    TEMPLATE_FUNCS[t["template"]](bld, t, rng, fmt)
    if t["lab_page"] and len(bld.pages) < (3 if t["fax_cover"] else 4):
        bld.new_page()
        lab_page(bld, t, fmt)
    if t["fax_cover"]:  # build the cover last (it needs the page count), then shift pages by 1
        cover = Builder(t["template"])
        fax_cover(cover, t, fmt, n_pages=len(bld.pages) + 1)
        bld.pages = cover.pages[:1] + bld.pages
        bld.marks = {k: (txt, pg + 1) for k, (txt, pg) in bld.marks.items()}
        for d in bld.distractors:
            d.source_page += 1
    n_pages = len(bld.pages)

    fax = t["fax_cover"]
    header = f"FAX {t['pii']['clinic_phone']}  {fmt(t['report_date'])}"

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        if fax:
            canvas.drawString(0.6 * inch, 10.7 * inch, f"{header}  P.{doc.page:03d}/{n_pages:03d}")
        canvas.drawString(0.75 * inch, 0.5 * inch, f"CONFIDENTIAL - {t['doc_id'].upper()}")
        canvas.drawRightString(7.75 * inch, 0.5 * inch, f"Page {doc.page} of {n_pages}")
        canvas.restoreState()

    flow = []
    for k, page in enumerate(bld.pages):
        if k:
            flow.append(PageBreak())
        flow.extend(page)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_pdf),
        pagesize=LETTER,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.8 * inch,
        bottomMargin=0.8 * inch,
        invariant=1,
        title=f"Synthetic medical report {t['doc_id']}",
        author="uw-doc-assistant (synthetic)",
    )
    doc.build(flow, onFirstPage=on_page, onLaterPages=on_page)

    return build_label(t, bld, n_pages)


def build_label(t: dict, bld: Builder, n_pages: int) -> DocLabel:
    m = bld.marks

    def cited(key):
        text, page = m[key]
        return {"evidence": text, "source_page": page}

    facts = Facts(
        diagnoses=[
            DiagnosisLabel(
                name=d["name"], status=d["status"], since=d["since"], **cited(("dx", d["name"]))
            )
            for d in t["diagnoses"]
        ],
        medications=[
            MedicationLabel(
                name=x["name"],
                dose=x["dose"],
                frequency=x["frequency"],
                **cited(("med", x["name"])),
            )
            for x in t["medications"]
        ],
        bmi=BMILabel(value=t["bmi"]["bmi"], **cited("bmi")) if t["bmi"] else None,
        smoker_status=SmokerLabel(value=t["smoker"], **cited("smoker")) if t["smoker"] else None,
        blood_pressure=BloodPressureLabel(**t["bp"], **cited("bp")),
        dates=Dates(
            exam_date=DateLabel(value=t["exam_date"], **cited("exam_date")),
            report_date=DateLabel(value=t["report_date"], **cited("report_date")),
        ),
    )
    return DocLabel(
        doc_id=t["doc_id"],
        template=t["template"],
        is_scan=t["is_scan"],
        n_pages=n_pages,
        pii=PII(**t["pii"], clinic_name=t["clinic"], clinic_address=t["clinic_address"]),
        facts=facts,
        distractors=bld.distractors,
    )
