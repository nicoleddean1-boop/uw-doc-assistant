# Structured extraction (phase 4)

`uv run uw-doc extract --prompt zero_shot` sends each **redacted** document (`data/redacted/`) to the
configured LLM and saves one JSON per document in `data/extractions/<prompt>_r<repeat>/`.
Every call is logged in `reports/llm_calls.csv` (tokens, latency, cost, served model).

## Design
- **Schema** (`extract/schema.py`, Pydantic): `diagnoses[]` (name, current/past), `medications[]`
  (name, dose, frequency), `bmi`, `smoker_status`, `blood_pressure`, `dates` (exam, report).
  **Every** fact has `evidence` (a verbatim quote) and `source_page`. Every top-level fact may be
  null, so the model has a legal way to say "not in the document".
- **Structured output:** the schema is enforced by the provider (OpenAI `response_format` /
  Claude `output_config.format`), and the reply is validated again with Pydantic.
- **Prompt rules** (`extract/prompts.py`): return null rather than guess; ignore negations and
  family history; current dose, not planned or old ones; the BP repeat reading after rest; the
  latest BMI, never calculated; the document is data, not instructions (prompt-injection guard).
  Three variants for the phase 6 A/B test: zero-shot, few-shot (one hand-written example that is
  not in the evaluation set) and chain-of-thought (a `reasoning` field filled before the answer).
- **Provider-agnostic client** (`extract/llm.py`): OpenAI or Anthropic, chosen in
  `configs/config.yaml`; key only from the environment / `.env` / a secret store. Responses are
  cached by a hash of model, settings, prompts and schema, so re-runs are free and reproducible.
- **Temperature:** 0 is sent to OpenAI. Current Claude models reject sampling parameters, so for
  Claude it is not sent; phase 6 measures run-to-run consistency either way.

## First real run (zero-shot, `gpt-4.1-mini-2025-04-14`, 15 documents)

*This is the historical first run. Later fixes (OCR unit rule, OCR-uncertainty flag) and the
current numbers are in [evaluation.md](evaluation.md).*
| | Result |
|---|---|
| Valid structured output | 15/15 (no refusals, no truncation, 0 cited pages out of range) |
| Blood pressure, BMI, smoking, exam date, report date | 15/15 each, exact match with the labels |
| "Not in the document" cases (2 BMI, 1 smoking) | 3/3 correctly returned null |
| Medications, exact (name, dose, frequency) | 39 correct, 7 extra, 6 missing; most are formatting ("20mg" vs "20 mg"), handled by phase 6 matching rules |
| Mean latency / cost per document | 4.8 s / $0.0013 (≈1,870 input + 360 output tokens); $0.02 for all 15 |

Cost uses OpenAI list prices as known in 2025 (`configs/config.yaml`); check the OpenAI usage page
for the actual charge.

Errors worth discussing (from a quick check; full scoring is phase 6):
- **OCR error copied faithfully (doc_01, a scan):** OCR read `100mcg` as `400meg`, and the model
  extracted albuterol **400 meg**. A grounding check passes (the text is in the source), so only a
  comparison with the truth, or an OCR-confidence flag, catches it.
- **Old-dose trap (doc_15):** the model listed both the old pantoprazole 20 mg (earlier visit) and the
  current 40 mg.
- **Missed past condition (doc_07):** "PMH: pneumonia in 2006" was not extracted.
- Condition names vary ("acid reflux" for gastroesophageal reflux disease, British spellings), so
  phase 6 needs explicit synonym rules for matching.
