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
- **Summaries:** 15/15 have exactly five bullets; 0 invalid page citations; 266 numbers checked
  against their cited pages, 1 flagged. That one is a false alarm of the checker ("4 May 2025" in
  the summary vs "04 May 2025" on the page), so no unsupported number was found.
- Cost $0.011 for all 15 summaries, 3.3 s each.

## What the citation check does not do
It checks pages and numbers, not meaning. A bullet could cite the right page and still
misstate a fact in words (for example, call a planned dose the current one). Phase 6 adds an
LLM-as-judge for faithfulness, spot-checked by hand.
