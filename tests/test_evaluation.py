import copy

import pytest

from uw_doc_assistant.evaluation.grounding import ground_extraction, trap_kind, value_in_evidence
from uw_doc_assistant.evaluation.metrics import Counts, score_document
from uw_doc_assistant.evaluation.run import bootstrap_ci, consistency, paired_bootstrap

TRUTH = {
    "diagnoses": [
        {
            "name": "hypertension",
            "status": "current",
            "evidence": "HTN (since 2019)",
            "source_page": 1,
        },
        {
            "name": "appendicitis",
            "status": "past",
            "evidence": "s/p appendectomy 2012",
            "source_page": 1,
        },
    ],
    "medications": [
        {
            "name": "lisinopril",
            "dose": "10 mg",
            "frequency": "qd",
            "evidence": "Lisinopril 10 mg qd",
            "source_page": 2,
        },
    ],
    "bmi": {"value": 28.4, "evidence": "BMI 28.4", "source_page": 2},
    "smoker_status": None,
    "blood_pressure": {"systolic": 134, "diastolic": 82, "evidence": "134/82", "source_page": 2},
    "dates": {
        "exam_date": {"value": "2025-03-14", "evidence": "03/14/2025", "source_page": 1},
        "report_date": None,
    },
}
PAGES = [
    "Seen 03/14/2025. HTN (since 2019). s/p appendectomy 2012. No history of diabetes.",
    "Lisinopril 10 mg qd. BP 150/95 on arrival, 134/82 after rest. BMI 28.4.",
]


def test_perfect_prediction():
    s = score_document("d", copy.deepcopy(TRUTH), TRUTH)
    t = s.total()
    assert (t.tp, t.fp, t.fn) == (6, 0, 0)  # smoker null==null and report_date null count 0
    assert s.status_correct == s.status_total == 2


def test_synonyms_and_dose_format_match():
    pred = copy.deepcopy(TRUTH)
    pred["diagnoses"][0]["name"] = "HTN"
    pred["medications"][0]["dose"] = "10mg"
    assert score_document("d", pred, TRUTH).total().fp == 0


def test_wrong_value_is_fp_and_fn_and_null_rules():
    pred = copy.deepcopy(TRUTH)
    pred["blood_pressure"] = {
        "systolic": 150,
        "diastolic": 95,
        "evidence": "150/95",
        "source_page": 2,
    }
    pred["smoker_status"] = {"value": "never", "evidence": "x", "source_page": 1}  # truth null
    pred["bmi"] = None  # truth 28.4
    s = score_document("d", pred, TRUTH)
    assert (s.by_field["blood_pressure"].fp, s.by_field["blood_pressure"].fn) == (1, 1)
    assert s.by_field["smoker_status"].fp == 1 and s.by_field["bmi"].fn == 1


def test_duplicate_is_a_false_positive_and_failed_call_misses_everything():
    pred = copy.deepcopy(TRUTH)
    pred["diagnoses"].append(dict(pred["diagnoses"][0]))
    s = score_document("d", pred, TRUTH)
    assert s.by_field["diagnoses"].fp == 1
    assert ("diagnoses", "hypertension") in s.matched_keys
    assert score_document("d", None, TRUTH).total().fn == 6


def test_counts_f1():
    c = Counts(tp=8, fp=2, fn=2)
    assert c.precision == 0.8 and c.recall == 0.8 and c.f1 == pytest.approx(0.8)


def test_grounding_accepts_true_facts():
    g = ground_extraction(TRUTH, PAGES)
    assert all(r["grounded"] for r in g), g
    assert all(r["page_ok"] for r in g)


def test_grounding_flags_invented_and_mismatched_facts():
    pred = copy.deepcopy(TRUTH)
    pred["diagnoses"].append(
        {"name": "asthma", "status": "current", "evidence": "asthma", "source_page": 1}
    )  # not in the text: hallucination
    pred["bmi"] = {"value": 31.0, "evidence": "BMI 28.4", "source_page": 2}  # value not in quote
    pred["blood_pressure"]["source_page"] = 1  # real quote, wrong page
    g = {(r["field"], r["evidence"]): r for r in ground_extraction(pred, PAGES)}
    assert not g[("diagnoses", "asthma")]["grounded"]
    assert not g[("bmi", "BMI 28.4")]["grounded"]
    bp = g[("blood_pressure", "134/82")]
    assert bp["grounded"] and not bp["page_ok"]


def test_value_in_evidence_dates_and_meds():
    assert value_in_evidence("exam_date", {"value": "2025-03-14", "evidence": "March 14, 2025"})
    assert value_in_evidence(
        "medications",
        {"name": "albuterol", "dose": "100 mcg", "evidence": "Albuterol inhaler 100mcg prn"},
    )
    assert not value_in_evidence(
        "medications",
        {"name": "albuterol", "dose": "100 mcg", "evidence": "Albuterol inhaler 400meg"},
    )


def test_trap_detection():
    distractors = [
        {"kind": "superseded_bp", "text": "150/95", "source_page": 2},
        {"kind": "family_history", "text": "Mother: breast cancer", "source_page": 1},
    ]
    assert (
        trap_kind(
            {"field": "blood_pressure", "systolic": 150, "diastolic": 95, "evidence": "BP 150/95"},
            distractors,
        )
        == "superseded_bp"
    )
    assert (
        trap_kind({"field": "diagnoses", "evidence": "Mother: breast cancer"}, distractors)
        == "family_history"
    )
    assert trap_kind({"field": "diagnoses", "evidence": "asthma"}, distractors) is None


def test_bootstrap_is_seeded_and_paired_diff_of_identical_runs_is_zero():
    scores = [score_document(f"d{i}", copy.deepcopy(TRUTH), TRUTH) for i in range(5)]
    bad = copy.deepcopy(TRUTH)
    bad["bmi"] = None
    scores[0] = score_document("d0", bad, TRUTH)
    assert bootstrap_ci(scores) == bootstrap_ci(scores)
    d = paired_bootstrap(scores, scores)
    assert d["diff"] == 0 and d["ci_low"] == d["ci_high"] == 0


def test_consistency_counts_duplicates(tmp_path):
    import json

    runs = []
    for i, extra in enumerate([0, 0, 1]):
        d = tmp_path / f"r{i}"
        d.mkdir()
        e = copy.deepcopy(TRUTH)
        e["diagnoses"] += [dict(e["diagnoses"][0])] * extra
        (d / "doc_01.json").write_text(json.dumps({"extraction": e}))
        runs.append(d)
    c = consistency(runs)
    assert c["doc_identical"] == 0 and c["field_pairs"] - c["field_identical"] == 1


def test_ocr_uncertain_flag_uses_numeric_low_confidence_words():
    from uw_doc_assistant.evaluation.grounding import mark_ocr_uncertain

    rows = [
        {"evidence": "Albuterol inhaler ~ 400mcg as needed", "source_page": 1},
        {"evidence": "Fluticasone 110 mcg “bid", "source_page": 1},
        {"evidence": "BMI 22.5", "source_page": 2},
    ]
    mark_ocr_uncertain(rows, [["400mcg", "“bid", "~"], []])
    assert [r["ocr_uncertain"] for r in rows] == [True, False, False]


def test_canonical_dose_drops_ocr_marks_but_keeps_wrong_numbers():
    from uw_doc_assistant.normalize import canonical_dose

    assert canonical_dose("~ 400mcg") == canonical_dose("~400mcg") == "400 mcg"
    assert canonical_dose("400mcg") != canonical_dose("100 mcg")
