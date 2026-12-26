import json
from pathlib import Path

import pytest

from uw_doc_assistant.config import load_config
from uw_doc_assistant.extract.llm import StructuredLLM
from uw_doc_assistant.normalize import canonical_condition, canonical_dose, canonical_drug
from uw_doc_assistant.redact import RedactedDocument, RedactedPage
from uw_doc_assistant.rules import evaluate_rules
from uw_doc_assistant.summary import check_citations, summarize

ROOT = Path(__file__).resolve().parents[1]


def facts(**over):
    base = {
        "diagnoses": [],
        "medications": [],
        "dates": {"exam_date": None, "report_date": None},
        "bmi": {"value": 27.0, "evidence": "BMI 27.0", "source_page": 1},
        "blood_pressure": {
            "systolic": 120,
            "diastolic": 80,
            "evidence": "120/80",
            "source_page": 1,
        },
        "smoker_status": {"value": "never", "evidence": "Never smoker", "source_page": 2},
    }
    base.update(over)
    return base


def ids(extraction):
    return {f.rule_id for f in evaluate_rules(extraction)}


def dx(name, status="current"):
    return {"name": name, "status": status, "evidence": name, "source_page": 1}


def test_healthy_applicant_has_no_flags():
    assert ids(facts()) == set()


@pytest.mark.parametrize("bmi,flag", [(35.0, False), (35.1, True), (41.0, True)])
def test_bmi_threshold_is_strictly_above_35(bmi, flag):
    f = facts(bmi={"value": bmi, "evidence": "", "source_page": 1})
    assert ("BMI_OVER_35" in ids(f)) is flag


@pytest.mark.parametrize("s,d,flag", [(139, 89, False), (140, 80, True), (120, 90, True)])
def test_uncontrolled_bp(s, d, flag):
    f = facts(blood_pressure={"systolic": s, "diastolic": d, "evidence": "", "source_page": 1})
    assert ("UNCONTROLLED_BP" in ids(f)) is flag


def test_smoker_with_hypertension_uses_synonyms_and_current_status():
    smoker = {"value": "current", "evidence": "Smokes 1/2 ppd", "source_page": 2}
    assert "SMOKER_WITH_HYPERTENSION" in ids(facts(smoker_status=smoker, diagnoses=[dx("HTN")]))
    past = facts(smoker_status=smoker, diagnoses=[dx("hypertension", "past")])
    assert "SMOKER_WITH_HYPERTENSION" not in ids(past)
    former = {"value": "former", "evidence": "quit", "source_page": 2}
    assert "SMOKER_WITH_HYPERTENSION" not in ids(facts(smoker_status=former, diagnoses=[dx("HTN")]))


def test_diabetes_with_obesity_and_missing_data():
    f = facts(bmi={"value": 31.0, "evidence": "", "source_page": 1}, diagnoses=[dx("T2DM")])
    assert "DIABETES_WITH_OBESITY" in ids(f)
    missing = facts(bmi=None, smoker_status=None)
    flags = evaluate_rules(missing)
    assert [f.rule_id for f in flags] == ["MISSING_KEY_DATA"]
    assert "bmi" in flags[0].message and "smoker_status" in flags[0].message


def test_rules_run_on_label_shape():
    lab = json.loads((ROOT / "data" / "labels" / "doc_04.json").read_text())["facts"]
    assert "BMI_OVER_35" in ids(lab)


@pytest.mark.parametrize(
    "raw,canon",
    [
        ("HTN", "hypertension"),
        ("High blood pressure", "hypertension"),
        ("acid reflux", "gastroesophageal reflux disease"),
        ("generalised anxiety disorder", "generalized anxiety disorder"),
        ("T2DM (since 2019)", "type 2 diabetes mellitus"),
        ("s/p appendectomy", "s/p appendectomy"),
    ],
)
def test_canonical_condition(raw, canon):
    assert canonical_condition(raw) == canon


def test_canonical_drug_and_dose():
    assert canonical_drug("Albuterol inhaler") == "albuterol"
    assert canonical_dose("20mg") == "20 mg" and canonical_dose("110 MCG") == "110 mcg"
    assert canonical_dose("400meg") == "400 meg"  # OCR errors are not silently fixed
    assert canonical_dose(None) is None


