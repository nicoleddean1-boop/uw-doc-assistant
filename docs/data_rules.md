# Synthetic data and labelling rules

**All documents are synthetic.** Names, addresses, phone numbers, record numbers and medical
histories are generated with a fixed seed (Faker + Python `random`). No real patient data is used.

## How the data is made
1. **Ground truth first** (`synth/truth.py`): for each applicant we choose conditions, medications,
   BMI, blood pressure, smoking status and dates, plus which "traps" the document will contain.
2. **Render** (`synth/render.py`): the truth is written in one of four formats: an attending
   physician's statement (`aps`), a GP letter (`letter`), two-visit progress notes (`soap`) or an
   insurer paramedical exam (`paramed`). Some documents get a fax cover page or a lab-results page.
   While writing, the exact text span and page of every fact are recorded as the label's
   `evidence` and `source_page`.
3. **Verify**: every label span is searched for on its page in the PDF text. Generation fails if any
   span is missing or a page overflowed.
4. **Scan** 4 documents (one per format): pages are rasterised at 200 dpi, rotated ±2°, blurred,
   given noise, dust and JPEG artefacts, and saved as image-only PDFs.

Reproduce everything with `uv run uw-doc generate` (seed 42 in `configs/config.yaml`).

## Which value is the truth (labelling rules)
| Situation | Rule | Trap recorded as |
|---|---|---|
| Two BP readings at one visit (on arrival vs after rest) | the **repeat reading after rest** | `superseded_bp` |
| BP or BMI at an earlier visit and at the latest visit | the **latest visit** | `superseded_bp`, `superseded_bmi` |
| Medication dose changed since an earlier visit | the **current** dose | `old_dose` |
| A planned future dose change | the **current** dose, not the planned one | `planned_dose` |
| "No history of X" / "denies X" | X is **not** a diagnosis | `negation` |
| Family history | **not** the applicant's diagnosis | `family_history` |
| Resolved or treated condition | diagnosis with `status: past` | – |
| Value not written in the document | **null** (BMI missing in 2 docs, smoking in 1) | – |

Diagnoses use canonical lower-case names (`HTN` → `hypertension`, `T2DM` → `type 2 diabetes mellitus`).
Medication frequencies are canonical codes: `qd`, `bid`, `tid`, `qhs`, `prn`, `weekly`.
