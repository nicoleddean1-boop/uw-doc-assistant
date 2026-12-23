# PII redaction (phase 3)

`uv run uw-doc redact` removes personal identifiers from every ingested document with
**Microsoft Presidio** and writes the result to `data/redacted/`. **Only redacted text is ever sent to
an LLM.** What was removed is kept locally next to it, for audit.

## Why redact before the LLM call (GDPR in brief)
- **Health data is a special category** (GDPR Art. 9). Processing it is forbidden unless an exception
  applies; in insurance this is usually the applicant's **explicit consent** or a national-law
  condition (e.g. the UK's insurance condition in the Data Protection Act 2018).
- **Data minimisation** (Art. 5(1)(c)): use only data that is adequate, relevant and necessary for
  the purpose. The model needs the medical facts, not who the person is.
- **Data protection by design** (Art. 25): build the protection into the pipeline, so no one has to
  remember to do it.
- The LLM provider is a **processor** (Art. 28): a contract, retention limits and rules on transfers
  outside the EU (Art. 44 onwards) are needed. Sending less identifying data lowers that risk.
- **Redacted is not anonymous.** The insurer can re-link the text to the person through the
  document ID, so it is **pseudonymised** (Art. 4(5)) and still personal health data (Recital 26).
  Redaction reduces the risk; it does not take the data outside GDPR. Large-scale processing of
  health data also needs a **DPIA** (Art. 35).

## What is kept and what is removed
| Removed (placeholder) | Kept, and why |
|---|---|
| Patient, doctor and examiner names (`<PERSON>`) | Diagnoses, past conditions: the core underwriting facts |
| Clinic names (`<CLINIC>`): they contain surnames | Medications, doses, frequencies |
| Street addresses, postcodes, ZIP codes, places | BMI, height, weight, blood pressure, pulse, lab values |
| Phone and fax numbers | Smoking and alcohol status |
| Medical record and policy numbers | **Clinical dates** (exam, report, visits, diagnosis years): needed to judge recency and control |
| Date of birth (`<DATE_OF_BIRTH>`) | Sex/pronouns (part of the clinical picture) |

Age is not lost: the underwriting system already holds it from the application, so the model doesn't
need the date of birth. Presidio's generic `DATE_TIME` entity is **not** used, because it would delete the
clinical dates.

## How it works
- **spaCy NER** (`en_core_web_lg`) finds names and places.
- **Regex recognizers** for MRN, policy number, UK postcodes, US state + ZIP, street and military
  addresses, phone numbers (9+ digits, never a date or a `120/80` reading), the date next to "DOB"
  or "Date of birth", and clinic names.
- **Allow-list** of drug and condition names, so `Lisinopril` is never taken for a person.
- **Guards:** a NER span that is only a date, or only clinical words (e.g. "hx Hodgkin"), is kept.
  A NER span never crosses a line break.

## How it is measured (`reports/redaction*.json`, `reports/redaction.csv`)
- **PII recall** = 1 − leak rate. Each name token, address part, phone number (last 7 digits), ID
  and date of birth from the label is searched for after redaction. Long items also count as leaked
  on a fuzzy match, to catch OCR-garbled leaks.
- **Precision** = share of removed spans that really were PII.
- **Clinical spans kept** = share of labelled facts and traps that survive redaction.

## Results
| Set | PII items | Leaked | Recall | Precision | Clinical spans kept |
|---|---|---|---|---|---|
| Main corpus (15 docs, 4 scans; rules written while looking at it) | 211 | 0 | 1.000 | 0.942 | 226/226 |
| Held-out seed 2024 (30 new docs, first try) | 424 | 5 | 0.988 | 0.964 | 446/447 (**a BP reading deleted**) |
| Held-out seed 2025 (after fixing those) | 421 | 3 | 0.993 | 0.958 | 455/457 (**an exam date deleted**) |
| **Held-out seed 2026 (final, not tuned on)** | **427** | **5** | **0.988** | **0.959** | **460/460** |

What the held-out sets taught us:
- The main-corpus score of 100% was too optimistic: the rules had been written while looking at it.
  Each fresh set found new failures, so each was used once, then replaced.
- **Over-redaction can be a safety problem too.** On seed 2024 the phone pattern swallowed a
  blood-pressure value; on seed 2025 spaCy labelled an exam date as a place. Both are now
  prevented by rules, and are covered by tests.
- Remaining leaks (seed 2026): spaCy missed two doctors' names and one ship-style military address.
  Names are the hardest PII for rules and NER; a production system would add a dictionary of the
  names already known from the application form and route low-confidence pages to a human.
- Remaining false positives are harmless words: "Practitioner", state codes, question numbers ("Q6").
