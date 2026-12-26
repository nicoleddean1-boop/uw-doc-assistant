# Interview questions and model answers

All numbers come from code that ran in this repository (synthetic data, 15 reports, 171 true facts,
`gpt-4.1-mini`, temperature 0). Say them in your own words; the bold line is the short version.

---

### 1. Walk me through the project in three minutes.
**See [walkthrough.md](walkthrough.md).** Short version: synthetic reports with planted traps →
OCR → Presidio redaction → schema-constrained extraction with quote and page per fact → rules for
flags, cited summary → evaluation. Best prompt F1 0.994, 0% hallucinated facts, 14/15 reports
stable over 3 runs, about $0.44 total spend; the one remaining error is an OCR misread on a scan,
and the system flags it for a human.

### 2. Why synthetic data, and what are its limits?
**Because real medical reports are special-category data I may not use, and because synthetic data
gives me exact labels.** I generated the truth first and wrote documents from it, so every fact has
a known value and page, with no labelling errors, and I could plant the cases that matter (two BP
readings, negations, planned doses). Limits: real reports are messier (handwriting, long
histories, unusual wording, abbreviations my vocabulary doesn't know); my name normaliser was built
from the same vocabulary, which flatters matching; 15 documents give wide intervals. So the scores
are an upper bound, not a production forecast. Next step: a de-identified, representative real
sample under proper governance.

### 3. How does OCR quality affect extraction, and how did you measure it?
**OCR sets the ceiling: what is garbled cannot be extracted correctly.** Each scan was made from a
clean PDF, so I measured character and word error rates against it, and, more usefully, how many
labelled facts were still findable on their page. Raw Tesseract: CER 26.9%, 69% of facts findable.
After a median filter and Otsu binarisation: CER 1.7%, 98.6% findable, mean confidence 60 → 90;
adding a rule that turns OCR's "meg" into "mcg" after a number brought that to 100%.
Page confidence correlated with error rate (r = −0.91), so it can route pages to humans. In
extraction, the best prompt's only error is on one scan: `100mcg` read as `400mcg`, copied by the
model. Tesseract scored that word 23/100, so the system flags the fact for a human (1 of 1 caught).
I also tried 400-dpi OCR: it fixed that page but made other scans worse, so I rejected it as
overfitting. F1 on text PDFs 1.000 vs 0.981 on scans. (Caveat: I chose the preprocessing on 3 of the
same 13 pages, so the OCR numbers are slightly optimistic.)

### 4. Why redact before the LLM call; what does GDPR say about health data?
**Data minimisation: the model needs the medical facts, not the identity.** Health data is a
special category (Art. 9): processing needs an exception such as explicit consent or a national
insurance condition. Art. 5(1)(c) requires minimisation, Art. 25 protection by design, and the
LLM provider is a processor (Art. 28) with transfer rules. Redacted text is still pseudonymised
personal data, because the insurer can re-link it, so redaction lowers risk but doesn't take the
data out of GDPR. I kept clinical dates because underwriting needs recency. Measured on 30
unseen documents including 8 scans: 99.5% of identifiers removed, 95.3% precision, 100% of
clinical spans kept. Earlier held-out sets showed over-redaction can hurt (a BP value and an exam
date were deleted before I fixed the rules), and a test of the live app showed OCR can hide an
address: `Address 010 <PERSON> Union Apt. 333` reached the model from a scan. I fixed it by removing
the whole labelled line, made the leak check stricter, and added scans to the held-out set.

### 5. Why a schema with evidence and page for every field?
**So an underwriter can verify any fact in one step, and so I can test grounding automatically.**
A schema makes the output machine-checkable (types, enums for status and frequency, nulls
allowed); the provider enforces it and Pydantic validates it again, so 15/15 outputs were valid.
The quote and page turn "trust me" into "look here", which is the human-in-the-loop design reinsurers
describes, and they let me compute a hallucination rate.

### 6. Why temperature 0, and is the output then deterministic?
**Temperature 0 makes the model pick the most likely token, which reduces variation, but it is
not deterministic.** I ran the best prompt three times: 14 of 15 reports were identical; one
changed (a duplicate in one run, a missed past condition in another); F1 0.994 / 0.991 / 0.991.
Such variation is usually attributed to server-side batching and floating-point effects. Note also that current Claude
models reject the temperature parameter entirely, so the honest control is to measure
consistency, cache and log every output, and keep a human check.

### 7. How do you stop the model guessing?
**Give it a legal way to say "not there", tell it to use it, and test it.** Every top-level fact is
nullable in the schema; the prompt says "return null rather than guess" and "never calculate BMI";
every fact needs a verbatim quote. I planted three missing values (2 BMI, 1 smoking status): all
three came back null. The grounding check then catches invented facts: 0 of 171 for the best
prompt.

### 8. How did you define precision and recall for extracted fields?
**Per fact, micro-averaged, with written matching rules.** Diagnoses match on canonical name (HTN =
hypertension), one-to-one; status scored separately. Medications match strictly on name, dose and
frequency after normalising spacing; a garbled dose counts as wrong. Single values must be exact
(BMI within 0.05). A wrong value is a false positive and a false negative; a value where the truth
is null is a false positive; a null where the truth has a value is a false negative; duplicates are
false positives. Best prompt: 170 TP, 1 FP, 1 FN → precision = recall = F1 = 0.994.

### 9. How does your grounding check work, and what can it miss?
**A fact is grounded if its quote appears word for word in the redacted text sent to the model, and
the value can be read from that quote.** Otherwise it is counted as a hallucination; I also check
the quote is on the cited page. Results: 0% ungrounded for zero-shot and chain-of-thought; few-shot
had 1 (correct value, quote reworded to match its example). It misses wrong values that really are
in the text: OCR errors (`400mcg` for `100mcg`), superseded readings, old doses. Those need comparison with the
truth, or a human. It is also strict: a correct value with a paraphrased quote is flagged.

### 10. Which prompt won the A/B test, by how much, and is the difference meaningful with 15 documents?
**Chain-of-thought: F1 0.994 vs zero-shot 0.988 and few-shot 0.980, but the gaps aren't
meaningful.** Paired bootstrap over documents: vs zero-shot +0.006, 95% CI [0.000, 0.015],
P(no gain) = 0.12, which is one fewer error (an old-dose trap). Vs few-shot +0.014, CI [0.000,
0.037], P = 0.11, driven by few-shot's 5 duplicates. With ~170 facts, one error is ~0.006 F1.
Chain-of-thought also costs ~30% more and is ~45% slower. I'd only decide with a larger,
representative set, and weigh cost and latency.

### 11. When would you move from prompting to RAG or fine-tuning?
**Prompting first; RAG when the model needs knowledge it doesn't have; fine-tuning when you have
lots of labelled data and a stable, narrow task.** Here each report fits in context, so no RAG is
needed for extraction. RAG would help to bring in underwriting manuals, rating guidelines or a
drug/diagnosis terminology (mapping to ICD-10 or SNOMED) at decision time. Fine-tuning (or a
smaller fine-tuned model) makes sense at a reinsurer's scale (about 1M pages a month) to cut cost and latency, once
there are thousands of reviewed extractions, with the same evaluation harness to prove it is no
worse.

### 12. What are the biases of LLM-as-judge?
**Self-preference, leniency, verbosity and position bias, and no ground truth of its own.** I used
a different, larger judge (`gpt-4.1`) than the summariser, strict three-level labels and an
explanation per verdict. On the first summaries it rated 70/75 supported, but 3 of its 5 flags were
its own errors, and it missed 11 of 12 over-claims ("after rest", "no conflicting readings") that a
simple rule check found after I tested the live app. On the final summaries: 74/75 supported, and its
one flag was wrong. So a judge helps to triage, but I pair it with targeted rule checks and a human
spot-check before quoting any number.

### 13. Two blood-pressure readings conflict: what should the system return?
**The one the business rule says to trust, with the evidence for both visible.** My rule: the
repeat reading after rest; across visits, the most recent. The prompt states the rule, and the
labels encode it. All three prompts got blood pressure right 15/15, including 8 documents with a
conflicting reading. In production the underwriting team owns the rule; the system should also
show the other reading so the underwriter can override it.

### 14. How would you defend against prompt injection in an uploaded document?
**Treat the document as data, constrain the output, and give the model no power.** The document is
wrapped in tags with an instruction to ignore instructions inside it; the output must fit a strict
schema; there are no tools, no browsing, and no actions, so the worst case is a wrong fact. The
grounding check rejects facts not quoted from the text, and the rules and the underwriter make the
decisions. Next steps: red-team with planted injections, scan uploads for instruction-like text,
and log and alert on schema failures. (I did not red-team in this project.)

### 15. Why is life and health underwriting high-risk under the EU AI Act, and what does that require?
**Annex III lists AI for risk assessment and pricing of natural persons in life and health
insurance as high-risk, because it affects access to essential financial services.** Providers
need a risk-management system, data governance, technical documentation, logging, transparency,
human oversight, accuracy, robustness and cybersecurity, a quality-management system and
post-market monitoring; deployers (the insurer) also do a fundamental-rights impact assessment.
One can argue a pure extraction aid is a "preparatory task", but in practice I'd treat it as
high-risk. Check the current application dates, because the EU has proposed changing the timeline.

### 16. How would you scale this to 1M pages a month?
**Queue-based workers, batch APIs, caching, routing by confidence, and continuous evaluation.**
1M pages is ~33,000 a day. OCR and redaction scale horizontally on CPU workers; LLM calls go
through a batch API (cheaper, not latency-critical) with retries and caching by document hash.
Cost estimate from measured tokens at 2025 list prices for `gpt-4.1-mini`: about $0.0006 per page
for extraction plus $0.0002 for the summary, so roughly $800 a month for 1M pages, before OCR
compute, which needs checking at current prices. Add monitoring (schema failures, null rates,
grounding rate, OCR confidence drift), a weekly labelled sample for F1, and human review routing.

### 17. How would an underwriter use and override it?
**As a pre-filled checklist with evidence.** They see each fact with its quote highlighted on the
page, the flags with the pages they rely on, and the summary. They confirm or correct each fact;
missing data becomes a "request evidence" flag. Corrections are logged, which gives new labels
for evaluation and later fine-tuning, and the decision is always theirs.

### 18. Did you use AI tools to build it, and how did you check their output?
**Yes: I used Claude Code as a coding assistant, and I checked everything with tests and data, not
trust.** 84 automated tests (schema, grounding, metrics, redaction, rules, app), CI on every
push, and tests that never call a real LLM. Labels are verified by construction (every quote
searched for on its page). Redaction was tested on unseen held-out sets, which caught real bugs
(a deleted BP and a deleted date). Testing the deployed app by hand on three samples found two more
problems the metrics had missed: a partial address leak on a scan and summaries that over-claimed;
both are now fixed and covered by automatic checks. Bugs were found in its own code by checking numbers that didn't
add up (a consistency check that ignored duplicates), and in the LLM judge by hand. I spot-checked
the documents, labels and judge verdicts myself. *(Do the spot-checks in the study plan
before the interview, so this sentence is true.)*
