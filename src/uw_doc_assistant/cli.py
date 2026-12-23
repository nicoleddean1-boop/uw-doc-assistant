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


if __name__ == "__main__":
    app()
