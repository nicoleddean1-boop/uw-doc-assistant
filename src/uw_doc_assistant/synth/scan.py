"""Turn a clean PDF into a fake scan: image-only pages with noise, slight rotation and blur."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageFilter


def degrade_page(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    img = img.convert("L")
    angle = float(rng.uniform(-2.0, 2.0))
    img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(radius=float(rng.uniform(0.5, 1.1))))
    a = np.asarray(img, dtype=np.float32)
    a = a + rng.normal(0, rng.uniform(8, 16), a.shape)  # sensor noise
    speck = rng.random(a.shape)
    a[speck < 0.0015] = 0  # dust
    a[speck > 0.9985] = 255
    a = a * rng.uniform(0.92, 1.0) + rng.uniform(0, 12)  # uneven exposure
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    buf = io.BytesIO()  # JPEG artefacts, like a real office scanner
    img.save(buf, format="JPEG", quality=int(rng.integers(55, 75)))
    return Image.open(io.BytesIO(buf.getvalue()))


def make_scan(clean_pdf: Path, out_pdf: Path, seed: int, dpi: int = 200) -> dict:
    """Rasterise each page, degrade it, and save an image-only PDF. Returns the scan settings."""
    rng = np.random.default_rng(seed)
    pdf = pdfium.PdfDocument(str(clean_pdf))
    pages = [degrade_page(p.render(scale=dpi / 72).to_pil(), rng) for p in pdf]
    pdf.close()
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    pages[0].save(out_pdf, "PDF", resolution=dpi, save_all=True, append_images=pages[1:])
    return {"dpi": dpi, "n_pages": len(pages)}
