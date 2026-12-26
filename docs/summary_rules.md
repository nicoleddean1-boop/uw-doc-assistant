# Summary and risk rules (phase 5)

`uv run uw-doc summarize` writes `data/summaries/<doc>.json` (five bullets, flags, citation check)
plus `reports/phase5_flags.csv` and `reports/phase5_summary_checks.csv`.

## Two layers, kept apart on purpose
| | Risk flags (`rules.py`) | Summary (`summary.py`) |
|---|---|---|
| Made by | plain Python rules, **no LLM** | LLM (`gpt-4.1-mini`, temperature 0) |
| Input | the extracted facts | the redacted document text only |
| Output | flags with severity and cited pages | five bullets, each with `source_pages` |
| Why | transparent, testable, auditable thresholds | readable overview for the underwriter |

The LLM reports facts; it never makes a risk decision. The rules turn facts into flags, and the
underwriter decides.

## Rules (illustrative thresholds, not a real underwriting manual)
| Rule | Fires when | Severity |
|---|---|---|
| `BMI_OVER_35` | BMI > 35 | high |
| `UNCONTROLLED_BP` | systolic ≥ 140 or diastolic ≥ 90 | high |
| `SMOKER_WITH_HYPERTENSION` | current smoker and current hypertension | high |
| `DIABETES_WITH_OBESITY` | current type 2 diabetes and BMI ≥ 30 | medium |
| `MISSING_KEY_DATA` | BMI, BP or smoking status not in the document | info |

Condition names are matched through `normalize.py` (e.g. `HTN`, `high blood pressure` →
`hypertension`); the evaluation in phase 6 uses the same table.

## Results (15 documents)
- **Flags from the LLM's facts vs flags from the true labels: 18 of 18 match, 0 extra, 0 missed**
  (10 uncontrolled BP, 4 BMI > 35, 3 missing data, 1 diabetes with obesity). Extraction errors
  in phase 4 (an OCR dose, an old dose, a missed past pneumonia) did not touch any rule input.
- `SMOKER_WITH_HYPERTENSION` never fired: no synthetic applicant is both a current smoker and
  hypertensive. It is covered by unit tests only; a larger synthetic set should include it.
- **Summaries, three prompt versions.** Testing the live app showed two habits the first checks
  missed: the summary said a blood pressure was taken "after rest" when the report never says so,
  and claimed "no conflicting readings" when there were some. Two automatic checks were added
  (plus an "advice" check after v2), and the prompt was revised twice:

| Summary prompt | "after rest" not in report | false "no conflicts" | advice ("verify…") | invented number | date's page not cited | LLM judge: supported / partly / unsupported |
|---|---|---|---|---|---|---|
| v1 (original) | 9 | 3 | – | 0 | 0 | 70 / 5 / 0 |
| v2 (no added details; list conflicts) | 0 | 0 | 2 | 1 ("above 150/85") | 3 bullets | 72 / 2 / 1 |
| v3 (facts only, cite all pages) | 0 | 0 | 0 | 0 | 4 bullets | 72 / 3 / 0 |
| **v4 (final: no lab judgements + automatic citation completion)** | **0** | **0** | **0** | **0** | **0** (3 pages added automatically) | **74 / 1 / 0** |

  All versions: 15/15 with exactly five bullets, no invalid page numbers. v3 still called one set
  of labs "within or near range" (HbA1c 7.6% vs < 5.7%), so v4 forbids judging lab values, and a
  plain lookup now adds the page of any number or date in a bullet that appears verbatim on exactly
  one uncited page (`summary.complete_citations`, logged as `citations_added`). v4: 341 numbers
  checked, 0 unsupported, 0 lab judgements. The judge's single v4 flag is a judge error on hand
  check (`docs/judge_spotcheck.md`). Earlier versions are kept in `data/summaries_v1/`, `_v2/`
  and `_v3/`; each prompt change was driven by a failure found in testing, and each is measured.
- Cost about $0.012 per 15 summaries (≈ $0.0008 each), 2.6-3.3 s each.

## What the citation check does not do
It checks pages, numbers and four known over-claims ("after rest", "no conflicts", advice, lab
judgements), not meaning in general. A bullet could cite the right page and still
misstate a fact in words (for example, call a planned dose the current one). Phase 6 adds an
LLM-as-judge for faithfulness, spot-checked by hand.
