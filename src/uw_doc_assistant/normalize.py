"""Shared matching rules: canonical condition and drug names, doses and frequencies.

Used by the rules layer (phase 5) and the evaluation (phase 6), so both read names the same way.
The synonym table is built from the project vocabulary plus common variants (British spellings,
lay terms). A production system would map to a terminology such as SNOMED CT or ICD-10 instead.
"""

from __future__ import annotations

import re

from uw_doc_assistant.synth.vocab import CONDITIONS, PAST_CONDITIONS

EXTRA_SYNONYMS = {
    "high blood pressure": "hypertension",
    "essential hypertension": "hypertension",
    "htn": "hypertension",
    "type 2 diabetes": "type 2 diabetes mellitus",
    "type ii diabetes mellitus": "type 2 diabetes mellitus",
    "diabetes mellitus type 2": "type 2 diabetes mellitus",
    "dm2": "type 2 diabetes mellitus",
    "t2dm": "type 2 diabetes mellitus",
    "niddm": "type 2 diabetes mellitus",
    "hyperlipidaemia": "hyperlipidemia",
    "high cholesterol": "hyperlipidemia",
    "dyslipidemia": "hyperlipidemia",
    "dyslipidaemia": "hyperlipidemia",
    "hypercholesterolemia": "hyperlipidemia",
    "underactive thyroid": "hypothyroidism",
    "gord": "gastroesophageal reflux disease",
    "gerd": "gastroesophageal reflux disease",
    "acid reflux": "gastroesophageal reflux disease",
    "gastro-oesophageal reflux disease": "gastroesophageal reflux disease",
    "gastroesophageal reflux": "gastroesophageal reflux disease",
    "depression": "major depressive disorder",
    "mdd": "major depressive disorder",
    "mild persistent asthma": "asthma",
    "obstructive sleep apnoea": "obstructive sleep apnea",
    "osa": "obstructive sleep apnea",
    "af": "atrial fibrillation",
    "afib": "atrial fibrillation",
    "paroxysmal atrial fibrillation": "atrial fibrillation",
    "oa": "osteoarthritis",
    "osteoarthritis of the knees": "osteoarthritis",
    "knee osteoarthritis": "osteoarthritis",
    "migraine without aura": "migraine",
    "cad": "coronary artery disease",
    "gad": "generalized anxiety disorder",
    "generalised anxiety disorder": "generalized anxiety disorder",
    "anxiety": "generalized anxiety disorder",
    "appendectomy": "appendicitis",
    "dvt": "deep vein thrombosis",
    "provoked dvt": "deep vein thrombosis",
    "hodgkin's lymphoma": "hodgkin lymphoma",
    "hepatitis c virus": "hepatitis c",
    "hcv": "hepatitis c",
    "kidney stones": "nephrolithiasis",
    "community-acquired pneumonia": "pneumonia",
    "fractured left wrist": "wrist fracture",
    "distal radius fracture": "wrist fracture",
    "left wrist fracture": "wrist fracture",
}


def _clean(s: str) -> str:
    s = s.lower().strip().strip(".")
    s = re.sub(r"\s*\((since|diagnosed)[^)]*\)", "", s)
    return re.sub(r"\s+", " ", s)


def _build() -> dict[str, str]:
    table = {}
    for canon, c in CONDITIONS.items():
        table[_clean(canon)] = canon
        for alias in c["aliases"]:
            table[_clean(alias)] = canon
    for canon in PAST_CONDITIONS:
        table[_clean(canon)] = canon
    table.update({_clean(k): v for k, v in EXTRA_SYNONYMS.items()})
    return table


SYNONYMS = _build()


def canonical_condition(name: str) -> str:
    """Map a condition name to its canonical form; unknown names are returned cleaned."""
    s = _clean(name)
    return SYNONYMS.get(s, s)


def canonical_drug(name: str) -> str:
    s = _clean(name)
    s = re.sub(r"\b(inhaler|tablets?|tabs?|er|xr|sr)\b", "", s).strip()
    return {"salbutamol": "albuterol"}.get(s, s)


def canonical_dose(dose: str | None) -> str | None:
    """'20mg' -> '20 mg', '~ 400mcg' -> '400 mcg' (OCR marks dropped); a wrong number stays
    wrong on purpose, so OCR errors still count."""
    if not dose:
        return None
    m = re.fullmatch(r"[\s~\-|'\"“”]*(\d+(?:\.\d+)?)\s*([a-zA-Z]+)[\s.]*", dose)
    if not m:
        return dose.strip().lower()
    num = m.group(1).rstrip("0").rstrip(".") if "." in m.group(1) else m.group(1)
    return f"{num} {m.group(2).lower()}"
