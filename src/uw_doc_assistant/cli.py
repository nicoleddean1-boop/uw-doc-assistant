"""Command-line entry point. Commands are filled in phase by phase."""

import typer

app = typer.Typer(help="uw-doc-assistant: synthetic underwriting document pipeline.")


@app.callback()
def main() -> None:
    """uw-doc-assistant commands."""


@app.command()
def info() -> None:
    """Show the loaded config."""
    from uw_doc_assistant.config import load_config

    cfg = load_config()
    typer.echo(f"seed={cfg['seed']} provider={cfg['llm']['provider']} model={cfg['llm']['model']}")


if __name__ == "__main__":
    app()
