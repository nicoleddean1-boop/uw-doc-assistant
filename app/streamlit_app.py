"""Streamlit demo for uw-doc-assistant. ALL DATA IS SYNTHETIC.

Tabs:
- Demo: browse the 15 synthetic reports with saved AI results (no API calls, no cost).
- Live: upload a synthetic PDF and run the full pipeline (needs OPENAI_API_KEY and APP_PASSWORD
  in Streamlit secrets).
- Evaluation: the phase 6 results.

Run locally:  uv run streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import tempfile
from pathlib import Path

# Always import the project code from this repository's src/ folder, never from an older copy
# installed in the environment (Streamlit Cloud does not always reinstall it after a push).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
import streamlit as st  # noqa: E402

from uw_doc_assistant.config import ROOT, load_config  # noqa: E402
from uw_doc_assistant.evaluation.grounding import ground_extraction, mark_ocr_uncertain  # noqa: E402
from uw_doc_assistant.evaluation.metrics import score_document  # noqa: E402
from uw_doc_assistant.labels import DocLabel  # noqa: E402
from uw_doc_assistant.rules import evaluate_rules, flags_as_dicts  # noqa: E402

st.set_page_config(page_title="Underwriting document assistant (synthetic)", layout="wide")
CFG = load_config()
P = CFG["paths"]
SEVERITY_ICON = {"high": "🔴", "medium": "🟠", "info": "ℹ️"}


# ------------------------------------------------------------------ data helpers
@st.cache_resource(show_spinner="Generating the synthetic PDFs (first start only)...")
def ensure_pdfs() -> bool:
    raw = ROOT / P["raw_dir"]
    if not (raw / "doc_01.pdf").exists():
        from uw_doc_assistant.synth.generate import generate

        generate(CFG, root=ROOT)
    return True


def page_image(pdf_path: Path, page_no: int, scale: float = 1.3):
    pdf = pdfium.PdfDocument(str(pdf_path))
    img = pdf[page_no - 1].render(scale=scale).to_pil()
    pdf.close()
    return img


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def demo_result(doc_id: str) -> dict:
    variant = CFG["llm"]["prompt"]
    ext = load_json(ROOT / P["extractions_dir"] / f"{variant}_r0" / f"{doc_id}.json")
    red = load_json(ROOT / P["redacted_dir"] / f"{doc_id}.json")
    summ = load_json(ROOT / P["summaries_dir"] / f"{doc_id}.json")
    extraction = ext["extraction"]
    pages = [p["text"] for p in red["pages"]]
    grounding = ground_extraction(extraction, pages)
    mark_ocr_uncertain(grounding, [p.get("low_conf_tokens", []) for p in red["pages"]])
    return {
        "doc_id": doc_id,
        "pages": [
            {
                "page_no": p["page_no"],
                "method": p["method"],
                "ocr_confidence": p["ocr_confidence"],
                "redacted_text": p["text"],
                "pii_removed": len(p["spans"]),
            }
            for p in red["pages"]
        ],
        "extraction": extraction,
        "extraction_meta": ext["meta"],
        "grounding": grounding,
        "flags": flags_as_dicts(evaluate_rules(extraction)),
        "summary": summ["summary"],
        "summary_meta": summ["meta"],
        "cost_usd": ext["meta"]["cost_usd"] + summ["meta"]["cost_usd"],
    }


# ------------------------------------------------------------------ rendering
def fact_rows(extraction: dict, grounding: list[dict]) -> list[dict]:
    g = {(r["field"], r["evidence"]): r for r in grounding}
    rows = []

    def add(field, value, fact):
        r = g.get((field, fact["evidence"]), {})
        rows.append(
            {
                "field": field.replace("_", " "),
                "value": str(value),
                "page": fact["source_page"],
                "evidence (quote)": fact["evidence"],
                "grounded": "✅" if r.get("grounded") else "⚠️ check",
                "OCR": "⚠️ uncertain: check page image" if r.get("ocr_uncertain") else "",
            }
        )

    for d in extraction["diagnoses"]:
        add("diagnoses", f"{d['name']} ({d['status']})", d)
    for m in extraction["medications"]:
        add("medications", f"{m['name']} {m['dose'] or ''} {m['frequency'] or ''}".strip(), m)
    if extraction.get("bmi"):
        add("bmi", extraction["bmi"]["value"], extraction["bmi"])
    if extraction.get("blood_pressure"):
        bp = extraction["blood_pressure"]
        add("blood_pressure", f"{bp['systolic']}/{bp['diastolic']}", bp)
    if extraction.get("smoker_status"):
        add("smoker_status", extraction["smoker_status"]["value"], extraction["smoker_status"])
    for k, v in extraction["dates"].items():
        if v:
            add(k, v["value"], v)
    for k in ("bmi", "blood_pressure", "smoker_status"):
        if not extraction.get(k):
            rows.append(
                {
                    "field": k.replace("_", " "),
                    "value": "not in document (null)",
                    "page": None,
                    "evidence (quote)": "",
                    "grounded": "",
                }
            )
    return rows


def highlighted(text: str, quotes: list[str]) -> str:
    out = html.escape(text)
    for q in sorted({q for q in quotes if q}, key=len, reverse=True):
        pattern = re.escape(html.escape(q)).replace(r"\ ", r"\s+")
        out = re.sub(pattern, lambda m: f"<mark>{m.group(0)}</mark>", out)
    return f"<div style='white-space:pre-wrap;font-family:monospace;font-size:0.85em'>{out}</div>"


def render_result(result: dict, pdf_path: Path | None, key: str, truth: dict | None = None):
    ex = result["extraction"]
    if ex is None:
        st.error(f"The model returned no usable output: {result['extraction_meta']['error']}")
        return
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Risk flags (rules, no AI)")
        if result["flags"]:
            for f in result["flags"]:
                pages = f" (p. {', '.join(map(str, f['pages']))})" if f["pages"] else ""
                st.markdown(
                    f"{SEVERITY_ICON[f['severity']]} **{f['rule_id']}**: {f['message']}{pages}"
                )
        else:
            st.markdown("No flags.")
        if result.get("summary"):
            st.subheader("Summary for the underwriter (AI)")
            for b in result["summary"]["bullets"]:
                st.markdown(f"- {b['text']} *(p. {', '.join(map(str, b['source_pages']))})*")
        st.subheader("Extracted facts, each with its quote and page")
        df = pd.DataFrame(fact_rows(ex, result["grounding"]))
        st.dataframe(df, hide_index=True, use_container_width=True)
        if truth is not None:
            s = score_document(result["doc_id"], ex, truth).total()
            st.caption(
                f"Against the answer key: {s.tp} correct, {s.fp} wrong or extra, "
                f"{s.fn} missed (F1 {s.f1:.3f})."
            )
        meta = result["extraction_meta"]
        st.caption(
            f"Model {meta['model_served']} · prompt {meta['prompt']} · "
            f"cost ${result['cost_usd']:.4f} · extraction {meta['latency_s']} s"
        )
    with right:
        st.subheader("Source pages")
        n = len(result["pages"])
        page = st.radio("Page", list(range(1, n + 1)), horizontal=True, key=f"page_{key}")
        info = result["pages"][page - 1]
        conf = f", OCR confidence {info['ocr_confidence']}" if info["ocr_confidence"] else ""
        st.caption(f"Read by {info['method']}{conf}; {info['pii_removed']} identifiers removed.")
        view = st.radio(
            "View",
            ["Redacted text sent to the AI", "Original page image"],
            horizontal=True,
            key=f"view_{key}",
        )
        if view.startswith("Original") and pdf_path and pdf_path.exists():
            st.image(page_image(pdf_path, page), use_container_width=True)
        else:
            quotes = [r["evidence"] for r in result["grounding"] if r["source_page"] == page]
            st.markdown(highlighted(info["redacted_text"], quotes), unsafe_allow_html=True)


# ------------------------------------------------------------------ page
st.title("Underwriting document assistant")
st.warning("**All data here is synthetic.** Never upload real patient documents.")
tab_demo, tab_live, tab_eval = st.tabs(
    ["Demo (saved results)", "Upload a report (live)", "Evaluation"]
)

with tab_demo:
    st.markdown(
        "Browse the 15 synthetic reports with the AI results saved from our real runs. "
        "No API calls are made here."
    )
    ids = sorted(p.stem for p in (ROOT / P["labels_dir"]).glob("doc_*.json"))
    doc_id = st.selectbox("Report", ids)
    label = DocLabel(**load_json(ROOT / P["labels_dir"] / f"{doc_id}.json"))
    st.caption(
        f"Format: {label.template} · {label.n_pages} pages · "
        f"{'scanned image (OCR)' if label.is_scan else 'text PDF'}"
    )
    ensure_pdfs()
    render_result(
        demo_result(doc_id),
        ROOT / P["raw_dir"] / f"{doc_id}.pdf",
        "demo",
        truth=label.facts.model_dump(mode="json"),
    )

with tab_live:
    st.markdown(
        "Upload a synthetic report (PDF, at most 10 pages). It is read, redacted, and "
        "only the redacted text is sent to the AI. Nothing is stored."
    )
    sample_dir = ROOT / "docs" / "samples"
    cols = st.columns(3)
    for c, f in zip(cols, sorted(sample_dir.glob("*.pdf")), strict=False):
        c.download_button(
            f"Download sample {f.stem}", f.read_bytes(), f.name, mime="application/pdf"
        )
    # Docker or local: APP_PASSWORD environment variable; Streamlit Cloud: App settings -> Secrets
    app_password = os.environ.get("APP_PASSWORD")
    if not app_password:
        try:
            app_password = st.secrets.get("APP_PASSWORD")
        except Exception:  # no secrets file
            app_password = None
    if not app_password:
        st.info(
            "Live mode is off: set APP_PASSWORD and OPENAI_API_KEY in the app's secrets "
            "(or as environment variables)."
        )
    else:
        pw = st.text_input("Password for live mode", type="password")
        up = st.file_uploader("Synthetic report (PDF)", type=["pdf"])
        if pw and pw != app_password:
            st.error("Wrong password.")
        elif pw == app_password and up is not None:
            if up.size > 5_000_000:
                st.error("File too large (max 5 MB).")
            elif st.button("Run the pipeline"):
                from uw_doc_assistant.pipeline import process_pdf

                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / Path(up.name).name
                    path.write_bytes(up.getvalue())
                    try:
                        with st.spinner("OCR, redaction, extraction and summary..."):
                            result = process_pdf(path, CFG)
                        render_result(result, path, "live")
                    except Exception as e:  # show the reason, never the key
                        st.error(f"Could not process the file: {type(e).__name__}: {e}")

with tab_eval:
    reports = ROOT / P["reports_dir"]
    st.markdown(
        "Phase 6 evaluation on the 15 synthetic reports (`reports/results.csv`). "
        "Details: `docs/evaluation.md`."
    )
    res = pd.read_csv(reports / "results.csv")
    cols = [
        "prompt",
        "precision",
        "recall",
        "f1",
        "f1_ci95_low",
        "f1_ci95_high",
        "hallucination_rate",
        "trap_errors",
        "duplicate_errors",
        "cost_usd_per_doc",
        "latency_s_per_doc",
    ]
    st.dataframe(res[cols], hide_index=True, use_container_width=True)
    c1, c2 = st.columns(2)
    c1.image(str(reports / "figures" / "f1_by_prompt.png"))
    c2.image(str(reports / "figures" / "errors_by_prompt.png"))
    cons = load_json(reports / "consistency.json")
    st.markdown(
        f"**Consistency** ({cons['prompt']}, {cons['runs']} runs): "
        f"{cons['doc_identical']} of {cons['docs']} reports identical; "
        f"{cons['field_pairs'] - cons['field_identical']} of {cons['field_pairs']} "
        f"report-field pairs changed."
    )
    c3, _ = st.columns(2)
    c3.image(str(reports / "figures" / "f1_by_field.png"))
