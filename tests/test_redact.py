import pytest

from uw_doc_assistant.ingest import ingest_pdf
from uw_doc_assistant.redact import redact_document, redact_text
from uw_doc_assistant.redaction_eval import evaluate_redaction, is_present, name_tokens

SAMPLE = (
    "Re: Simon Cunningham-Jones, DOB 16 Mar 1966, MRN 18544814, policy POL-657557-D\n"
    "Address: Flat 84a, Wood Villages, Taylormouth, W5F 7PH. Tel +44191 496 0346.\n"
    "FAX (0114) 4960509 28 Feb 2026 P.001/003\n"
    "Seen on 20 Feb 2026 by Dr Joan Bailey at Lewis Medical Practice.\n"
    "Meds: Metformin 500 mg bid; Lisinopril 20mg qd. BP 138/86. BMI 31.2.\n"
    "2024-05-27 | - | - | 167/84 mmHg. HTN since 2019; hx Hodgkin lymphoma (2010)."
)


@pytest.fixture(scope="module")
def redacted():
    return redact_text(SAMPLE)[0]


@pytest.mark.parametrize(
    "pii",
    [
        "Simon",
        "Cunningham-Jones",
        "16 Mar 1966",
        "18544814",
        "POL-657557-D",
        "Wood Villages",
        "W5F 7PH",
        "496 0346",
        "4960509",
        "Joan",
        "Bailey",
        "Lewis Medical Practice",
    ],
)
def test_pii_removed(redacted, pii):
    assert pii not in redacted


@pytest.mark.parametrize(
    "clinical",
    [
        "28 Feb 2026",
        "20 Feb 2026",
        "Metformin 500 mg bid",
        "Lisinopril 20mg qd",
        "BP 138/86",
        "BMI 31.2",
        "2024-05-27",
        "167/84",
        "HTN since 2019",
        "hx Hodgkin lymphoma (2010)",
    ],
)
def test_clinical_content_kept(redacted, clinical):
    assert clinical in redacted


def test_placeholders_are_typed(redacted):
    assert "<PERSON>" in redacted and "<MRN>" in redacted and "<DATE_OF_BIRTH>" in redacted


def test_eval_helpers():
    assert name_tokens("Dr Mary-Ann Smith") == ["Mary-Ann", "Mary", "Ann", "Smith"]
    assert is_present("DIGITS:4960346", "Tel +44191 496 0346")
    assert not is_present("DIGITS:4960346", "Tel <PHONE_NUMBER>")
    assert is_present("Smith", "Mr Smith.") and not is_present("Smith", "Smithson")


def test_small_corpus_no_leaks_no_clinical_loss(small_corpus, tmp_path):
    root, labels = small_corpus
    pairs = []
    for lab in labels:
        doc = ingest_pdf(root / "data" / "raw" / f"{lab.doc_id}.pdf")
        pairs.append((doc, redact_document(doc)))
    s = evaluate_redaction(pairs, root / "data" / "labels", tmp_path / "r.csv")
    assert s["pii_recall"]["all"]["recall"] >= 0.95
    assert s["clinical_spans_kept"]["rate"] == 1.0
