# -*- coding: utf-8 -*-
"""Response-time charts by question type for the adaptive+ONNX deployment.

Data sources:
  * ``response_time_by_type.json`` — live HTTP totals + direct retrieval and
    rerank timings measured on the server for representative questions of
    each type (3 samples per type).
  * ``onnx_scores.jsonl`` + the frozen B1 gold file — per-question ONNX
    ``/rerank`` duration for all 147 positives, grouped by question category
    and adaptive complexity.

Run from the repository root:
    python testing/generate_response_time_figures.py
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "testing" / "reports" / "adaptive_rerank_onnx_20261231"
GOLD = ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209" / "b1_production_167_reviewed.jsonl"
FIG_DIR = ROOT / "payannameh_draft" / "figures"

NAVY = "#1f4e79"
BLUE = "#2e75b6"
LIGHT_BLUE = "#9dc3e6"
ORANGE = "#c55a11"
GOLD_C = "#bf9000"
GREEN = "#2e7d32"
GRAY = "#7f8c8d"
DARK = "#263238"
GRID = "#d9e1e8"

plt.rcParams.update(
    {
        "font.family": ["Tahoma", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "axes.edgecolor": "#9aa7b2",
        "axes.labelcolor": DARK,
        "text.color": DARK,
        "xtick.color": DARK,
        "ytick.color": DARK,
    }
)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def style_axes(ax, *, grid_axis="x"):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8, alpha=0.9)
    ax.set_axisbelow(True)


def save(fig, name: str):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_DIR / f"{name}.png", dpi=220, bbox_inches="tight")
    fig.savefig(FIG_DIR / f"{name}.svg", bbox_inches="tight")
    plt.close(fig)
    print("wrote", FIG_DIR / f"{name}.png")


TYPE_ORDER = [
    "simple",
    "factual",
    "numeric",
    "conditional",
    "multi_hop",
    "table",
    "followup_self",
    "followup_dep",
]
TYPE_LABELS = {
    "simple": "ساده (adaptive)",
    "factual": "واقعیت‌محور (factual)",
    "numeric": "عددی (numeric)",
    "conditional": "شرطی (conditional)",
    "multi_hop": "چندمرحله‌ای (multi-hop)",
    "table": "جدولی (table-20)",
    "followup_self": "ادامه‌دار خودکفا",
    "followup_dep": "ادامه‌دار وابسته",
}
TYPE_COLORS = {
    "simple": BLUE,
    "factual": "#4472c4",
    "numeric": GOLD_C,
    "conditional": "#8064a2",
    "multi_hop": "#c55a11",
    "table": "#2f9e9e",
    "followup_self": GREEN,
    "followup_dep": NAVY,
}


def main() -> int:
    results = load_json(REPORT / "response_time_by_type.json")
    ok = [r for r in results if r.get("ok") and r.get("live_total_s") is not None]
    by_type = {t: [r for r in ok if r.get("type") == t] for t in TYPE_ORDER}
    present = [t for t in TYPE_ORDER if by_type[t]]

    # ── 1. Live total response time by question type ────────────────────────
    fig, ax = plt.subplots(figsize=(10.6, 5.8))
    y_positions = np.arange(len(present))
    for pos, t in enumerate(present):
        rows = by_type[t]
        vals = [r["live_total_s"] for r in rows]
        med = statistics.median(vals)
        lo, hi = min(vals), max(vals)
        color = TYPE_COLORS[t]
        ax.barh(pos, med, height=0.55, color=color, edgecolor="white", alpha=0.92, zorder=2)
        ax.errorbar(
            med, pos,
            xerr=[[max(0.0, med - lo)], [max(0.0, hi - med)]],
            fmt="none", ecolor=DARK, elinewidth=1.3, capsize=4, zorder=3,
        )
        jitter = np.linspace(-0.13, 0.13, len(vals)) if len(vals) > 1 else np.array([0.0])
        ax.scatter(vals, np.full(len(vals), pos) + jitter, s=42, color="white",
                   edgecolor=DARK, linewidth=1.1, zorder=4)
        ax.text(hi + 0.35, pos, f"میانه {med:.1f}s  (n={len(vals)})", va="center",
                fontsize=8.7, color=DARK)
    ax.set_yticks(y_positions)
    ax.set_yticklabels([TYPE_LABELS[t] for t in present], fontsize=10)
    ax.invert_yaxis()
    ax.set_xlabel("زمان پاسخ زنده از ارسال درخواست تا دریافت پاسخ کامل (ثانیه)")
    ax.set_title("زمان پاسخ‌دهی زنده به تفکیک نوع سوال", fontsize=12.5, pad=10)
    ax.set_xlim(0, max(max(r["live_total_s"] for r in by_type[t]) for t in present) * 1.28)
    style_axes(ax, grid_axis="x")
    fig.text(0.5, -0.04, "میله‌ها میانهٔ ۳ پرسش نمونه از هر نوع؛ خطوط بازهٔ کمینه–بیشینه و نقاط، اجراهای فردی هستند.",
             ha="center", fontsize=8.5, color="#555555")
    save(fig, "fig_6_9_response_time_by_question_type")

    # ── 2. Response-time component breakdown by type ────────────────────────
    fig, ax = plt.subplots(figsize=(10.6, 5.8))
    rerank_med, other_med, gen_med, live_med = [], [], [], []
    for t in present:
        rows = by_type[t]
        rerank_vals, other_vals, gen_vals = [], [], []
        for r in rows:
            rr = (r.get("rerank_ms") or 0.0) / 1000.0
            ret = float(r.get("retrieval_s") or 0.0)
            live = float(r.get("live_total_s") or 0.0)
            rerank_vals.append(min(rr, ret))
            other_vals.append(max(0.0, ret - rr))
            gen_vals.append(max(0.0, live - ret))
        rerank_med.append(statistics.median(rerank_vals))
        other_med.append(statistics.median(other_vals))
        gen_med.append(statistics.median(gen_vals))
        live_med.append(statistics.median([r["live_total_s"] for r in rows]))
    y = np.arange(len(present))
    left = np.zeros(len(present))
    for vals, color, label in [
        (rerank_med, ORANGE, "rerank (ONNX/int8)"),
        (other_med, LIGHT_BLUE, "جستجو/فشرده‌سازی پرسش"),
        (gen_med, GREEN, "تولید پاسخ (LLM و شبکه)"),
    ]:
        bars = ax.barh(y, vals, left=left, height=0.58, color=color, edgecolor="white", label=label, zorder=2)
        for i, (val, start) in enumerate(zip(vals, left)):
            if val >= 0.8:
                ax.text(start + val / 2, y[i], f"{val:.1f}", ha="center", va="center",
                        fontsize=7.8, color="white" if color in (ORANGE, GREEN) else DARK)
        left = left + np.asarray(vals)
    for i, total in enumerate(live_med):
        ax.text(left[i] + 0.35, y[i], f"کل: {total:.1f}s", va="center", fontsize=8.7, color=DARK)
    ax.set_yticks(y)
    ax.set_yticklabels([TYPE_LABELS[t] for t in present], fontsize=10)
    ax.invert_yaxis()
    ax.set_xlabel("زمان (ثانیه)")
    ax.set_title("ترکیب زمان پاسخ: rerank، سایر مراحل بازیابی و تولید پاسخ", fontsize=12.5, pad=10)
    ax.set_xlim(0, max(left) * 1.25)
    style_axes(ax, grid_axis="x")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=3, frameon=False, fontsize=8.5)
    fig.text(0.5, -0.22, "مقادیر میانهٔ نمونه‌ها؛ «سایر بازیابی» = زمان کل بازیابی منهای rerank؛ «تولید پاسخ» = زمان زنده منهای زمان بازیابی (تقریبی).",
             ha="center", fontsize=8.3, color="#555555")
    save(fig, "fig_6_10_response_time_components")

    # ── 3. ONNX /rerank duration on all 147 B1 positives by type ────────────
    gold = {r["id"]: r for r in load_jsonl(GOLD)}
    onnx_rows = [r for r in load_jsonl(REPORT / "onnx_scores.jsonl") if r.get("ok")]
    cat_values, cat_labels = [], []
    cat_map = [
        ("factual", "واقعیت‌محور\n(factual)"),
        ("numeric_non_table", "عددی\n(numeric)"),
        ("multi_hop", "چندمرحله‌ای\n(multi-hop)"),
        ("conditional", "شرطی\n(conditional)"),
        ("table_20", "جدولی\n(table-20)"),
    ]
    by_cat = {k: [] for k, _ in cat_map}
    for row in onnx_rows:
        rec = gold.get(row["id"], {})
        if not rec:
            continue
        if rec.get("table_based"):
            by_cat["table_20"].append(row["elapsed_s"])
        else:
            cat = str(rec.get("category") or "")
            cat_key = "numeric_non_table" if cat == "numeric" else cat
            if cat_key in by_cat:
                by_cat[cat_key].append(row["elapsed_s"])

    # complexity groups from query_router on the same rows
    sys.path.insert(0, str(ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"))
    from services import query_router  # noqa: E402
    by_complexity = {"simple": [], "normal": [], "complex": []}
    for row in onnx_rows:
        rec = gold.get(row["id"], {})
        if not rec:
            continue
        dec = query_router.classify_rerank_complexity(rec["question"], [])
        by_complexity.setdefault(dec.complexity, []).append(row["elapsed_s"])

    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.2), gridspec_kw={"width_ratios": [1.45, 1]})
    ax = axes[0]
    cats = [k for k, _ in cat_map if by_cat[k]]
    positions = np.arange(len(cats))
    box_data = [by_cat[k] for k in cats]
    bp = ax.boxplot(box_data, positions=positions, widths=0.52, patch_artist=True,
                    showfliers=False, medianprops=dict(color=DARK, linewidth=1.8),
                    whiskerprops=dict(color="#607d8b"), capprops=dict(color="#607d8b"))
    cat_colors = [BLUE, GOLD_C, ORANGE, "#8064a2", "#2f9e9e"]
    for patch, color in zip(bp["boxes"], cat_colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.35)
        patch.set_edgecolor(color)
    for pos, vals in zip(positions, box_data):
        jitter = np.linspace(-0.16, 0.16, len(vals)) if len(vals) > 1 else [0.0]
        ax.scatter(np.full(len(vals), pos) + jitter, vals, s=14, color=cat_colors[pos],
                   alpha=0.45, edgecolor="none", zorder=3)
        med = statistics.median(vals)
        ax.text(pos, max(vals) + 0.35, f"میانه {med:.1f}s\nn={len(vals)}", ha="center",
                va="bottom", fontsize=8, color=DARK)
    ax.set_xticks(positions)
    ax.set_xticklabels([label for k, label in cat_map if by_cat[k]], fontsize=9)
    ax.set_ylabel("زمان اجرای /rerank با ONNX/int8 (ثانیه)")
    ax.set_title("به تفکیک دستهٔ سوال B1", fontsize=11, pad=10)
    ax.set_ylim(0, max(max(v) for v in box_data) * 1.27)
    style_axes(ax, grid_axis="y")

    ax = axes[1]
    cx = ["simple", "normal", "complex"]
    clabels = ["ساده\n(۸ کاندید)", "معمولی\n(۱۲ کاندید)", "پیچیده\n(۲۰ کاندید)"]
    cvals = [by_complexity.get(k, []) for k in cx]
    cpos = np.arange(len(cx))
    bp2 = ax.boxplot(cvals, positions=cpos, widths=0.48, patch_artist=True,
                     showfliers=False, medianprops=dict(color=DARK, linewidth=1.8),
                     whiskerprops=dict(color="#607d8b"), capprops=dict(color="#607d8b"))
    for patch, color in zip(
        bp2["boxes"], [BLUE, GOLD_C, ORANGE]
    ):
        patch.set_facecolor(color)
        patch.set_alpha(0.35)
        patch.set_edgecolor(color)
    for pos, vals in zip(cpos, cvals):
        jitter = np.linspace(-0.15, 0.15, len(vals)) if len(vals) > 1 else [0.0]
        ax.scatter(np.full(len(vals), pos) + jitter, vals, s=14,
                   color=[BLUE, GOLD_C, ORANGE][pos], alpha=0.45, edgecolor="none", zorder=3)
        med = statistics.median(vals)
        ax.text(pos, max(vals) + 0.35, f"میانه {med:.1f}s\nn={len(vals)}", ha="center",
                va="bottom", fontsize=8, color=DARK)
    ax.set_xticks(cpos)
    ax.set_xticklabels(clabels, fontsize=9)
    ax.set_title("به تفکیک پیچیدگی تطبیقی", fontsize=11, pad=10)
    ax.set_ylim(0, max(max(v) for v in cvals if v) * 1.27)
    style_axes(ax, grid_axis="y")

    fig.suptitle("توزیع زمان rerank (ONNX/int8) روی ۱۴۷ پرسش مثبت B1", fontsize=12.5, y=1.02)
    fig.text(0.5, -0.05, "نمودار جعبه‌ای: خط میانی = میانه، جعبه = چارک‌ها، نقاط = اجرای فردی؛ زمان‌ها از جمع‌آوری امتیاز ONNX روی همان استخر تطبیقی است.",
             ha="center", fontsize=8.3, color="#555555")
    save(fig, "fig_6_11_rerank_time_by_type")
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
