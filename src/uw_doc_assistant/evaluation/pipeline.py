"""`uw-doc evaluate`: A/B table, significance, consistency, optional judge, figures.

Writes: reports/results.csv, reports/field_metrics.csv, reports/errors.csv,
reports/ab_significance.csv, reports/consistency.json, reports/judge.csv (optional),
reports/eval_summary.json and reports/figures/*.png.
"""

from __future__ import annotations

import json
from pathlib import Path

from uw_doc_assistant.evaluation import figures
from uw_doc_assistant.evaluation.run import (
    consistency,
    evaluate_run,
    micro_f1,
    paired_bootstrap,
    result_row,
    write_csv,
)
from uw_doc_assistant.extract.prompts import VARIANTS


def run_evaluation(cfg: dict, root: Path, run_missing: bool = False, judge: bool = False) -> dict:
    p = cfg["paths"]
    ext = root / p["extractions_dir"]
    labels, redacted = root / p["labels_dir"], root / p["redacted_dir"]
    reports = root / p["reports_dir"]
    figs = root / p["figures_dir"]
    figs.mkdir(parents=True, exist_ok=True)

    variants = [v for v in VARIANTS if (ext / f"{v}_r0").exists()]
    if run_missing:
        from uw_doc_assistant.extract.run import run_extraction

        for v in VARIANTS:
            if v not in variants:
                run_extraction(cfg, root, v)
        variants = list(VARIANTS)

    results = {v: evaluate_run(ext / f"{v}_r0", labels, redacted) for v in variants}
    rows = [result_row(v, results[v]) for v in variants]
    write_csv(reports / "results.csv", rows)

    field_rows = []
    for v in variants:
        for f, c in results[v]["agg"]["per_field"].items():
            field_rows.append(
                {
                    "prompt": v,
                    "field": f,
                    "tp": c.tp,
                    "fp": c.fp,
                    "fn": c.fn,
                    "precision": round(c.precision, 4),
                    "recall": round(c.recall, 4),
                    "f1": round(c.f1, 4),
                }
            )
    write_csv(reports / "field_metrics.csv", field_rows)

    err_rows = []
    for v in variants:
        r = results[v]
        err_rows += [{"prompt": v, "type": "false_positive", **x} for x in r["fp_rows"]]
        for s in r["scores"]:
            err_rows += [
                {
                    "prompt": v,
                    "type": "false_negative",
                    "doc_id": s.doc_id,
                    "field": x["field"],
                    "category": "missed",
                    "evidence": x.get("evidence"),
                    "source_page": x.get("source_page"),
                    "scan": s.doc_id in r["scan_ids"],
                }
                for x in s.false_negatives
            ]
    if err_rows:
        write_csv(reports / "errors.csv", err_rows)

    # best prompt: highest F1, then lowest hallucination rate, then lowest cost
    best = sorted(rows, key=lambda r: (-r["f1"], r["hallucination_rate"], r["cost_usd_per_doc"]))[
        0
    ]["prompt"]
    sig_rows = []
    for v in variants:
        if v != best:
            d = paired_bootstrap(results[best]["scores"], results[v]["scores"])
            sig_rows.append({"best": best, "other": v, **{k: round(x, 4) for k, x in d.items()}})
    if sig_rows:
        write_csv(reports / "ab_significance.csv", sig_rows)

    # consistency: best prompt, 3 runs
    n_runs = cfg["eval"]["consistency_runs"]
    run_dirs = [ext / f"{best}_r{i}" for i in range(n_runs)]
    if run_missing:
        from uw_doc_assistant.extract.run import run_extraction

        for i, d in enumerate(run_dirs):
            if not d.exists():
                run_extraction(cfg, root, best, repeat=i)
    cons = None
    if all(d.exists() for d in run_dirs):
        cons = consistency(run_dirs)
        cons["prompt"] = best
        cons["f1_per_run"] = [
            round(micro_f1(evaluate_run(d, labels, redacted)["scores"]), 4) for d in run_dirs
        ]
        (reports / "consistency.json").write_text(json.dumps(cons, indent=2) + "\n")

    judge_summary = None
    if judge:
        judge_summary = run_judge(cfg, root)

    # figures
    figures.f1_by_prompt(rows, figs / "f1_by_prompt.png")
    figures.f1_by_field(results[best]["agg"]["per_field"], best, figs / "f1_by_field.png")
    counts = {}
    for v in variants:
        r = results[v]
        cats = [x["category"] for x in r["fp_rows"]]
        c = {
            "trap or duplicate": sum(x.startswith("trap") or x == "duplicate" for x in cats),
            "wrong value (OCR, other)": sum(x == "grounded_but_wrong" for x in cats),
            "missed (FN)": r["agg"]["total"].fn,
        }
        counts[v] = c
    figures.errors_by_prompt(counts, figs / "errors_by_prompt.png")

    summary = {
        "best_prompt": best,
        "results": rows,
        "significance": sig_rows,
        "consistency": {k: v for k, v in (cons or {}).items() if k != "changed"},
        "judge": judge_summary,
    }
    (reports / "eval_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return {**summary, "consistency_changes": (cons or {}).get("changed")}


def run_judge(cfg: dict, root: Path) -> dict:
    from uw_doc_assistant.evaluation.judge import judge_summary
    from uw_doc_assistant.extract.run import load_redacted

    p = cfg["paths"]
    model = cfg["eval"]["judge_model"]
    rows = []
    cost = 0.0
    for f in sorted((root / p["summaries_dir"]).glob("doc_*.json")):
        s = json.loads(f.read_text())
        doc = load_redacted(root / p["redacted_dir"], f.stem)
        parsed, res = judge_summary(cfg, root / p["cache_dir"], doc, s["summary"], model)
        cost += res.cost_usd if not res.cached else 0.0
        for v in (parsed or {}).get("verdicts", []):
            b = s["summary"]["bullets"][v["bullet"] - 1] if 0 < v["bullet"] <= 5 else {}
            rows.append(
                {
                    "doc_id": f.stem,
                    "bullet": v["bullet"],
                    "verdict": v["verdict"],
                    "explanation": v["explanation"],
                    "bullet_text": b.get("text"),
                    "cited_pages": b.get("source_pages"),
                }
            )
    write_csv(root / p["reports_dir"] / "judge.csv", rows)
    counts = {
        k: sum(r["verdict"] == k for r in rows)
        for k in ("supported", "partially_supported", "unsupported")
    }
    return {"judge_model": model, "bullets": len(rows), **counts, "new_cost_usd": round(cost, 4)}
