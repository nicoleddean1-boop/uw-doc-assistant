"""Ground-truth label schema (one JSON file per synthetic document in data/labels/).

Every fact carries the exact text span (`evidence`) that the renderer wrote and the 1-based
page (`source_page`) it was written on, so later phases can score both values and citations.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Cited(BaseModel):
    evidence: str = Field(description="Exact text span as written in the document.")
    source_page: int = Field(ge=1)


class DiagnosisLabel(Cited):
    name: str = Field(description="Canonical lower-case condition name, e.g. 'hypertension'.")
    status: Literal["current", "past"]
    since: int | None = None


class MedicationLabel(Cited):
    name: str = Field(description="Canonical lower-case generic name.")
    dose: str = Field(description="Normalised dose, e.g. '500 mg'.")
    frequency: Literal["qd", "bid", "tid", "qhs", "prn", "weekly"]


class BMILabel(Cited):
    value: float


class SmokerLabel(Cited):
    value: Literal["never", "former", "current"]


class BloodPressureLabel(Cited):
    systolic: int
    diastolic: int


class DateLabel(Cited):
    value: date


class Dates(BaseModel):
    exam_date: DateLabel | None = None
    report_date: DateLabel | None = None


class Facts(BaseModel):
    diagnoses: list[DiagnosisLabel] = []
    medications: list[MedicationLabel] = []
    bmi: BMILabel | None = None
    smoker_status: SmokerLabel | None = None
    blood_pressure: BloodPressureLabel | None = None
    dates: Dates = Dates()


class Distractor(BaseModel):
    """Text that looks like a fact but must NOT be extracted as the answer."""

    kind: Literal[
        "superseded_bp",
        "superseded_bmi",
        "old_dose",
        "planned_dose",
        "negation",
        "family_history",
    ]
    text: str
    source_page: int
    note: str = ""


class PII(BaseModel):
    """Fake identifiers written into the document; phase 3 must redact these."""

    patient_name: str
    dob: date
    address: str
    phone: str
    mrn: str
    policy_number: str
    physician_name: str
    clinic_phone: str
    clinic_name: str
    clinic_address: str


class DocLabel(BaseModel):
    doc_id: str
    template: Literal["aps", "letter", "soap", "paramed"]
    is_scan: bool
    n_pages: int
    pii: PII
    facts: Facts
    distractors: list[Distractor] = []
