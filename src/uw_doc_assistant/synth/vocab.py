"""Medical vocabulary for the synthetic generator.

Each current condition has the aliases a doctor might write (abbreviations included) and the
medications that typically treat it. Doses are normalised strings; frequencies are canonical codes.
"""

from __future__ import annotations

# canonical name -> aliases, list of (drug, [doses], canonical frequency)
CONDITIONS: dict[str, dict] = {
    "hypertension": {
        "aliases": ["HTN", "Hypertension", "essential hypertension", "high blood pressure"],
        "meds": [
            ("lisinopril", ["10 mg", "20 mg"], "qd"),
            ("amlodipine", ["5 mg", "10 mg"], "qd"),
            ("losartan", ["50 mg"], "qd"),
        ],
    },
    "type 2 diabetes mellitus": {
        "aliases": ["T2DM", "Type 2 diabetes", "DM2", "type 2 diabetes mellitus"],
        "meds": [
            ("metformin", ["500 mg", "1000 mg"], "bid"),
            ("empagliflozin", ["10 mg"], "qd"),
        ],
    },
    "hyperlipidemia": {
        "aliases": ["HLD", "Hyperlipidaemia", "high cholesterol", "dyslipidemia"],
        "meds": [("atorvastatin", ["20 mg", "40 mg"], "qhs"), ("rosuvastatin", ["10 mg"], "qd")],
    },
    "hypothyroidism": {
        "aliases": ["Hypothyroidism", "underactive thyroid"],
        "meds": [("levothyroxine", ["50 mcg", "75 mcg", "100 mcg"], "qd")],
    },
    "gastroesophageal reflux disease": {
        "aliases": ["GERD", "GORD", "acid reflux"],
        "meds": [("omeprazole", ["20 mg"], "qd"), ("pantoprazole", ["40 mg"], "qd")],
    },
    "major depressive disorder": {
        "aliases": ["MDD", "Depression", "major depressive disorder"],
        "meds": [("sertraline", ["50 mg", "100 mg"], "qd"), ("escitalopram", ["10 mg"], "qd")],
    },
    "asthma": {
        "aliases": ["Asthma", "mild persistent asthma"],
        "meds": [("albuterol", ["100 mcg"], "prn"), ("fluticasone", ["110 mcg"], "bid")],
    },
    "obstructive sleep apnea": {
        "aliases": ["OSA", "obstructive sleep apnoea"],
        "meds": [],
    },
    "atrial fibrillation": {
        "aliases": ["AF", "AFib", "paroxysmal atrial fibrillation"],
        "meds": [("apixaban", ["5 mg"], "bid"), ("metoprolol", ["25 mg"], "bid")],
    },
    "osteoarthritis": {
        "aliases": ["OA", "Osteoarthritis of the knees"],
        "meds": [("naproxen", ["500 mg"], "bid")],
    },
    "migraine": {
        "aliases": ["Migraine", "migraine without aura"],
        "meds": [("sumatriptan", ["50 mg"], "prn")],
    },
    "coronary artery disease": {
        "aliases": ["CAD", "coronary artery disease"],
        "meds": [("aspirin", ["81 mg"], "qd"), ("clopidogrel", ["75 mg"], "qd")],
    },
    "generalized anxiety disorder": {
        "aliases": ["GAD", "generalised anxiety disorder"],
        "meds": [("buspirone", ["10 mg"], "bid")],
    },
}

# canonical past condition -> phrases with {year}; these are resolved/treated (status "past")
PAST_CONDITIONS: dict[str, list[str]] = {
    "appendicitis": ["s/p appendectomy {year}", "appendicitis, appendectomy in {year}"],
    "deep vein thrombosis": [
        "DVT {year}, completed 6 months anticoagulation",
        "provoked DVT ({year})",
    ],
    "hodgkin lymphoma": ["Hodgkin lymphoma {year}, in remission", "hx Hodgkin lymphoma ({year})"],
    "hepatitis c": ["hepatitis C, treated, SVR {year}", "HCV treated in {year}, cured"],
    "nephrolithiasis": ["kidney stones {year}", "nephrolithiasis ({year}), resolved"],
    "pneumonia": ["community-acquired pneumonia {year}, resolved", "pneumonia in {year}"],
    "wrist fracture": ["fractured left wrist {year}", "distal radius fracture ({year})"],
}

# conditions that may appear in a negated sentence, with what they would contradict
NEGATABLE: dict[str, set[str]] = {
    "diabetes": {"type 2 diabetes mellitus"},
    "stroke": set(),
    "heart disease": {"coronary artery disease", "atrial fibrillation"},
    "cancer": {"hodgkin lymphoma"},
    "COPD": {"asthma"},
    "seizures": set(),
    "hepatitis": {"hepatitis c"},
    "kidney disease": {"nephrolithiasis"},
}

FAMILY_HISTORY = [
    "Father: myocardial infarction at age 58",
    "Mother: breast cancer, diagnosed at 62",
    "Brother: type 1 diabetes",
    "Mother: stroke at 70",
    "Father: colon cancer at 66",
    "Sister: multiple sclerosis",
]

FREQ_TEXT = {
    "qd": ["qd", "once daily", "daily", "OD"],
    "bid": ["bid", "BID", "twice daily", "b.i.d."],
    "tid": ["tid", "three times daily"],
    "qhs": ["qhs", "at night", "nightly"],
    "prn": ["prn", "as needed", "PRN"],
    "weekly": ["weekly", "once a week"],
}

DOSE_UP = {  # for planned or past dose changes: current dose -> a different dose
    "10 mg": "20 mg",
    "20 mg": "40 mg",
    "5 mg": "10 mg",
    "500 mg": "1000 mg",
    "1000 mg": "500 mg",
    "50 mg": "100 mg",
    "100 mg": "50 mg",
    "40 mg": "20 mg",
    "50 mcg": "75 mcg",
    "75 mcg": "100 mcg",
    "100 mcg": "75 mcg",
    "25 mg": "50 mg",
    "110 mcg": "220 mcg",
    "81 mg": "81 mg",
    "75 mg": "75 mg",
}
