"""Run phase 5 over all documents: risk flags (rules) and five-bullet summaries (LLM).

Flags are computed twice: from the LLM extraction and from the ground-truth labels. Comparing the
two shows how extraction errors flow through to underwriting decisions.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from uw_doc_assistant.extract.llm import StructuredLLM
from uw_doc_assistant.extract.run import load_redacted
from uw_doc_assistant.labels import DocLabel
from uw_doc_assistant.rules import evaluate_rules, flags_as_dicts
from uw_doc_assistant.summary import check_citations, summarize


def label_facts(labels_dir: Path, doc_id: str) -> dict:
    lab = DocLabel(**json.loads((labels_dir / f"{doc_id}.json").read_text()))
    return lab.facts.model_dump(mode="json")


def run_phase5(cfg: dict, root: Path, prompt_dir: str = "zero_shot_r0") -> dict:
    p = cfg["paths"]
    ext_dir = root / p["extractions_dir"] / prompt_dir
    out_dir = root / p["summaries_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    llm = StructuredLLM(cfg, cache_dir=root / p["cache_dir"])
    flag_rows, check_rows = [], []
    for f in sorted(ext_dir.glob("doc_*.json")):
        doc_id = f.stem
        extraction = json.loads(f.read_text())["extraction"]
        pred = {x.rule_id for x in evaluate_rules(extraction)} if extraction else set()
        true = {x.rule_id for x in evaluate_rules(label_facts(root / p["labels_dir"], doc_id))}
        for rule in sorted(pred | true):
            flag_rows.append(
                {"doc_id": doc_id, "rule_id": rule, "predicted": rule in pred, "true": rule in true}
            )
        doc = load_redacted(root / p["redacted_dir"], doc_id)
        summary, log = summarize(llm, doc)
        checks = check_citations(summary, doc) if summary else {"error": log["error"]}
        flags = flags_as_dicts(evaluate_rules(extraction)) if extraction else []
        (out_dir / f"{doc_id}.json").write_text(
            json.dumps(
                {"summary": summary, "flags": flags, "citation_check": checks, "meta": log},
                indent=2,
            )
            + "\n"
        )
        check_rows.append(
            {
                **log,
                **{k: v for k, v in checks.items() if k != "problems"},
                "problems": " || ".join(checks.get("problems", [])),
            }
        )
    reports = root / p["reports_dir"]
    for name, rows in [("phase5_flags.csv", flag_rows), ("phase5_summary_checks.csv", check_rows)]:
        with open(reports / name, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    tp = sum(r["predicted"] and r["true"] for r in flag_rows)
    fp = sum(r["predicted"] and not r["true"] for r in flag_rows)
    fn = sum(r["true"] and not r["predicted"] for r in flag_rows)
    return {
        "flags": {"true_flags": tp + fn, "tp": tp, "fp": fp, "fn": fn},
        "flags_by_rule": {
            r: sum(x["true"] for x in flag_rows if x["rule_id"] == r)
            for r in sorted({x["rule_id"] for x in flag_rows})
        },
        "summaries": {
            "docs": len(check_rows),
            "five_bullets": sum(bool(r.get("bullets_ok")) for r in check_rows),
            "invalid_citations": sum(r.get("invalid_or_missing_citations", 0) for r in check_rows),
            "numbers_checked": sum(r.get("numbers_checked", 0) for r in check_rows),
            "numbers_unsupported": sum(r.get("numbers_unsupported", 0) for r in check_rows),
            "rest_claims_unsupported": sum(r.get("rest_claims_unsupported", 0) for r in check_rows),
            "no_conflict_claims_wrong": sum(
                r.get("no_conflict_claims_wrong", 0) for r in check_rows
            ),
            "advice_bullets": sum(r.get("advice_bullets", 0) for r in check_rows),
            "lab_judgements": sum(r.get("lab_judgements", 0) for r in check_rows),
            "citations_added": sum(r.get("citations_added", 0) or 0 for r in check_rows),
            "cost_usd": round(sum(r["cost_usd"] for r in check_rows), 4),
            "mean_latency_s": round(sum(r["latency_s"] for r in check_rows) / len(check_rows), 2),
        },
        "fp_fn": [r for r in flag_rows if r["predicted"] != r["true"]],
    }
