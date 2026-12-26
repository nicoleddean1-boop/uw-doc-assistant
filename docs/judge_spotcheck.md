# LLM-as-judge: spot-check sheet

An LLM judge is itself an unverified model, so its verdicts are checked against the documents.
The builder (Claude) checked them first; a human reviewer confirms or corrects the last column
of the v4 tables (the current summaries).

## Current summaries (prompt v4): 74 supported, 1 partially supported, 0 unsupported
| Doc | Bullet (short) | Judge's reason | Builder's check | Reviewer |
|---|---|---|---|---|
| doc_15 #1 | GERD treated with pantoprazole 40 mg and omeprazole 20 mg | unclear if both are taken | **Judge wrong.** "Current meds" on page 2 lists both. (It made the same objection on v1 and v3.) | |

5 random "supported" v4 bullets (seed 42), all checked as correct by the builder:
| Doc | Bullet | Builder's check | Reviewer |
|---|---|---|---|
| doc_03 #5 | Current smoker, 5 cigarettes/day as of 20 Feb 2026; good exercise tolerance | Supported | |
| doc_01 #4 | Past pneumonia (2002); no history of hepatitis, cancer or stroke | Supported (negations correct) | |
| doc_08 #1 | CAD (2020), depression (since 2010), appendectomy (2017) | Supported | |
| doc_07 #2 | Buspirone 10 mg bid, apixaban 5 mg bid, metoprolol 25 mg bid, empagliflozin 10 mg qd; empagliflozin dose adjusted | Supported | |
| doc_06 #4 | Latest BP 151/85 on 08/28/2025; 192 cm, 122 kg, BMI 33.1 | Supported (date page added automatically) | |

## History

### v3: 72 supported, 3 partially supported, 0 unsupported
| Doc | Bullet (short) | Judge's reason | Builder's check | Reviewer |
|---|---|---|---|---|
| doc_06 #5 | Labs HbA1c 7.6% … "all within or near reference ranges" | HbA1c 7.6% is above < 5.7% | **Judge right.** Overstated; the summary should not interpret the labs. | |
| doc_02 #5 | Never smoker; labs … "all within reference ranges" | its own explanation ends "so this is supported" | **Judge wrong** (inconsistent verdict). All values are inside the printed ranges. | |
| doc_11 #5 | Labs … "all within reference ranges" | says the document only states "No critical values" | **Judge wrong.** The lab table prints each range and every value is inside it. | |

5 random "supported" v3 bullets (seed 42), all checked as correct by the builder:
| Doc | Bullet | Builder's check | Reviewer |
|---|---|---|---|
| doc_04 #1 | GAD (2023), acid reflux (2022), hypothyroidism (2008), on buspirone, pantoprazole, levothyroxine | Supported | |
| doc_01 #4 | 08/15/2025: 192 cm, 83 kg, BMI 22.5, BP 142/90; earlier 03/14/2024: 187 cm, 66 kg, BMI 18.9, BP 142/90 | Supported (scan; both table rows) | |
| doc_08 #3 | Latest BP on 02 Nov 2025 is 123/89; BMI 26.5 (5'8", 174 lb) | Supported | |
| doc_07 #4 | Current smoker, 1 pack per day for 14 years; good exercise tolerance | Supported | |
| doc_07 #1 | GAD (2016), AF (since 2013), T2DM (since 2019) | Supported | |

Across the summary versions the judge's flags were often its own errors (v1: 3 of 5; v2: 1 of 3;
v3: 2 of 3; v4: 1 of 1), and in v1 it missed most of the "after rest" and "no conflicts"
problems that a simple rule-based check found (12 problem bullets). Use the judge to triage, never
as the final word.

### Original summaries (prompt v1): 70 supported, 5 partially supported, 0 unsupported
### v1: the 5 bullets the judge marked "partially supported"
| Doc | Bullet (short) | Judge's reason | Builder's check | Reviewer |
|---|---|---|---|---|
| doc_05 #4 | "Latest BP … **after rest** is 160/92" | "after rest" is not in the document | **Judge right.** The APS table gives one reading with no rest mentioned; the summary added a detail. | |
| doc_06 #5 | Non-smoker; lab values HbA1c 7.6% … TSH 3.1 | complains about BP "after rest" | **Judge wrong.** The bullet has no blood pressure; every value matches the lab page. | |
| doc_07 #5 | "… empagliflozin dose was **reduced** between visits" | document only says "adjusted" | **Borderline.** Earlier visit 20 mg, current 10 mg, so "reduced" is true, but it is an inference. | |
| doc_13 #5 | "No smoking status is mentioned; alcohol 2 drinks/week …" | says the bullet is accurate, then marks it partial | **Judge wrong** (inconsistent verdict). | |
| doc_15 #1 | GERD treated with pantoprazole 40 mg and omeprazole 20 mg | claims pantoprazole "replaced" omeprazole | **Judge wrong.** The document lists both as current; "replaced" is not in it. | |

Builder's tally: 1 right, 1 borderline, 3 judge errors.

### v1: 5 random "supported" bullets (seed 42)
| Doc | Bullet | Builder's check | Reviewer |
|---|---|---|---|
| doc_03 #5 | BP 133/90 on 4 May 2025 and 116/85 on 20 Feb 2026; rosuvastatin adjusted downward; no kidney disease, diabetes or seizures | Supported (20 mg → 10 mg; negations correct) | |
| doc_01 #4 | 08/15/2025: 192 cm, 83 kg, BMI 22.5, BP 142/90; same BP on 03/14/2024 | Supported (scanned doc; both table rows) | |
| doc_08 #4 | Applicant denies tobacco or nicotine use | Supported | |
| doc_07 #4 | Current smoker, 1 pack per day for 14 years; good exercise tolerance | Supported | |
| doc_07 #1 | GAD, AF since 2013, T2DM since 2019, treated with empagliflozin and others | Supported | |
