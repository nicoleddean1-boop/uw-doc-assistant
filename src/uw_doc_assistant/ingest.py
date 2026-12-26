"""Phase 2: read a PDF into per-page text, using OCR only where a page has no text layer.

- Text PDFs: `pdfplumber` reads the embedded text (exact, confidence 100).
- Scanned pages: rendered to an image, cleaned (median filter removes speckle noise, Otsu
  thresholding turns grey into black/white), then read with Tesseract via `pytesseract`; the page
  confidence is the mean of Tesseract's per-word confidences (0-100).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from statistics import mean
from typing import Literal

import numpy as np
import pdfplumber
import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageFilter
from pydantic import BaseModel

MIN_TEXT_CHARS = 20  # fewer embedded characters than this on a page -> treat it as a scan


class Page(BaseModel):
    page_no: int
    text: str
    method: Literal["text", "ocr"]
    ocr_confidence: float | None = None  # mean word confidence 0-100; None for text pages
    low_conf_words: int = 0  # words Tesseract scored below 60
    low_conf_tokens: list[str] = []  # those words, so facts quoting them can be flagged


class Document(BaseModel):
    doc_id: str
    source: str
    pages: list[Page]

    @property
    def any_ocr(self) -> bool:
        return any(p.method == "ocr" for p in self.pages)


def otsu_threshold(a: np.ndarray) -> int:
    """Grey level that best separates ink from paper (maximises between-class variance)."""
    hist = np.bincount(a.ravel(), minlength=256).astype(float)
    p = hist / hist.sum()
    w = np.cumsum(p)
    mu = np.cumsum(p * np.arange(256))
    between = (mu[-1] * w - mu) ** 2 / (w * (1 - w) + 1e-12)
    return int(np.argmax(between))


def preprocess(img: Image.Image) -> Image.Image:
    """Median filter (5x5) to remove speckle and noise, then Otsu binarisation."""
    a = np.asarray(img.convert("L").filter(ImageFilter.MedianFilter(5)))
    return Image.fromarray(((a > otsu_threshold(a)) * 255).astype(np.uint8))


LOW_CONF = 60
_UNIT_FIX = re.compile(r"(?<=\d)(\s?)meg\b")  # "100meg" -> "100mcg": 'meg' is not a unit


def fix_ocr_units(text: str) -> str:
    """OCR often reads 'mcg' as 'meg'; after a number it can only mean micrograms."""
    return _UNIT_FIX.sub(r"\1mcg", text)


def ocr_image(img: Image.Image, lang: str = "eng") -> tuple[str, float, int, list[str]]:
    """Return (text, mean word confidence, number and list of low-confidence words)."""
    data = pytesseract.image_to_data(
        img, lang=lang, config="--psm 3", output_type=pytesseract.Output.DICT
    )
    confs = [float(c) for c, w in zip(data["conf"], data["text"], strict=True) if w.strip()]
    confs = [c for c in confs if c >= 0]
    # rebuild text line by line from the same pass, so text and confidence always agree
    lines: dict[tuple[int, int, int], list[str]] = {}
    for i, word in enumerate(data["text"]):
        if word.strip():
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(word)
    text = fix_ocr_units("\n".join(" ".join(ws) for _, ws in sorted(lines.items())))
    low_tokens = [
        fix_ocr_units(w.strip())
        for w, c in zip(data["text"], data["conf"], strict=True)
        if w.strip() and 0 <= float(c) < LOW_CONF
    ]
    mean_conf = round(mean(confs), 1) if confs else 0.0
    return text, mean_conf, len(low_tokens), low_tokens


def ingest_pdf(path: Path, dpi: int = 300, lang: str = "eng", clean: bool = True) -> Document:
    pages: list[Page] = []
    raster = pdfium.PdfDocument(str(path))
    with pdfplumber.open(path) as pdf:
        for i, p in enumerate(pdf.pages):
            text = p.extract_text() or ""
            if len(text.strip()) >= MIN_TEXT_CHARS:
                pages.append(Page(page_no=i + 1, text=text, method="text"))
                continue
            img = raster[i].render(scale=dpi / 72).to_pil().convert("L")
            if clean:
                img = preprocess(img)
            ocr_text, conf, low, low_tokens = ocr_image(img, lang)
            pages.append(
                Page(
                    page_no=i + 1,
                    text=ocr_text,
                    method="ocr",
                    ocr_confidence=conf,
                    low_conf_words=low,
                    low_conf_tokens=low_tokens,
                )
            )
    raster.close()
    return Document(doc_id=path.stem, source=str(path), pages=pages)


def ingest_dir(
    raw_dir: Path, out_dir: Path, dpi: int = 300, lang: str = "eng", clean: bool = True
) -> list[Document]:
    out_dir.mkdir(parents=True, exist_ok=True)
    docs = []
    for pdf_path in sorted(raw_dir.glob("doc_*.pdf")):
        doc = ingest_pdf(pdf_path, dpi=dpi, lang=lang, clean=clean)
        (out_dir / f"{doc.doc_id}.json").write_text(doc.model_dump_json(indent=2), encoding="utf-8")
        docs.append(doc)
    return docs


def load_document(processed_dir: Path, doc_id: str) -> Document:
    return Document(**json.loads((processed_dir / f"{doc_id}.json").read_text(encoding="utf-8")))
