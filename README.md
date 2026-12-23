# uw-doc-assistant

Turns synthetic medical reports into structured underwriting facts and a short summary with page
citations, then measures how well it works: field-level F1, hallucination rate, prompt A/B tests
and consistency across runs.

A small, honest version of the document assistants used in life and health underwriting.
**All data is synthetic. No real patient data is used.**

## Data
15 synthetic medical reports (2–4 pages, four formats, 4 of them scanned images) with ground-truth
labels in `data/labels/`. Generate with `uv run uw-doc generate`. Labelling rules:
[docs/data_rules.md](docs/data_rules.md). Sample documents: `docs/samples/`.

Status: in progress.
