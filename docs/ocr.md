# Ingest and OCR (phase 2)

`uv run uw-doc ingest` reads every PDF in `data/raw/` into per-page text (`data/processed/`) and
writes `reports/ocr_quality.csv`.

- **Text PDFs:** `pdfplumber` reads the embedded text layer.
- **Scanned pages** (fewer than 20 characters of embedded text): rendered at 300 dpi, cleaned with a
  5×5 median filter and Otsu binarisation, then read by Tesseract 5 (`--psm 3`). Each page keeps
  Tesseract's mean word confidence.

## How OCR quality is measured
Each scan was made from a clean PDF, so the clean text is the reference.
- **CER / WER:** character / word edit distance divided by reference length.
- **Fact-span recall:** share of labelled facts and traps on a page still findable in the OCR text,
  exactly or fuzzily (rapidfuzz `partial_ratio` ≥ 90). This is the metric that matters for extraction.

## Results (13 scanned pages, 4 documents; 33 text pages for comparison)
| Setting | Mean CER | Mean WER | Spans found (exact) | Spans found (fuzzy) | Mean confidence |
|---|---|---|---|---|---|
| Text layer (33 pages) | 0.000 | 0.000 | 100% (156/156) | 100% | – |
| OCR, raw image | 0.269 | 0.660 | 53.5% | 69.0% | 60.1 |
| OCR, median filter + Otsu | **0.017** | **0.073** | **95.8%** | **98.6%** | **90.5** |
| + unit rule (meg → mcg) | 0.017 | 0.073 | 95.8% | **100%** | 90.5 |

- Page confidence and CER are strongly linked (Pearson r = −0.91), so low-confidence pages can be
  routed to a human.
- The preprocessing was chosen by trying four options on 3 of these 13 pages, so the numbers are
  slightly optimistic; a real system would tune on separate documents.
- Worst remaining error: `Albuterol inhaler 100mcg` was read as `400meg`. A wrong **number** that
  still looks plausible is the most dangerous OCR failure for underwriting.

## Fixes added after the end-to-end evaluation
The evaluation showed the model copying an OCR error on doc_01 (`100mcg` read as `400meg`).
- **Unit rule:** after a number, "meg" can only be OCR's misreading of "mcg", so it is corrected.
  Facts findable on scanned pages rose to **100%** (fuzzy; 95.8% exact), mean CER 1.69%.
- **Uncertainty flag:** words Tesseract scores below 60 are stored per page (only those that
  survive redaction). A fact whose quote contains one with a digit is flagged "OCR uncertain:
  check the page image". The wrong `400mcg` had confidence 23, so it is flagged.
- **Rejected:** 400 dpi rendering fixed doc_01 but raised CER on the other scans from 1.7% to 5.3%
  and helped nothing on 8 unseen scans; one-document tuning was not adopted.
