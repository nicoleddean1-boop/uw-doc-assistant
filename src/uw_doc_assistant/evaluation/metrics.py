"""Field-level precision, recall and F1 of an extraction against the ground-truth label.

Matching rules (also in docs/evaluation.md):
- Diagnoses: a prediction matches a true diagnosis when their canonical names are equal
  (normalize.canonical_condition: 'HTN' == 'hypertension'). One-to-one. Status (current/past)
  is scored separately as accuracy on matched pairs.
- Medications, strict: canonical drug name AND canonical dose ('20mg' == '20 mg') AND frequency
  code all equal. Lenient: drug name only. One-to-one.
- Single-value fields: BMI within 0.05; blood pressure both numbers exact; smoking status exact;
  dates exact (ISO).
- Counting: a correct value is a TP. A predicted value that is wrong is a FP *and* the missed
  true value is a FN. Predicting a value when the truth is null is a FP; returning null when the
  truth has a value is a FN. Null == null is correct and counts as nothing.
- Page accuracy: share of TPs whose `source_page` equals the labelled page.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from uw_doc_assistant.normalize import canonical_condition, canonical_dose, canonical_drug

SCALARS = ("bmi", "blood_pressure", "smoker_status", "exam_date", "report_date")
FIELDS = ("diagnoses", "medications") + SCALARS


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    page_ok: int = 0  # among TPs

    def add(self, other: Counts) -> None:
        self.tp += other.tp
        self.fp += other.fp
        self.fn += other.fn
        self.page_ok += other.page_ok

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 1.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 1.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0


@dataclass
class DocScore:
    doc_id: str
    by_field: dict[str, Counts] = field(default_factory=dict)
    status_correct: int = 0
    status_total: int = 0
    med_lenient: Counts = field(default_factory=Counts)
    false_positives: list[dict] = field(default_factory=list)  # for error analysis
    false_negatives: list[dict] = field(default_factory=list)
    matched_keys: set = field(default_factory=set)  # keys of TPs, to spot duplicates

    def total(self) -> Counts:
        c = Counts()
        for v in self.by_field.values():
            c.add(v)
        return c


def _scalar(facts: dict, name: str):
    if name in ("exam_date", "report_date"):
        return facts["dates"].get(name)
    return facts.get(name)


def _scalar_key(name: str, fact: dict | None):
    if fact is None:
        return None
    if name == "bmi":
        return round(float(fact["value"]), 1)
    if name == "blood_pressure":
        return (int(fact["systolic"]), int(fact["diastolic"]))
    return str(fact["value"])


def _match_lists(pred, true, key):
    """One-to-one greedy match on key(); returns (pairs, unmatched_pred, unmatched_true)."""
    used = set()
    pairs = []
    for t in true:
        for i, p in enumerate(pred):
            if i not in used and key(p) == key(t):
                used.add(i)
                pairs.append((p, t))
                break
    unmatched_true = [t for t in true if not any(t is pt for _, pt in pairs)]
    return pairs, [p for i, p in enumerate(pred) if i not in used], unmatched_true


def score_document(doc_id: str, pred: dict | None, truth: dict) -> DocScore:
    """Score one extraction (None = the call failed: everything true counts as missed)."""
    s = DocScore(doc_id)
    pred = pred or {"diagnoses": [], "medications": [], "dates": {}}

    # diagnoses
    def dkey(d):
        return canonical_condition(d["name"])

    pairs, fp, fn = _match_lists(pred["diagnoses"], truth["diagnoses"], dkey)
    s.by_field["diagnoses"] = Counts(
        len(pairs), len(fp), len(fn), sum(p["source_page"] == t["source_page"] for p, t in pairs)
    )
    s.matched_keys |= {("diagnoses", dkey(p)) for p, _ in pairs}
    s.status_total = len(pairs)
    s.status_correct = sum(p["status"] == t["status"] for p, t in pairs)
    s.false_positives += [{"field": "diagnoses", **p} for p in fp]
    s.false_negatives += [{"field": "diagnoses", **t} for t in fn]

    # medications
    def mkey(m):
        return (canonical_drug(m["name"]), canonical_dose(m["dose"]), m["frequency"])

    pairs, fp, fn = _match_lists(pred["medications"], truth["medications"], mkey)
    s.by_field["medications"] = Counts(
        len(pairs), len(fp), len(fn), sum(p["source_page"] == t["source_page"] for p, t in pairs)
    )
    s.matched_keys |= {("medications", mkey(p)) for p, _ in pairs}
    s.false_positives += [{"field": "medications", **p} for p in fp]
    s.false_negatives += [{"field": "medications", **t} for t in fn]
    lp, lfp, lfn = _match_lists(
        pred["medications"], truth["medications"], lambda m: canonical_drug(m["name"])
    )
    s.med_lenient = Counts(len(lp), len(lfp), len(lfn))

    # single-value fields
    for name in SCALARS:
        p, t = _scalar(pred, name), _scalar(truth, name)
        pk, tk = _scalar_key(name, p), _scalar_key(name, t)
        c = Counts()
        if pk is not None and tk is not None and pk == tk:
            c.tp = 1
            c.page_ok = int(p["source_page"] == t["source_page"])
        else:
            if pk is not None:
                c.fp = 1
                s.false_positives.append({"field": name, **p})
            if tk is not None:
                c.fn = 1
                s.false_negatives.append({"field": name, **t})
        s.by_field[name] = c
    return s


def aggregate(scores: list[DocScore]) -> dict:
    """Micro-averaged totals, per field and overall."""
    per_field = {f: Counts() for f in FIELDS}
    total, lenient = Counts(), Counts()
    status_c = status_t = 0
    for s in scores:
        for f, c in s.by_field.items():
            per_field[f].add(c)
        total.add(s.total())
        lenient.add(s.med_lenient)
        status_c += s.status_correct
        status_t += s.status_total
    return {
        "total": total,
        "per_field": per_field,
        "med_lenient": lenient,
        "status_accuracy": status_c / status_t if status_t else float("nan"),
        "page_accuracy": total.page_ok / total.tp if total.tp else float("nan"),
    }
