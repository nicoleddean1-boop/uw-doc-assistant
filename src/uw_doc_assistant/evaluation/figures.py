"""Static figures for the evaluation (PNG, light mode). Palette slots from the dataviz reference:
slot 1 blue for single-series charts; slots 1-3 (blue, orange, aqua) for the error breakdown.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def _style(ax, title: str, subtitle: str = "") -> None:
    ax.set_title(title, loc="left", color=INK, fontsize=12, pad=18 if subtitle else 8)
    if subtitle:
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=INK2, fontsize=9)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def f1_by_prompt(rows: list[dict], out: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 2.8), dpi=150)
    names = [r["prompt"].replace("_", "-") for r in rows]
    y = range(len(rows))
    for i, r in enumerate(rows):
        ax.plot(
            [r["f1_ci95_low"], r["f1_ci95_high"]],
            [i, i],
            color=BLUE,
            linewidth=2,
            solid_capstyle="round",
        )
        ax.plot(
            r["f1"], i, "o", color=BLUE, markersize=8, markeredgecolor="white", markeredgewidth=2
        )
        ax.text(r["f1_ci95_high"] + 0.003, i, f"{r['f1']:.3f}", va="center", color=INK, fontsize=9)
    ax.set_yticks(list(y), names)
    ax.invert_yaxis()
    lo = min(r["f1_ci95_low"] for r in rows)
    ax.set_xlim(max(0.0, lo - 0.03), 1.02)
    ax.set_xticks([t for t in ax.get_xticks() if t <= 1.0])
    ax.set_xlabel(
        "Micro F1 (dot) with 95% bootstrap interval over 15 documents", color=INK2, fontsize=9
    )
    _style(ax, "Field-level F1 by prompt", "Synthetic data, gpt-4.1-mini, temperature 0")
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)


def f1_by_field(per_field: dict, prompt: str, out: Path) -> None:
    items = list(per_field.items())
    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=150)
    names = [k.replace("_", " ") for k, _ in items]
    vals = [c.f1 for _, c in items]
    ax.barh(names, vals, color=BLUE, height=0.55)
    for i, (_, c) in enumerate(items):
        ax.text(
            c.f1 + 0.005,
            i,
            f"{c.f1:.3f}  (TP {c.tp}, FP {c.fp}, FN {c.fn})",
            va="center",
            color=INK,
            fontsize=8,
        )
    ax.invert_yaxis()
    ax.set_xlim(0, 1.45)  # bars start at zero
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    _style(ax, f"F1 per field ({prompt.replace('_', '-')})", "15 synthetic documents")
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)


def errors_by_prompt(counts: dict[str, dict[str, int]], out: Path) -> None:
    """counts[prompt] = {category: n} for the three categories below."""
    cats = [
        ("trap or duplicate", BLUE),
        ("wrong value (OCR, other)", ORANGE),
        ("missed (FN)", AQUA),
    ]
    prompts = list(counts)
    fig, ax = plt.subplots(figsize=(7, 2.8), dpi=150)
    left = [0] * len(prompts)
    for cat, color in cats:
        vals = [counts[p].get(cat, 0) for p in prompts]
        ax.barh(
            [p.replace("_", "-") for p in prompts],
            vals,
            left=left,
            color=color,
            height=0.5,
            label=cat,
            edgecolor="white",
            linewidth=2,
        )
        left = [a + b for a, b in zip(left, vals, strict=True)]
    for i, total in enumerate(left):
        ax.text(total + 0.15, i, str(total), va="center", color=INK, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("Number of errors (15 documents)", color=INK2, fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="lower right", labelcolor=INK2)
    _style(
        ax,
        "Errors by prompt and type",
        "Traps = old, planned or pre-rest values; "
        "hallucinated (ungrounded) facts: see results.csv",
    )
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)
