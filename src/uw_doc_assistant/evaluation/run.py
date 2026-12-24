"""Phase 6: score every prompt variant and write reports/results.csv and friends.

Only existing LLM outputs are scored here; new calls happen through `uw-doc extract` (or
`uw-doc evaluate --run-missing`), so every number can be reproduced from saved outputs.
"""

from __future__ import annotations

import csv
import json
import statistics as st
from pathlib import Path

import numpy as np

from uw_doc_assistant.evaluation.grounding import ground_extraction, iter_facts, trap_kind
from uw_doc_assistant.evaluation.metrics import FIELDS, Counts, DocScore, aggregate, score_document
from uw_doc_assistant.labels import DocLabel
from uw_doc_assistant.redact import RedactedDocument


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate_run(run_dir: Path, labels_dir: Path, redacted_dir: Path) -> dict:
    """Score one folder of extractions (one prompt variant, one repeat)."""
    scores: list[DocScore] = []
    grounding_rows, fp_rows = [], []
    metas = []
    scan_ids = set()
    for f in sorted(run_dir.glob("doc_*.json")):
        out = _load(f)
        doc_id = f.stem
        label = DocLabel(**_load(labels_dir / f"{doc_id}.json"))
        if label.is_scan:
            scan_ids.add(doc_id)
        truth = label.facts.model_dump(mode="json")
        pred = out["extraction"]
        s = score_document(doc_id, pred, truth)
        scores.append(s)
        metas.append(out["meta"])
        red = RedactedDocument(**_load(redacted_dir / f"{doc_id}.json"))
        g = ground_extraction(pred, red.page_texts()) if pred else []
        grounding_rows += [{"doc_id": doc_id, **r} for r in g]
        gmap = {(r["field"], r["evidence"], r["source_page"]): r for r in g}
        distractors = [d.model_dump() for d in label.distractors]
        for fp in s.false_positives:
            r = gmap.get((fp["field"], fp.get("evidence"), fp.get("source_page")), {})
            kind = trap_kind(fp, distractors)
            if kind:
                cat = f"trap:{kind}"
            elif _fp_key(fp) in s.matched_keys:
                cat = "duplicate"
            elif r and not r["grounded"]:
                cat = "ungrounded"
            else:
                cat = "grounded_but_wrong"
            fp_rows.append(
                {
                    "doc_id": doc_id,
                    "field": fp["field"],
                    "category": cat,
                    "evidence": fp.get("evidence"),
                    "source_page": fp.get("source_page"),
                    "scan": label.is_scan,
                }
            )
    agg = aggregate(scores)
    n_facts = len(grounding_rows)
    ungrounded = sum(not r["grounded"] for r in grounding_rows)
    wrong_page = sum(r["grounded"] and not r["page_ok"] for r in grounding_rows)
    failed = sum(m["error"] is not None for m in metas)
    return {
        "scores": scores,
        "agg": agg,
        "grounding": grounding_rows,
        "fp_rows": fp_rows,
        "metas": metas,
        "scan_ids": scan_ids,
        "n_facts": n_facts,
        "hallucination_rate": ungrounded / n_facts if n_facts else float("nan"),
        "ungrounded": ungrounded,
        "wrong_page_citations": wrong_page,
        "failed_calls": failed,
        "traps": sum(r["category"].startswith("trap") for r in fp_rows),
        "duplicates": sum(r["category"] == "duplicate" for r in fp_rows),
        "cost_per_doc": st.mean(m["cost_usd"] for m in metas),
        "latency_per_doc": st.mean(m["latency_s"] for m in metas),
        "tokens_in_per_doc": st.mean(m["input_tokens"] for m in metas),
        "tokens_out_per_doc": st.mean(m["output_tokens"] for m in metas),
    }


def _fp_key(fp: dict):
    from uw_doc_assistant.normalize import canonical_condition, canonical_dose, canonical_drug

    if fp["field"] == "diagnoses":
        return ("diagnoses", canonical_condition(fp["name"]))
    if fp["field"] == "medications":
        return (
            "medications",
            (canonical_drug(fp["name"]), canonical_dose(fp["dose"]), fp["frequency"]),
        )
    return None


def micro_f1(scores: list[DocScore]) -> float:
    c = Counts()
    for s in scores:
        c.add(s.total())
    return c.f1


def bootstrap_ci(scores: list[DocScore], n: int = 10_000, seed: int = 42) -> tuple[float, float]:
    """95% CI of micro F1, resampling documents with replacement."""
    rng = np.random.default_rng(seed)
    tot = np.array([[s.total().tp, s.total().fp, s.total().fn] for s in scores])
    idx = rng.integers(0, len(scores), size=(n, len(scores)))
    tp, fp, fn = (tot[idx].sum(axis=1)).T
    f1 = 2 * tp / np.maximum(2 * tp + fp + fn, 1)
    return float(np.percentile(f1, 2.5)), float(np.percentile(f1, 97.5))


