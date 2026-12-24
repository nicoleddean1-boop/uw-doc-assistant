"""Draw docs/img/pipeline.png.

Run from the repo root: uv run python scripts/make_pipeline_diagram.py
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

INK, INK2, BLUE, AQUA, ORANGE = "#191919", "#666666", "#257de0", "#00b894", "#f47230"
fig, ax = plt.subplots(figsize=(12, 4.6), dpi=200)
ax.set_xlim(0, 12)
ax.set_ylim(0, 4.6)
ax.axis("off")


def box(x, y, w, h, title, sub, color):
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.02,rounding_size=0.12",
            facecolor="white",
            edgecolor=color,
            linewidth=2,
        )
    )
    ax.text(
        x + w / 2,
        y + h * 0.66,
        title,
        ha="center",
        va="center",
        fontsize=10.5,
        color=INK,
        weight="bold",
    )
    ax.text(
        x + w / 2,
        y + h * 0.3,
        sub,
        ha="center",
        va="center",
        fontsize=7.5,
        color=INK2,
        linespacing=1.3,
    )


def arrow(x1, y1, x2, y2, color=INK2):
    ax.annotate(
        "", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=1.5)
    )


top = 2.75
h = 1.15
w = 1.75
xs = [0.15, 2.15, 4.15, 6.15]
box(xs[0], top, w, h, "Synthetic report", "PDF or scan, 2-4 pages", INK2)
box(xs[1], top, w, h, "Ingest + OCR", "pdfplumber / Tesseract\n+ page confidence", BLUE)
box(xs[2], top, w, h, "Redact PII", "Presidio: names, IDs,\naddresses, DOB", BLUE)
box(xs[3], top, w, h, "LLM extraction", "schema + quote + page;\nnull, never a guess", ORANGE)
box(8.3, top + 0.62, 1.75, 0.95, "Risk rules", "plain Python, no LLM", BLUE)
box(8.3, top - 0.55, 1.75, 0.95, "Summary", "LLM on redacted text,\n5 cited bullets", ORANGE)
box(10.25, top, 1.6, h, "Underwriter", "checks quotes,\ndecides", AQUA)
for a, b in zip(xs[:-1], xs[1:], strict=True):
    arrow(a + w, top + h / 2, b, top + h / 2)
arrow(xs[3] + w, top + h / 2, 8.3, top + 1.1)
arrow(xs[3] + w, top + 0.25, 8.3, top - 0.08)
arrow(10.05, top + 1.1, 10.25, top + 0.75)
arrow(10.05, top - 0.08, 10.25, top + 0.35)

box(
    1.6,
    0.2,
    8.45,
    1.25,
    "Evaluation harness (against ground-truth labels)",
    "field precision / recall / F1  ·  grounding check (hallucination rate)  ·  traps\n"
    "prompt A/B + bootstrap  ·  consistency over runs  ·  LLM-as-judge + hand spot-check",
    ORANGE,
)
arrow(xs[3] + w / 2, top, xs[3] + w / 2, 1.4, ORANGE)
arrow(xs[1] + w / 2, top, xs[1] + w / 2, 1.4, ORANGE)
arrow(xs[2] + w / 2, top - 0.0, xs[2] + w / 2, 1.4, ORANGE)
ax.text(5.05, 4.12, "only redacted text goes past here", fontsize=8, color=INK2, ha="center")
fig.savefig("docs/img/pipeline.png", facecolor="white", bbox_inches="tight")
