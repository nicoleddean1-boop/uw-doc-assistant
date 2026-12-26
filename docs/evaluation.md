# Evaluation harness (phase 6)

`uv run uw-doc evaluate` scores the saved LLM outputs and writes `reports/results.csv`,
`field_metrics.csv`, `errors.csv`, `ab_significance.csv`, `consistency.json`, `judge.csv`,
`eval_summary.json` and `reports/figures/*.png`. `--run-missing` makes any missing LLM calls,
and `--judge` adds the LLM-as-judge pass. Everything is reproducible from the saved outputs
in `data/extractions/` (seed 42 for the bootstrap).

Data: 15 synthetic documents (4 scanned), 171 true facts. Model: `gpt-4.1-mini-2025-04-14`,
temperature 0, all inputs redacted. **All data is synthetic.**

## Matching rules (how precision and recall are defined)
- **Diagnoses:** match on the canonical name (`HTN` = `hypertension`, British spellings, lay
  terms; table in `normalize.py`), one-to-one. Current/past status is scored separately.
- **Medications (strict):** drug name AND dose AND frequency must all match after normalising
  spacing and OCR marks (`20mg` = `20 mg`, `~400mcg` = `400 mcg`). A wrong number from OCR
  (`400mcg` for `100mcg`) counts as wrong. A lenient name-only score is also reported.
- **Single values:** BMI within 0.05; both BP numbers exact; smoking status exact; dates exact.
- **Counting:** correct = TP. A wrong value = FP **and** FN. A value where the truth is null = FP;
  a null where the truth has a value = FN. Duplicates are FPs.
- **Micro-averaged** over all facts; 95% intervals by bootstrap over documents (10,000 resamples).

## Grounding check (hallucination rate)
A fact is **grounded** if its evidence quote appears word for word in the redacted text sent to
the model **and** the value can be read from that quote (BP numbers, BMI, drug name and dose, the
diagnosis or a synonym, the date in any common format). Otherwise it counts as a hallucination.
**Hallucination rate = ungrounded facts / facts extracted.** Citations are also checked: is the
quote on the page the model cited?

What it cannot catch: a value that really is in the text but is the wrong answer: an OCR error,
an old dose, a pre-rest reading. Those are found by comparison with the truth, and are sorted into
*trap* (matches a labelled distractor), *duplicate*, or *wrong value*.

## Prompt A/B test (15 documents each)
Current results, after the OCR fixes described below:

| Prompt | Precision | Recall | **F1** [95% CI] | Halluc. rate | Traps | Dupl. | F1 text / scans | Cost / doc | Latency / doc |
|---|---|---|---|---|---|---|---|---|---|
| zero-shot | 0.988 | 0.988 | **0.988** [0.975, 1.000] | 0.0% (0/171) | 1 | 0 | 0.992 / 0.981 | $0.00133 | 4.7 s |
| few-shot | 0.966 | 0.994 | **0.980** [0.957, 1.000] | 0.6% (1/176) | 0 | 5 | 0.996 / 0.944 | $0.00188 | 6.5 s |
| chain-of-thought | 0.994 | 0.994 | **0.994** [0.982, 1.000] | 0.0% (0/171) | 0 | 0 | 1.000 / 0.981 | $0.00175 | 6.8 s |

![F1 by prompt](../reports/figures/f1_by_prompt.png)
![Errors by prompt](../reports/figures/errors_by_prompt.png)

**Is the difference meaningful?** Paired bootstrap over documents (`ab_significance.csv`):
- chain-of-thought vs zero-shot: +0.006 F1, 95% CI [0.000, 0.015], P(no gain) = 0.12, which is
  **not convincing**. It amounts to one fewer error (the old-dose trap) out of 171 facts.
- chain-of-thought vs few-shot: +0.014 F1, 95% CI [0.000, 0.037], P(no gain) = 0.11, also **not
  convincing**. Few-shot's extra errors are 5 duplicates (it listed a condition from both visits
  of the progress notes) and one reworded quote.
- With 15 documents and ~170 facts, one error moves F1 by ~0.006; differences this small need a
  larger, representative test set before they decide anything. Chain-of-thought costs ~30%
  more and takes ~45% longer than zero-shot for that small gain.

