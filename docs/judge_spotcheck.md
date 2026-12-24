# LLM-as-judge: spot-check sheet

The judge (`gpt-4.1`) rated 75 summary bullets (15 documents × 5): **70 supported, 5 partially
supported, 0 unsupported** (`reports/judge.csv`). An LLM judge is itself an unverified model, so
its verdicts were checked against the documents. The builder (Claude) checked them first; **Nicole:
please confirm or correct the last column.**

## The 5 bullets the judge marked "partially supported"
| Doc | Bullet (short) | Judge's reason | Builder's check | Nicole |
|---|---|---|---|---|
| doc_05 #4 | "Latest BP … **after rest** is 160/92" | "after rest" is not in the document | **Judge right.** The APS table gives one reading with no rest mentioned; the summary added a detail. | |
| doc_06 #5 | Non-smoker; lab values HbA1c 7.6% … TSH 3.1 | complains about BP "after rest" | **Judge wrong.** The bullet has no blood pressure; every value matches the lab page. | |
| doc_07 #5 | "… empagliflozin dose was **reduced** between visits" | document only says "adjusted" | **Borderline.** Earlier visit 20 mg, current 10 mg, so "reduced" is true, but it is an inference. | |
| doc_13 #5 | "No smoking status is mentioned; alcohol 2 drinks/week …" | says the bullet is accurate, then marks it partial | **Judge wrong** (inconsistent verdict). | |
| doc_15 #1 | GERD treated with pantoprazole 40 mg and omeprazole 20 mg | claims pantoprazole "replaced" omeprazole | **Judge wrong.** The document lists both as current; "replaced" is not in it. | |

Builder's tally: 1 right, 1 borderline, 3 judge errors. The judge's *flags* were mostly false
alarms, so the "70/75 supported" figure should not be quoted without this check.

## 5 random "supported" bullets (seed 42), to check for missed problems
| Doc | Bullet | Builder's check | Nicole |
|---|---|---|---|
| doc_03 #5 | BP 133/90 on 4 May 2025 and 116/85 on 20 Feb 2026; rosuvastatin adjusted downward; no kidney disease, diabetes or seizures | Supported (20 mg → 10 mg; negations correct) | |
| doc_01 #4 | 08/15/2025: 192 cm, 83 kg, BMI 22.5, BP 142/90; same BP on 03/14/2024 | Supported (scanned doc; both table rows) | |
| doc_08 #4 | Applicant denies tobacco or nicotine use | Supported | |
| doc_07 #4 | Current smoker, 1 pack per day for 14 years; good exercise tolerance | Supported | |
| doc_07 #1 | GAD, AF since 2013, T2DM since 2019, treated with empagliflozin and others | Supported | |
