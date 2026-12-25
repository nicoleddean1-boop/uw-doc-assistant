"""Step 1 of generation: the ground truth for each applicant, decided before any text exists.

The truth is a plain dict of values plus "difficulty features" (conflicting readings, planned
dose change, ...). The renderer then writes text from it and records where each value landed.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from faker import Faker

from uw_doc_assistant.synth.vocab import CONDITIONS, DOSE_UP, NEGATABLE, PAST_CONDITIONS

TEMPLATES = ["aps", "letter", "soap", "paramed"]
CLINIC_TYPES = ["Medical Practice", "Family Clinic", "Health Centre"]


def feature_schedule(n: int, n_scans: int, rng: random.Random) -> list[dict]:
    """Spread the hard cases across documents so every trap is covered several times."""

    def pick(k: int) -> set[int]:
        return set(rng.sample(range(n), k))

    scans: set[int] = set()
    by_template: dict[str, list[int]] = {t: [] for t in TEMPLATES}
    for i in range(n):
        by_template[TEMPLATES[i % 4]].append(i)
    for k in range(n_scans):  # spread scans over the templates, one per template per round
        t = TEMPLATES[k % len(TEMPLATES)]
        candidates = [i for i in by_template[t] if i not in scans]
        if candidates:
            scans.add(rng.choice(candidates))

    bp_conflict = pick(round(n * 0.55))
    bmi_conflict = pick(round(n * 0.27))
    planned_dose = pick(round(n * 0.27))
    bmi_missing = set(rng.sample(sorted(set(range(n)) - bmi_conflict), 2))
    smoker_plan = ["never"] * 7 + ["former"] * 4 + ["current"] * 3 + [None]
    smoker_plan = (smoker_plan * (n // len(smoker_plan) + 1))[:n]
    rng.shuffle(smoker_plan)
    return [
        {
            "template": TEMPLATES[i % 4],
            "is_scan": i in scans,
            "bp_conflict": i in bp_conflict,
            "bmi_conflict": i in bmi_conflict,
            "bmi_missing": i in bmi_missing,
            "planned_dose": i in planned_dose,
            "smoker": smoker_plan[i],
            "fax_cover": rng.random() < 0.2,
            "lab_page": rng.random() < 0.4,
        }
        for i in range(n)
    ]


def _bmi_measurements(rng: random.Random, imperial: bool, target: float) -> dict:
    h_cm = rng.randint(155, 192)
    if imperial:
        h_in = round(h_cm / 2.54)
        w_lb = round(target * h_in**2 / 703)
        bmi = round(703 * w_lb / h_in**2, 1)
        return {"imperial": True, "h_in": h_in, "w_lb": w_lb, "bmi": bmi}
    w_kg = round(target * (h_cm / 100) ** 2)
    bmi = round(w_kg / (h_cm / 100) ** 2, 1)
    return {"imperial": False, "h_cm": h_cm, "w_kg": w_kg, "bmi": bmi}


def make_truth(i: int, feat: dict, rng: random.Random, fake: Faker) -> dict:
    """Generate one applicant's true facts and fake identity."""
    exam = date(2025, 1, 6) + timedelta(days=rng.randint(0, 500))
    report = exam + timedelta(days=rng.randint(2, 18))
    prior = exam - timedelta(days=rng.randint(180, 520))

    n_cur = rng.randint(1, 4)
    current = rng.sample(sorted(CONDITIONS), n_cur)
    diagnoses = [
        {"name": c, "status": "current", "since": rng.randint(2008, exam.year - 1)} for c in current
    ]
    n_past = rng.choice([0, 1, 1, 2])
    for p in rng.sample(sorted(PAST_CONDITIONS), n_past):
        diagnoses.append({"name": p, "status": "past", "since": rng.randint(2000, 2022)})

    meds = []
    for c in current:
        options = CONDITIONS[c]["meds"]
        if not options:
            continue
        for drug, doses, freq in rng.sample(
            options, rng.choice([1, 1, 2]) if len(options) > 1 else 1
        ):
            meds.append({"name": drug, "dose": rng.choice(doses), "frequency": freq, "for": c})

    # planned (future) dose change applies to one medication whose dose can actually change
    planned = None
    changeable = [m for m in meds if DOSE_UP[m["dose"]] != m["dose"]]
    if feat["planned_dose"] and changeable:
        m = rng.choice(changeable)
        planned = {"name": m["name"], "to_dose": DOSE_UP[m["dose"]], "frequency": m["frequency"]}
    # in SOAP notes the earlier visit lists a different (old) dose for one medication
    old_dose = None
    if feat["template"] == "soap" and changeable:
        m = rng.choice(changeable)
        old_dose = {"name": m["name"], "dose": DOSE_UP[m["dose"]], "frequency": m["frequency"]}

    imperial = rng.random() < 0.4
    target = rng.choice([22.5, 24.0, 26.5, 28.0, 30.5, 33.0, 36.5, 38.0])
    bmi = None if feat["bmi_missing"] else _bmi_measurements(rng, imperial, target)
    bmi_old = None
    if bmi and feat["bmi_conflict"]:
        bmi_old = _bmi_measurements(rng, imperial, target + rng.choice([-3.5, -2.5, 2.5, 4.0]))

    sys_, dia = rng.randint(114, 160), rng.randint(70, 98)
    bp = {"systolic": sys_, "diastolic": dia}
    bp_other = None
    if feat["bp_conflict"]:
        bp_other = {"systolic": sys_ + rng.randint(12, 26), "diastolic": dia + rng.randint(5, 12)}

    negatable = [
        k
        for k, contradicts in NEGATABLE.items()
        if not contradicts & {d["name"] for d in diagnoses}
    ]
    negations = rng.sample(negatable, 3)

    sex = rng.choice(["F", "M"])
    name = fake.name_female() if sex == "F" else fake.name_male()
    return {
        "doc_id": f"doc_{i + 1:02d}",
        **feat,
        "sex": sex,
        "exam_date": exam,
        "report_date": report,
        "prior_date": prior,
        "diagnoses": diagnoses,
        "medications": meds,
        "planned": planned,
        "old_dose": old_dose,
        "bmi": bmi,
        "bmi_old": bmi_old,
        "bp": bp,
        "bp_other": bp_other,
        "negations": negations,
        "family": rng.sample(range(6), rng.choice([1, 2])),
        "pii": {
            "patient_name": name,
            "dob": exam - timedelta(days=rng.randint(30 * 365, 64 * 365)),
            "address": fake.address().replace("\n", ", "),
            "phone": fake.phone_number(),
            "mrn": f"MRN {rng.randint(10_000_000, 99_999_999)}",
            "policy_number": f"POL-{rng.randint(100000, 999999)}-{rng.choice('ABCDEFGH')}",
            "physician_name": f"Dr {fake.first_name()} {fake.last_name()}",
            "clinic_phone": fake.phone_number(),
        },
        "clinic": f"{fake.last_name()} {rng.choice(CLINIC_TYPES)}",
        "clinic_address": fake.address().replace("\n", ", "),
    }