@pytest.fixture
def doc():
    return RedactedDocument(
        doc_id="d",
        pages=[
            RedactedPage(page_no=1, text="BP 138/86 after rest. BMI 31.2.", method="text"),
            RedactedPage(page_no=2, text="Metformin 500 mg bid. Quit smoking 2015.", method="text"),
        ],
    )


def test_citation_check_catches_wrong_page_and_bad_numbers(doc):
    good = {"bullets": [{"text": "BP 138/86, BMI 31.2", "source_pages": [1]}] * 5}
    c = check_citations(good, doc)
    assert c["bullets_ok"] and c["numbers_unsupported"] == 0 and c["numbers_checked"] == 10
    bad = {
        "bullets": [
            {"text": "Metformin 500 mg", "source_pages": [1]},
            {"text": "BP 150/90", "source_pages": [1]},
            {"text": "x", "source_pages": [7]},
        ]
    }
    c = check_citations(bad, doc)
    assert not c["bullets_ok"] and c["numbers_unsupported"] == 2
    assert c["invalid_or_missing_citations"] == 1


def test_summarize_with_mocked_llm(tmp_path, doc):
    from types import SimpleNamespace

    answer = {"bullets": [{"text": f"fact {i}", "source_pages": [1]} for i in range(5)]}

    def parse(**kw):
        msg = SimpleNamespace(parsed=kw["response_format"](**answer), refusal=None)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=msg, finish_reason="stop")],
            model="m",
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        )

    cfg = load_config()
    cfg["llm"].update(provider="openai", model="m")
    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    summary, log = summarize(StructuredLLM(cfg, tmp_path, client=fake), doc)
    assert len(summary["bullets"]) == 5 and log["error"] is None


def test_summary_overclaim_checks(doc):
    from uw_doc_assistant.summary import document_has_conflicts

    conflict_doc = RedactedDocument(
        doc_id="c",
        pages=[
            RedactedPage(
                page_no=1,
                text="FAX P.001/002 Visit 1: BP 150/95. Visit 2: BP 132/84. 04 May 2025",
                method="text",
            )
        ],
    )
    assert document_has_conflicts(conflict_doc)
    assert not document_has_conflicts(doc)  # one BP only; 'P.001/002' is not a reading
    summary = {
        "bullets": [
            {"text": "Latest BP after rest 132/84 on 4 May 2025", "source_pages": [1]},
            {"text": "No conflicting readings noted", "source_pages": [1]},
            {"text": "Underwriter should verify the dose", "source_pages": [1]},
            {"text": "Earlier BP 150/95", "source_pages": [1]},
            {"text": "Fact", "source_pages": [1]},
        ]
    }
    c = check_citations(summary, conflict_doc)
    assert c["rest_claims_unsupported"] == 1 and c["no_conflict_claims_wrong"] == 1
    assert c["advice_bullets"] == 1
    assert c["numbers_unsupported"] == 0  # '4 May' matches '04 May' on the page


def test_lab_judgement_check_and_citation_completion():
    from uw_doc_assistant.summary import complete_citations

    d = RedactedDocument(
        doc_id="x",
        pages=[
            RedactedPage(page_no=1, text="Visit 2025-12-04. BP 150/89.", method="text"),
            RedactedPage(
                page_no=2, text="HbA1c 7.6 % (< 5.7 %). Exam 2025-12-04 report.", method="text"
            ),
            RedactedPage(page_no=3, text="Signed 2025-12-10.", method="text"),
        ],
    )
    s = {
        "bullets": [
            {"text": "BP 150/89 on 2025-12-04", "source_pages": [1]},
            {"text": "HbA1c 7.6%, within normal range", "source_pages": [2]},
            {"text": "Signed 2025-12-10", "source_pages": [1]},
            {"text": "x", "source_pages": [1]},
            {"text": "y", "source_pages": [1]},
        ]
    }
    assert check_citations(s, d)["lab_judgements"] == 1
    assert complete_citations(s, d) == 1  # 2025-12-10 is only on page 3; added
    assert s["bullets"][2]["source_pages"] == [1, 3]
    assert check_citations(s, d)["numbers_unsupported"] == 0
