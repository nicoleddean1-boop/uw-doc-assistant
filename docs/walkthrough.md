# Three-minute walkthrough (spoken script)

*About 430 words, roughly three minutes at a calm pace. Pauses are marked with "/".*

---

I built a small version of an underwriting document assistant: it reads a medical report and
gives the underwriter structured facts and a short summary, where every fact points to the exact
quote and page it came from. / And because accuracy is the whole point, most of my effort went into
measuring it.

**Data.** I used synthetic data only, never real patients. I generated the truth first, fifteen
applicants, and then wrote each one as a realistic report in four formats: physician statements,
GP letters, two-visit progress notes and nurse exams. Four are scanned images. I planted the hard
cases on purpose: two blood-pressure readings, an old BMI, a planned dose change, "no history of
diabetes", and family history. Because the code generated the documents, I know the right answer and the
exact page for every fact.

**Pipeline.** First OCR. On the scans, raw Tesseract got a quarter of the characters wrong;
denoising and binarisation brought that down to under two percent. Then I remove names, addresses,
IDs and date of birth with Presidio before anything reaches the model, because health data is a
special category under GDPR. On thirty unseen documents, including scans, it removed over ninety-nine
percent of identifiers and kept every clinical fact. / Then the model, here GPT-4.1-mini at temperature zero,
fills a strict schema: each fact has a quote and a page, and it must return null rather than guess.
Risk flags like BMI over thirty-five come from plain rules, not from the model, so they are
transparent and testable.

**Evaluation.** I compared three prompts on the same documents. Chain-of-thought scored best, F1
point nine nine four, with no hallucinated facts; zero-shot was point nine eight eight. / But
that gap is one error out of a hundred and seventy-one facts, and the bootstrap interval includes
zero, so I would not choose a prompt on it. The one error left is more interesting: the OCR turned
"100 micrograms" into "400", and the model copied it faithfully. My grounding check cannot catch
that, because the wrong text really is on the page, but the OCR was unsure of that word, so the
system now flags it for the underwriter to check against the page image. / I also ran the best prompt three times: one
report in fifteen changed, so temperature zero is not deterministic.

**What I'd do next.** Test on a larger, representative set, route low-confidence OCR pages to
people, and treat it as a high-risk system under the EU AI Act, with logging, oversight and
monitoring. / The whole project cost about forty-four cents in API calls, and every number I quoted
comes from code that ran.