def paired_bootstrap(a: list[DocScore], b: list[DocScore], n: int = 10_000, seed: int = 42):
    """Difference in micro F1 (a - b) on the same documents: mean, 95% CI, P(diff <= 0)."""
    assert [s.doc_id for s in a] == [s.doc_id for s in b]
    rng = np.random.default_rng(seed)
    ta = np.array([[s.total().tp, s.total().fp, s.total().fn] for s in a])
    tb = np.array([[s.total().tp, s.total().fp, s.total().fn] for s in b])
    idx = rng.integers(0, len(a), size=(n, len(a)))

    def f1(t):
        tp, fp, fn = (t[idx].sum(axis=1)).T
        return 2 * tp / np.maximum(2 * tp + fp + fn, 1)

    d = f1(ta) - f1(tb)
    return {
        "diff": micro_f1(a) - micro_f1(b),
        "ci_low": float(np.percentile(d, 2.5)),
        "ci_high": float(np.percentile(d, 97.5)),
        "p_le_0": float((d <= 0).mean()),
    }


def fact_signature(extraction: dict | None) -> dict[str, tuple]:
    """Comparable value per field, ignoring wording of evidence, for consistency checks.

    Lists are compared as sorted tuples (multisets), so a duplicated fact counts as a change.
    """
    from uw_doc_assistant.normalize import canonical_condition, canonical_dose, canonical_drug

    if extraction is None:
        return {f: ("<failed>",) for f in FIELDS}
    sig = {
        "diagnoses": tuple(
            sorted((canonical_condition(d["name"]), d["status"]) for d in extraction["diagnoses"])
        ),
        "medications": tuple(
            sorted(
                (canonical_drug(m["name"]), str(canonical_dose(m["dose"])), str(m["frequency"]))
                for m in extraction["medications"]
            )
        ),
    }
    for f, fact in iter_facts({**extraction, "diagnoses": [], "medications": []}):
        sig[f] = (
            json.dumps(
                {k: v for k, v in fact.items() if k not in ("evidence", "source_page")},
                sort_keys=True,
            ),
        )
    for f in FIELDS:
        sig.setdefault(f, ("null",))
    return sig


def consistency(run_dirs: list[Path]) -> dict:
    """How often answers change across repeated runs of the same prompt."""
    docs = sorted(p.stem for p in run_dirs[0].glob("doc_*.json"))
    field_same = field_total = doc_same = 0
    changed = []
    for d in docs:
        sigs = [fact_signature(_load(r / f"{d}.json")["extraction"]) for r in run_dirs]
        all_same = True
        for f in FIELDS:
            field_total += 1
            if all(s[f] == sigs[0][f] for s in sigs[1:]):
                field_same += 1
            else:
                all_same = False
                changed.append(
                    {"doc_id": d, "field": f, "values": [sorted(map(str, s[f])) for s in sigs]}
                )
        doc_same += all_same
    return {
        "runs": len(run_dirs),
        "docs": len(docs),
        "doc_identical": doc_same,
        "field_pairs": field_total,
        "field_identical": field_same,
        "field_change_rate": 1 - field_same / field_total,
        "changed": changed,
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def result_row(variant: str, r: dict) -> dict:
    t = r["agg"]["total"]
    lo, hi = bootstrap_ci(r["scores"])
    scan = [s for s in r["scores"] if s.doc_id in r["scan_ids"]]
    text = [s for s in r["scores"] if s.doc_id not in r["scan_ids"]]
    return {
        "prompt": variant,
        "docs": len(r["scores"]),
        "failed_calls": r["failed_calls"],
        "tp": t.tp,
        "fp": t.fp,
        "fn": t.fn,
        "precision": round(t.precision, 4),
        "recall": round(t.recall, 4),
        "f1": round(t.f1, 4),
        "f1_ci95_low": round(lo, 4),
        "f1_ci95_high": round(hi, 4),
        "f1_text_docs": round(micro_f1(text), 4),
        "f1_scan_docs": round(micro_f1(scan), 4),
        "med_f1_lenient": round(r["agg"]["med_lenient"].f1, 4),
        "status_accuracy": round(r["agg"]["status_accuracy"], 4),
        "page_accuracy": round(r["agg"]["page_accuracy"], 4),
        "facts_extracted": r["n_facts"],
        "ungrounded_facts": r["ungrounded"],
        "hallucination_rate": round(r["hallucination_rate"], 4),
        "wrong_page_citations": r["wrong_page_citations"],
        "trap_errors": r["traps"],
        "duplicate_errors": r["duplicates"],
        "cost_usd_per_doc": round(r["cost_per_doc"], 6),
        "latency_s_per_doc": round(r["latency_per_doc"], 2),
        "input_tokens_per_doc": round(r["tokens_in_per_doc"]),
        "output_tokens_per_doc": round(r["tokens_out_per_doc"]),
    }
