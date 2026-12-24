# System card: uw-doc-assistant

**Status:** portfolio prototype on synthetic data. Not validated for, and must not be used on, real
applicants.

## What it does
Reads a medical report (text PDF or scan), removes personal identifiers, and uses an LLM to
extract underwriting facts: diagnoses (current/past), medications (dose, frequency), BMI,
blood pressure, smoking status, exam and report dates. Each fact carries a verbatim quote and a
page number. A separate rules layer (no LLM) raises risk flags, and the LLM writes a five-bullet
summary that cites pages.

## Intended use
- **Users:** life and health underwriters, as a reading aid that pre-fills facts and points to the
  evidence.
- **Decisions:** none. The system suggests facts and flags; **the underwriter decides** on
  acceptance, rating, exclusions and requests for more evidence.
- **Out of scope:** automated acceptance or decline, pricing, claims, any use without a person
  reviewing the output, any document type other than medical reports, and any real patient data
  in this prototype.

## Human in the loop
- Every fact shows its quote and page, so it can be checked in one step; the app highlights the
  quote in the page text and shows the original page image.
- Facts that fail the grounding check are marked "check"; missing key data (BMI, BP, smoking)
  becomes an explicit "request evidence" flag instead of a guess.
- Risk rules are transparent and versioned in code; flags cite the pages they rely on.
- Suggested operating practice: underwriters confirm or correct each fact; corrections are logged
  and sampled for quality review; low OCR-confidence pages (confidence and error rate correlate,
  r = −0.91) are routed for closer reading.

## Data protection
- **Data minimisation (GDPR Art. 5(1)(c)):** names, clinic names, addresses, phone numbers,
  record and policy numbers and date of birth are removed with Presidio **before** any LLM call.
  Clinical content and dates are kept because underwriting needs them.
- **Special-category data (Art. 9):** health data needs explicit consent or a legal condition;
  redacted text is still **pseudonymised** personal data, not anonymous.
- **Measured:** on 30 unseen synthetic documents, 98.8% of identifiers removed, 95.9% of removed
  spans were real identifiers, 100% of clinical text kept. Known misses: some doctors' names, one
  unusual address format.
- **Keys and logs:** API keys only in the environment, `.env` or a secret store; never in code,
  prompts, logs or git. Saved LLM outputs contain only redacted text.
- **Provider:** the LLM provider is a processor; production use needs a data-processing agreement,
  retention limits and a lawful basis for any transfer outside the EU, and a DPIA (Art. 35).

## Performance (synthetic, 15 reports; details in docs/evaluation.md)
| | Best prompt (chain-of-thought) |
|---|---|
| Field-level F1 | 0.988 (95% CI 0.964-1.000) |
| F1 on text PDFs / on scans | 1.000 / 0.962 |
| Hallucination rate (ungrounded facts) | 0.0% (0 of 171) |
| Run-to-run consistency | 14 of 15 reports identical over 3 runs |
| Risk flags vs truth | 18 of 18 |
| Cost / latency per report | ≈ $0.0017 / 6.9 s (+ summary ≈ $0.0007 / 3.3 s) |

## Known failure modes
| Failure | Example seen | Mitigation |
|---|---|---|
| OCR turns a number into another plausible number | `100mcg` → `400meg`, extracted as is | denoising; OCR confidence routing; human check of quotes |
| Superseded or planned value taken as current | old pantoprazole dose listed (zero-shot) | rules in prompt; trap tests; chain-of-thought prompt |
| Duplicates across visits | condition listed from both visits (few-shot) | duplicate detection in evaluation; prompt tuning |
| Missed past condition | "PMH: pneumonia in 2006" | recall tracked per field; underwriter reads full report |
| Run-to-run variation at temperature 0 | 1 of 15 reports changed | consistency monitoring; cache and log every output |
| Summary adds a detail | "after rest" added to a single reading | citation check (numbers); LLM judge + spot-check |
| Redaction misses a name | 2 doctors' names on unseen docs | name dictionary from the application form; review |
| Prompt injection in an uploaded document | (not observed; not red-teamed) | document wrapped as data; schema-constrained output; no tools |

## Regulation
Under the EU AI Act, AI used for risk assessment and pricing of natural persons in life and health
insurance is **high-risk** (Annex III). A production version would need a risk-management system,
data governance, technical documentation, logging, transparency to users, **human oversight**,
accuracy and robustness testing, a quality-management system, and post-market monitoring; the
insurer as deployer would also run a fundamental-rights impact assessment. This card, the
evaluation harness and the logs are small-scale versions of that documentation.

## Limits
Synthetic data only; 15 documents; one model; illustrative rule thresholds; the LLM judge is
itself unreliable without a human check.
