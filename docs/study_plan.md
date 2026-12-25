# Study plan: Project B (uw-doc-assistant) for the SCOR interview

Seven sessions of about 45 minutes. Each has one thing to **read**, one thing to **do by hand**,
and **questions to answer out loud** (from [project_qa.md](project_qa.md)). The hand checks also
make your answer to Q18 true.

| # | Topic | Read | Do by hand | Practise |
|---|---|---|---|---|
| 1 | The story | `README.md`, `walkthrough.md` | Read the walkthrough aloud twice with a timer (aim: 3 min) | Q1, Q2 |
| 2 | Data and traps | `docs/data_rules.md`, `docs/pdf/phase1_spotcheck.pdf` | Open `docs/samples/doc_04.pdf` and find every value in the spot-check table, and each trap | Q2, Q13 |
| 3 | OCR | `docs/ocr.md` | In `reports/ocr_quality.csv`, find the worst page; open doc_01 page 3 and see `100mcg` | Q3 |
| 4 | Redaction and GDPR | `docs/redaction.md` | Read the "kept vs removed" table; decide if you'd keep anything else; know Art. 5(1)(c), 9, 25, 28, 35 | Q4, Q14 |
| 5 | Extraction design | `docs/extraction.md`, `src/uw_doc_assistant/extract/prompts.py` | Read the 10 prompt rules; open `data/extractions/chain_of_thought_r0/doc_15.json` | Q5, Q6, Q7 |
| 6 | Evaluation (most important) | `docs/evaluation.md` | Recompute F1 from TP 169, FP 2, FN 2; fill the Nicole column in `docs/judge_spotcheck.md` | Q8, Q9, Q10, Q12 |
| 7 | Production and regulation | `SYSTEM_CARD.md`, `docs/deploy.md` | Deploy the app on Streamlit Cloud; click through doc_04 in the Demo tab | Q11, Q15, Q16, Q17, Q18 |

## Concepts to be able to explain in one sentence
- **CER/WER:** edit distance between OCR text and the true text, divided by its length.
- **Otsu thresholding:** picks the grey level that best separates ink from paper.
- **Pseudonymised vs anonymous:** redacted data can still be re-linked by the insurer, so GDPR
  still applies.
- **Structured output:** the provider forces the reply to match a JSON schema.
- **Micro-averaged F1:** pool all TP/FP/FN over documents, then compute F1 once.
- **Paired bootstrap:** resample the same documents for both prompts to get a confidence interval
  for the difference.
- **Grounding check:** the quote must be in the source and contain the value; catches invented
  facts, not true-looking wrong ones.
- **LLM-as-judge biases:** self-preference, leniency, verbosity, position; needs a human check.
- **EU AI Act high-risk (Annex III):** life and health insurance risk assessment and pricing.
  Duties: risk management, data governance, documentation, logging, human oversight, accuracy,
  monitoring.

## Numbers to know by heart
- 15 synthetic reports, 46 pages, 4 scans, 171 true facts.
- OCR on scans: CER 26.9% → 1.7%; facts findable 69% → 98.6%.
- Redaction on unseen docs (8 of 30 scanned): 99.5% of identifiers removed, 100% of clinical
  text kept; the live test found an OCR address leak, now fixed.
- Best prompt (chain-of-thought): F1 0.988; zero-shot 0.983; few-shot 0.971.
- Difference vs zero-shot: +0.006, CI includes 0 → not meaningful.
- Hallucination rate 0%; consistency 14/15 reports identical over 3 runs.
- Flags 18/18. Summaries: over-claims 12 bullets (v1) → 0 (v3); judge 72/75 supported, but 2 of
  its 3 flags were wrong.
- Cost ≈ $0.0017 per report (+ $0.0008 summary); whole project about $0.35.

## The day before
Re-read the system card's failure-modes table and this page's numbers, then do the walkthrough
once more, standing up.
