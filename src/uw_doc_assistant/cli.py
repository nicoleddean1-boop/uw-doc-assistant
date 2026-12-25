"""Command-line entry point. Commands are filled in phase by phase."""

import typer

from uw_doc_assistant.config import load_config

app = typer.Typer(help="uw-doc-assistant: synthetic underwriting document pipeline.")


@app.callback()
def main() -> None:
    """uw-doc-assistant commands."""


@app.command()
def info() -> None:
    """Show the loaded config."""
    cfg = load_config()
    typer.echo(f"seed={cfg['seed']} provider={cfg['llm']['provider']} model={cfg['llm']['model']}")


@app.command()
def generate() -> None:
    """Generate the synthetic PDFs (data/raw) and ground-truth labels (data/labels)."""
    from uw_doc_assistant.synth.generate import generate as gen

    labels = gen()
    n_scan = sum(lab.is_scan for lab in labels)
    typer.echo(f"Generated {len(labels)} documents ({n_scan} scans); all labels verified.")


@app.command()
def spotcheck(doc_ids: list[str] | None = None) -> None:
    """Write docs/pdf/phase1_spotcheck.pdf and copy the sample PDFs to docs/samples/."""
    import shutil

    from uw_doc_assistant.config import ROOT
    from uw_doc_assistant.synth.spotcheck import make_spotcheck

    ids = doc_ids or ["doc_03", "doc_04", "doc_09"]
    (ROOT / "docs" / "samples").mkdir(parents=True, exist_ok=True)
    for d in ids:
        shutil.copy(ROOT / "data" / "raw" / f"{d}.pdf", ROOT / "docs" / "samples" / f"{d}.pdf")
    make_spotcheck(ids, ROOT / "data" / "labels", ROOT / "docs" / "pdf" / "phase1_spotcheck.pdf")
    typer.echo(f"Spot-check written for {', '.join(ids)}")


@app.command()
def ingest() -> None:
    """Read every PDF into per-page text (OCR for scans) and measure OCR quality."""
    import json

    from uw_doc_assistant.config import ROOT
    from uw_doc_assistant.ocr_quality import run_ocr_study

    typer.echo(json.dumps(run_ocr_study(load_config(), ROOT), indent=2))


@app.command()
def redact() -> None:
    """Redact PII from every ingested document (data/redacted) and measure leaks and losses."""
    import json

    from uw_doc_assistant.config import ROOT
    from uw_doc_assistant.ingest import load_document
    from uw_doc_assistant.redact import redact_document
    from uw_doc_assistant.redaction_eval import evaluate_redaction

    cfg = load_config()
    p = cfg["paths"]
    processed, out = ROOT / p["processed_dir"], ROOT / p["redacted_dir"]
    out.mkdir(parents=True, exist_ok=True)
    pairs = []
    for f in sorted(processed.glob("doc_*.json")):
        doc = load_document(processed, f.stem)
        red = redact_document(doc, cfg["redaction"]["score_threshold"])
        (out / f.name).write_text(red.model_dump_json(indent=2) + "\n", encoding="utf-8")
        pairs.append((doc, red))
    reports = ROOT / p["reports_dir"]
    summary = evaluate_redaction(pairs, ROOT / p["labels_dir"], reports / "redaction.csv")
    (reports / "redaction_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    from uw_doc_assistant.redaction_eval import holdout_check

    r = cfg["redaction"]
    hold = holdout_check(cfg, seed=r["holdout_seed"], n_scans=r.get("holdout_scans", 0))
    (reports / "redaction_holdout_summary.json").write_text(json.dumps(hold, indent=2) + "\n")
    for name, s in [("main corpus (15 docs)", summary), ("held-out (30 new docs)", hold)]:
        typer.echo(f"== {name}")
        typer.echo(json.dumps({k: v for k, v in s.items() if k not in ("examples", "by_field")}))
        for k, v in s["examples"].items():
            typer.echo(f"  {k} ({len(v)}): {v[:15]}")


@app.command()
def extract(prompt: str = "zero_shot", docs: str = "", repeat: int = 0) -> None:
    """Extract structured facts from redacted docs with the configured LLM (costs money)."""
    from uw_doc_assistant.config import ROOT
    from uw_doc_assistant.extract.run import run_extraction

    ids = [d.strip() for d in docs.split(",") if d.strip()] or None
    logs = run_extraction(load_config(), ROOT, prompt, ids, repeat)
    cost = sum(x["cost_usd"] for x in logs if not x["cached"])
    for x in logs:
        typer.echo(
            f"{x['doc_id']} {x['stop_reason']} err={x['error']} in={x['input_tokens']} "
            f"out={x['output_tokens']} {x['latency_s']}s ${x['cost_usd']} "
            f"cached={x['cached']} served={x['model_served']}"
        )
    typer.echo(f"New spend this run: ${cost:.4f}")


@app.command()
def summarize() -> None:
    """Risk flags (rules, no LLM) and five-bullet cited summaries (LLM) for every document."""
    import json

    from uw_doc_assistant.config import ROOT
    from uw_doc_assistant.phase5 import run_phase5

    typer.echo(json.dumps(run_phase5(load_config(), ROOT), indent=2))


@app.command()
def evaluate(run_missing: bool = False, judge: bool = False) -> None:
    """Score saved LLM outputs: A/B table, significance, consistency, judge, figures.

    --run-missing makes the LLM calls that are missing (costs money); --judge adds the
    LLM-as-judge pass on the summaries.
    """
    import json

    from uw_doc_assistant.config import ROOT
    from uw_doc_assistant.evaluation.pipeline import run_evaluation

    out = run_evaluation(load_config(), ROOT, run_missing=run_missing, judge=judge)
    typer.echo(json.dumps({k: v for k, v in out.items() if k != "consistency_changes"}, indent=2))
    for ch in out.get("consistency_changes") or []:
        typer.echo(f"changed: {ch}")


@app.command()
def run(pdf: str = "", prompt: str = "", no_summary: bool = False) -> None:
    """Full pipeline on one PDF (prints JSON), or on the whole corpus if no PDF is given.

    One PDF: ingest/OCR -> redact -> extract -> rules -> summary (calls the LLM).
    Corpus: ingest, redact, extract with the configured prompt, summarize.
    """
    import json
    from pathlib import Path

    from uw_doc_assistant.config import ROOT

    cfg = load_config()
    if pdf:
        from uw_doc_assistant.pipeline import process_pdf

        out = process_pdf(Path(pdf), cfg, prompt or None, with_summary=not no_summary)
        typer.echo(json.dumps(out, indent=2))
        return
    from uw_doc_assistant.extract.run import run_extraction
    from uw_doc_assistant.phase5 import run_phase5

    ingest()
    redact()
    variant = prompt or cfg["llm"]["prompt"]
    run_extraction(cfg, ROOT, variant)
    typer.echo(json.dumps(run_phase5(cfg, ROOT, f"{variant}_r0")["summaries"], indent=2))


if __name__ == "__main__":
    app()
