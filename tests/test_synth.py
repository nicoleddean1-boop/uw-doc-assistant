import json
import random

from faker import Faker

from uw_doc_assistant.config import ROOT, load_config
from uw_doc_assistant.labels import DocLabel
from uw_doc_assistant.synth.generate import norm
from uw_doc_assistant.synth.truth import feature_schedule, make_truth


def test_small_corpus_builds_and_verifies(small_corpus):
    root, labels = small_corpus
    assert len(labels) == 4
    assert sum(lab.is_scan for lab in labels) == 1
    assert {lab.template for lab in labels} == {"aps", "letter", "soap", "paramed"}
    for lab in labels:
        assert (root / "data" / "raw" / f"{lab.doc_id}.pdf").exists()
        assert 2 <= lab.n_pages <= 4


def test_truth_is_deterministic():
    def run():
        rng = random.Random(7)
        Faker.seed(7)
        fake = Faker(["en_GB", "en_US"])
        sched = feature_schedule(4, 1, rng)
        return [make_truth(i, f, random.Random(i), fake) for i, f in enumerate(sched)]

    assert run() == run()


def test_committed_labels_validate_and_traps_differ_from_truth():
    files = sorted((ROOT / "data" / "labels").glob("doc_*.json"))
    assert len(files) == load_config()["data"]["n_documents"]
    for fp in files:
        lab = DocLabel(**json.loads(fp.read_text()))
        bp = lab.facts.blood_pressure
        for d in lab.distractors:
            if d.kind == "superseded_bp":
                assert f"{bp.systolic}/{bp.diastolic}" not in d.text
            if d.kind == "superseded_bmi" and lab.facts.bmi:
                assert f"{lab.facts.bmi.value:.1f}" not in d.text
        names = [m.name for m in lab.facts.medications]
        assert len(names) == len(set(names))


def test_norm_collapses_whitespace():
    assert norm("a\n b\t c ") == "a b c"


def test_schedule_can_make_more_scans_than_templates():
    sched = feature_schedule(30, 8, random.Random(2027))
    assert sum(f["is_scan"] for f in sched) == 8
    assert sum(f["is_scan"] for f in feature_schedule(15, 4, random.Random(42))) == 4
