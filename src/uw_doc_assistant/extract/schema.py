"""Phase 4: the structured output the LLM must return.

Every fact carries `evidence` (a verbatim quote from the redacted text) and `source_page`, so an
underwriter can check it in one click and the evaluation can test that it is grounded.
Every top-level fact is optional: the model must return null rather than guess.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Frequency = Literal["qd", "bid", "tid", "qhs", "prn", "weekly", "other"]


class Cited(BaseModel):
    evidence: str = Field(
        description="Exact quote copied character for character from the document text."
    )
    source_page: int = Field(description="Page number from the '=== PAGE n ===' marker.")


class Diagnosis(Cited):
    name: str = Field(
        description="Standard clinical name in lower case, abbreviations spelled out "
        "(e.g. 'HTN' -> 'hypertension')."
    )
    status: Literal["current", "past"] = Field(
        description="'past' if resolved, treated and cured, or historical; else 'current'."
    )


class Medication(Cited):
    name: str = Field(description="Generic drug name in lower case, e.g. 'metformin'.")
    dose: str | None = Field(description="Current dose with unit, e.g. '500 mg'; null if absent.")
    frequency: Frequency | None = Field(
        description="qd=once daily, bid=twice daily, tid=three times daily, qhs=at night, "
        "prn=as needed; null if absent."
    )


class BMI(Cited):
    value: float


class SmokerStatus(Cited):
    value: Literal["never", "former", "current"]


class BloodPressure(Cited):
    systolic: int
    diastolic: int


class DateFact(Cited):
    value: str = Field(description="ISO date YYYY-MM-DD.")


class KeyDates(BaseModel):
    exam_date: DateFact | None = Field(description="Date of the most recent examination/visit.")
    report_date: DateFact | None = Field(description="Date the report was written or signed.")


class Extraction(BaseModel):
    diagnoses: list[Diagnosis]
    medications: list[Medication]
    bmi: BMI | None
    smoker_status: SmokerStatus | None
    blood_pressure: BloodPressure | None
    dates: KeyDates


class ExtractionWithReasoning(BaseModel):
    """Chain-of-thought variant: the model writes its working first, then the answer."""

    reasoning: str = Field(
        description="Brief working: list candidate readings and doses, say which is current "
        "and why, note negations and family history that must be excluded."
    )
    diagnoses: list[Diagnosis]
    medications: list[Medication]
    bmi: BMI | None
    smoker_status: SmokerStatus | None
    blood_pressure: BloodPressure | None
    dates: KeyDates

    def to_extraction(self) -> Extraction:
        return Extraction(**self.model_dump(exclude={"reasoning"}))
