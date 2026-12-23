import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from uw_doc_assistant.ingest import ingest_pdf, ocr_image, otsu_threshold, preprocess
from uw_doc_assistant.ocr_quality import cer, span_found, wer


def test_otsu_separates_two_levels():
    a = np.array([30] * 500 + [220] * 500, dtype=np.uint8)
    assert 30 <= otsu_threshold(a) < 220


def test_cer_wer():
    assert cer("abcd", "abcd") == 0
    assert cer("abcd", "abxd") == 0.25
    assert wer("BP 120/80 today", "BP 126/80 today") == pytest.approx(1 / 3)


def test_span_found_exact_and_fuzzy():
    page = "Meds: Levothyroxine 75 meg once daily. BP 125/87."
    assert span_found("BP 125/87", page) == (True, True)
    assert span_found("Levothyroxine 75 mcg once daily", page) == (False, True)
    assert span_found("Warfarin 5 mg", page)[1] is False


def test_ocr_reads_clean_image():
    img = Image.new("L", (900, 160), 255)
    ImageDraw.Draw(img).text(
        (20, 40), "Metformin 500 mg bid", fill=0, font=ImageFont.load_default(size=48)
    )
    text, conf, _ = ocr_image(preprocess(img))
    assert "Metformin" in text and "500" in text
    assert conf > 70


def test_ingest_uses_text_layer_or_ocr(small_corpus):
    root, labels = small_corpus
    for lab in labels:
        doc = ingest_pdf(root / "data" / "raw" / f"{lab.doc_id}.pdf")
        assert len(doc.pages) == lab.n_pages
        methods = {p.method for p in doc.pages}
        assert methods == ({"ocr"} if lab.is_scan else {"text"})
        if lab.is_scan:
            bp = lab.facts.blood_pressure
            page = doc.pages[bp.source_page - 1]
            assert page.ocr_confidence and page.ocr_confidence > 60
            assert f"{bp.systolic}/{bp.diastolic}" in page.text
