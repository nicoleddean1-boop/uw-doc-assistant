"""Phase 5: deterministic risk flags. No LLM is involved here, on purpose.

The LLM only reports facts (with evidence); these transparent, testable rules turn facts into
flags an underwriter can act on. Thresholds are illustrative, not a real underwriting manual.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from uw_doc_assistant.normalize import canonical_condition


@dataclass(frozen=True)
class Flag:
    rule_id: str
    severity: str  # "high" | "medium" | "info"
    message: str
    pages: tuple[int, ...] = ()


BMI_LIMIT = 35.0
BMI_OBESE = 30.0
BP_SYSTOLIC_LIMIT = 140
BP_DIASTOLIC_LIMIT = 90


def _current(extraction: dict, condition: str) -> dict | None:
    for d in extraction.get("diagnoses", []):
        if d["status"] == "current" and canonical_condition(d["name"]) == condition:
            return d
    return None


def evaluate_rules(extraction: dict) -> list[Flag]:
    """Apply every rule to one extraction (same dict shape as the schema / labels)."""
    flags: list[Flag] = []
    bmi = extraction.get("bmi")
    bp = extraction.get("blood_pressure")
    smoker = extraction.get("smoker_status")
    htn = _current(extraction, "hypertension")
    t2dm = _current(extraction, "type 2 diabetes mellitus")

    if bmi and bmi["value"] > BMI_LIMIT:
        flags.append(
            Flag(
                "BMI_OVER_35",
                "high",
                f"BMI {bmi['value']} is above {BMI_LIMIT}.",
                (bmi["source_page"],),
            )
        )
    if bp and (bp["systolic"] >= BP_SYSTOLIC_LIMIT or bp["diastolic"] >= BP_DIASTOLIC_LIMIT):
        flags.append(
            Flag(
                "UNCONTROLLED_BP",
                "high",
                f"Blood pressure {bp['systolic']}/{bp['diastolic']} is at or above "
                f"{BP_SYSTOLIC_LIMIT}/{BP_DIASTOLIC_LIMIT}.",
                (bp["source_page"],),
            )
        )
    if smoker and smoker["value"] == "current" and htn:
        flags.append(
            Flag(
                "SMOKER_WITH_HYPERTENSION",
                "high",
                "Current smoker with hypertension.",
                (smoker["source_page"], htn["source_page"]),
            )
        )
    if t2dm and bmi and bmi["value"] >= BMI_OBESE:
        flags.append(
            Flag(
                "DIABETES_WITH_OBESITY",
                "medium",
                f"Type 2 diabetes with BMI {bmi['value']} (≥ {BMI_OBESE}).",
                (t2dm["source_page"], bmi["source_page"]),
            )
        )
    missing = [k for k in ("bmi", "blood_pressure", "smoker_status") if not extraction.get(k)]
    if missing:
        flags.append(
            Flag(
                "MISSING_KEY_DATA",
                "info",
                "Not in the document: "
                + ", ".join(missing)
                + ". Consider requesting this evidence.",
            )
        )
    return flags


def flags_as_dicts(flags: list[Flag]) -> list[dict]:
    return [{**asdict(f), "pages": list(f.pages)} for f in flags]