**The one remaining chain-of-thought error** is on the scanned doc_01: OCR read `100mcg` as
`400mcg` and the model copied it. It is not hidden: Tesseract gave that word a confidence of 23
out of 100, so the fact is now flagged "OCR uncertain: check the page image" (see below). The
text-PDF F1 is 1.000.

### OCR fixes made after the first evaluation (before → after)
| | First run (`reports/results_before_ocr_fix.csv`) | Now |
|---|---|---|
| doc_01 OCR text | `Albuterol … 400meg`, `Fluticasone 110 meg` | `400mcg` (number still wrong, flagged), `110 mcg` (fixed) |
| chain-of-thought F1 | 0.988 (2 errors) | **0.994 (1 error, flagged)** |
| zero-shot / few-shot F1 | 0.983 / 0.971 | 0.988 / 0.980 |
| Scanned-page facts findable after OCR | 98.6% | 100% |

- **Unit rule:** OCR often reads "mcg" as "meg"; after a number "meg" can only mean micrograms, so
  it is corrected (`ingest.fix_ocr_units`).
- **OCR-uncertainty flag:** words Tesseract scores below 60 are kept per page (only those that
  survive redaction, so no names), and any fact whose quote contains such a word with a digit is
  flagged. On the chain-of-thought run it flags 2 facts: the wrong albuterol dose (caught: 1 of 1
  errors) and one correct dose read with low confidence.
- **Tried and rejected:** rendering scans at 400 dpi read doc_01 correctly, but made OCR worse on
  the other scans (character errors 1.7% → 5.3%, facts found 98.6% → 94.4%) and gave no gain on 8
  unseen scans, so it was not adopted. Fixing one document by tuning would have been overfitting.
- The original outputs are kept in `data/extractions_before_ocr_fix/`.

## Consistency (chain-of-thought, 3 runs, temperature 0)
- **14 of 15 documents identical** across all 3 runs; **1 of 105** document-field pairs changed
  (doc_07 diagnoses: run 2 listed atrial fibrillation twice, run 3 missed a past pneumonia).
- F1 per run: 0.994, 0.991, 0.991. **Temperature 0 does not make the output deterministic**
  (usually attributed to server-side batching and floating-point effects); it reduces variation
  but does not remove it.

## Per field (chain-of-thought)
![F1 per field](../reports/figures/f1_by_field.png)

All fields are 1.000 except medications (0.978: the one OCR dose). Status (current/past)
accuracy 100%; all quotes are on the page cited. Page agreement with the label is 95.9%: in the
two-visit notes the model sometimes cites the earlier visit's mention of a condition, which is a
valid quote but not the page the label chose.

## LLM-as-judge for summary faithfulness (optional)
`gpt-4.1` judged the 75 bullets of the **current (v4) summaries**: 74 supported, 1 partially
supported, 0 unsupported ($0.06 per run). Hand check: the one flag is a judge error (doc_15 lists
both drugs as current, as the summary says), and 5 random "supported" bullets were all correct
(`docs/judge_spotcheck.md`).

On the **original (v1) summaries** the judge said 70/75 supported, and its 5 flags were 1 right,
1 borderline, 3 wrong. Worse, a simple rule-based check added after testing the live app found
**12 problem bullets** in v1 (9 that said "after rest" when the report never does, 3 that claimed
"no conflicting readings" when there were some), and the judge had flagged only one of them.
These findings led to three prompt revisions (details in `docs/summary_rules.md`).

Biases to keep in mind: self-preference (mitigated by a different, larger judge, but the same
vendor), leniency, verbosity and position bias, and no ground truth of its own. Use it to triage,
pair it with targeted rule-based checks for known failure modes, and spot-check it by hand.

## Spend
Phase 6: A/B runs $0.054, consistency runs $0.052, first judge run $0.062 (about $0.17). The
whole project, including the OCR and summary revisions and three more judge runs, used **about
$0.44** in 207 logged calls; the live tests on Streamlit Cloud cost a few cents more on the same
key.

## Limits
Synthetic documents written from the same vocabulary the normaliser knows, so name matching is
easier than on real reports; 15 documents give wide intervals; one model only; a strict
verbatim-quote rule (a correct value with a reworded quote counts as ungrounded).
