# -*- coding: utf-8 -*-
"""Academic figures for the follow-up fast-path acceleration story.

Outputs PNG + SVG into ``payannameh_draft/figures/``:
  * fig_6_12_followup_fastpath_diagram
  * fig_6_13_followup_latency_trend
  * fig_6_14_followup_quality_latency_pareto
  * fig_6_15_followup_paired_before_after
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "testing" / "reports" / "adaptive_rerank_onnx_20261231"
FIG_DIR = ROOT / "payannameh_draft" / "figures"

NAVY = "#1f4e79"
BLUE = "#2e75b6"
LIGHT_BLUE = "#9dc3e6"
PALE_BLUE = "#dbe8f5"
ORANGE = "#c55a11"
AMBER = "#bf9000"
PALE_AMBER = "#fff4d6"
GREEN = "#2e7d32"
PALE_GREEN = "#e8f5e9"
GRAY = "#7f8c8d"
PALE_GRAY = "#eceff1"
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


def style_axes(ax, *, grid_axis="y"):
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


# ── Data ────────────────────────────────────────────────────────────────────
live_fast = load_json(REPORT / "live_fastpath.json")
fast_comp = load_json(REPORT / "fastpath_components.json")
resp_type = load_json(REPORT / "response_time_by_type.json")
ab_final = load_json(REPORT / "followup_fastpath_ab.json")
ab_v1 = load_json(REPORT / "followup_fastpath_ab_v1_aggressive.json")

BASELINE_DEP_MEDIAN = 116.27  # initial live baseline (PyTorch, fixed pool=12)
BASELINE_DEP_LABEL = "خط پایه (PyTorch، pool=۱۲)"
PRE_DEP_LABEL = "adaptive + ONNX/int8"
FINAL_DEP_LABEL = "fast-path follow-up"

dep_pre_rows = [r for r in resp_type if r.get("type") == "followup_dep" and r.get("ok")]
dep_after_rows = [r for r in live_fast if r.get("type") == "followup_dep"]
comp_by_id = {r["id"]: r for r in fast_comp}
assert len(dep_pre_rows) == len(dep_after_rows) == 3

pre_total_median = statistics.median(r["live_total_s"] for r in dep_pre_rows)
after_total_median = statistics.median(r["elapsed_s"] for r in dep_after_rows)


# ── 1. Fast-path architecture diagram ───────────────────────────────────────
def add_box(ax, x, y, w, h, title, subtitle=None, *, face=PALE_BLUE, edge=NAVY,
            title_size=9.5, sub_size=7.8):
    patch = FancyBboxPatch(
        (x - w / 2, y - h / 2), w, h,
        boxstyle="round,pad=0.35,rounding_size=1.4",
        linewidth=1.4, edgecolor=edge, facecolor=face, zorder=2,
    )
    ax.add_patch(patch)
    if subtitle:
        ax.text(x, y + h * 0.16, title, ha="center", va="center",
                fontsize=title_size, fontweight="bold", color=DARK, zorder=3)
        ax.text(x, y - h * 0.22, subtitle, ha="center", va="center",
                fontsize=sub_size, color="#455a64", zorder=3, linespacing=1.35)
    else:
        ax.text(x, y, title, ha="center", va="center",
                fontsize=title_size, fontweight="bold", color=DARK, zorder=3,
                linespacing=1.35)


def add_arrow(ax, p1, p2, *, color="#546e7a", lw=1.5, style="-|>",
              connectionstyle="arc3,rad=0"):
    arrow = FancyArrowPatch(
        p1, p2, arrowstyle=style, mutation_scale=12, linewidth=lw,
        color=color, connectionstyle=connectionstyle, zorder=1,
        shrinkA=2, shrinkB=2,
    )
    ax.add_patch(arrow)


fig, ax = plt.subplots(figsize=(14.2, 8.8))
ax.set_xlim(0, 100)
ax.set_ylim(0, 100)
ax.axis("off")

add_box(ax, 50, 94, 34, 7.5,
        "پرسش ادامه‌دار کاربر",
        "به‌همراه تاریخچهٔ کوتاه‌مدت گفت‌وگو",
        face=PALE_GRAY, edge=GRAY, title_size=11)
add_arrow(ax, (50, 90.2), (50, 86.8))

# decision diamond
diamond = patches.Polygon(
    [(50, 86), (63, 79.5), (50, 73), (37, 79.5)],
    closed=True, facecolor=PALE_AMBER, edgecolor=AMBER, linewidth=1.5, zorder=2,
)
ax.add_patch(diamond)
ax.text(50, 81.2, "تشخیص قطعی", ha="center", va="center", fontsize=10, fontweight="bold")
ax.text(50, 77.9, "نوع پرسش (بدون LLM)", ha="center", va="center", fontsize=8.1, color="#5d4037")

# branch headers
add_box(ax, 15, 63, 26, 7.2, "خودکفا", "self_contained",
        face=PALE_BLUE, edge=BLUE, title_size=10, sub_size=7.6)
add_box(ax, 50, 63, 27, 7.2, "وابسته و کوتاه / ضمیرمحور", "elliptical follow-up",
        face=PALE_GREEN, edge=GREEN, title_size=9.6, sub_size=7.6)
add_box(ax, 85, 63, 26, 7.2, "وابسته با موضوع صریح", "informative follow-up",
        face=PALE_BLUE, edge=BLUE, title_size=10, sub_size=7.6)

add_arrow(ax, (45, 74.5), (20, 66.8), connectionstyle="arc3,rad=0.05")
add_arrow(ax, (50, 73), (50, 66.8))
add_arrow(ax, (55, 74.5), (80, 66.8), connectionstyle="arc3,rad=-0.05")

# left path
add_box(ax, 15, 44, 26, 10.5,
        "یک بازوی جستجو + یک کوئری rerank",
        "کوئری خام | ۹ کاندید | بدون condensation",
        face="white", edge=BLUE)
add_arrow(ax, (15, 59.2), (15, 49.5))

# middle (fast path)
add_box(ax, 50, 52.5, 27, 7.5,
        "فشرده‌سازی پرسش (LLM)",
        "بازنویسی مستقل پرسش با تکیه بر تاریخچه",
        face="white", edge=GREEN)
add_box(ax, 50, 34, 27, 11.5,
        "یک بازوی جستجو با کوئری condensed",
        "یک کوئری rerank | ۹ کاندید\nبدون جستجوی بازوی خام",
        face=PALE_GREEN, edge=GREEN, title_size=9.4)
add_arrow(ax, (50, 59.2), (50, 56.4))
add_arrow(ax, (50, 48.6), (50, 40.0))

# right path (overlap + dual arm)
add_box(ax, 85, 52.5, 27, 7.5,
        "فشرده‌سازی ∥ جستجوی بازوی خام",
        "هم‌پوشانی فراخوانی LLM با بازیابی",
        face="white", edge=BLUE)
add_box(ax, 85, 34, 27, 11.5,
        "dual-arm با ۲ کوئری anchored",
        "۸+۸ کاندید (حداکثر ۱۶) | دو کوئری rerank\nS = 0.6·σ(raw) + 0.4·σ(condensed)",
        face=PALE_BLUE, edge=BLUE, title_size=9.4, sub_size=7.4)
add_arrow(ax, (85, 59.2), (85, 56.4))
add_arrow(ax, (85, 48.6), (85, 40.0))

# convergence to final stages
add_box(ax, 50, 13.5, 72, 9.5,
        "بازرتبه‌بندی node-aware با ONNX/int8",
        "سپس انتخاب شواهد و تولید پاسخ | max_length=512 | batch=2 | ۴ هستهٔ CPU | مدل SaforA XLM-R-Large",
        face=PALE_GRAY, edge=GRAY, title_size=9.6, sub_size=7.8)
add_arrow(ax, (15, 38.5), (28, 18.8), connectionstyle="arc3,rad=0.08")
add_arrow(ax, (50, 27.8), (50, 18.8))
add_arrow(ax, (85, 38.5), (72, 18.8), connectionstyle="arc3,rad=-0.08")

ax.text(
    50, 3.2,
    "ارزیابی کامل روی ۳۱ سناریوی مثبت چندنوبتی: doc_hit@4 از ۸۰٫۶۵٪ به ۸۳٫۸۷٪، strict@4 بدون تغییر، "
    "و میانگین زمان بازیابی از ۱۳٫۰۵s به ۱۰٫۳۸s؛\n"
    "بدون افت کیفیت (۳۰ سناریو ثابت یا بهتر، ۱ سناریو بهبود یافته)؛ فلگ‌ها قابل rollback هستند.",
    ha="center", va="center", fontsize=8.4, color="#37474f",
    bbox=dict(boxstyle="round,pad=0.55", facecolor="#f7fafc", edgecolor="#cfd8dc"),
)
fig.suptitle("معماری fast-path برای پرسش‌های ادامه‌دار وابسته", fontsize=13.5, y=0.99)
save(fig, "fig_6_12_followup_fastpath_diagram")


# ── 2. Optimization-stage trend + retrieval component decomposition (n=31) ───
base_rows = ab_final["baseline"]["rows"]
final_rows = ab_final["fastpath2"]["rows"]
base_sum = ab_final["baseline"]["summary"]
final_sum = ab_final["fastpath2"]["summary"]
agg_sum = ab_v1["fastpath"]["summary"]

base_total_mean = statistics.mean(float(r["elapsed_s"]) for r in base_rows)
final_total_mean = statistics.mean(float(r["elapsed_s"]) for r in final_rows)
base_rr_mean = statistics.mean((r.get("rerank_ms") or 0) / 1000.0 for r in base_rows)
final_rr_mean = statistics.mean((r.get("rerank_ms") or 0) / 1000.0 for r in final_rows)
base_other_mean = statistics.mean(
    max(0.0, float(r["elapsed_s"]) - (r.get("rerank_ms") or 0) / 1000.0) for r in base_rows
)
final_other_mean = statistics.mean(
    max(0.0, float(r["elapsed_s"]) - (r.get("rerank_ms") or 0) / 1000.0) for r in final_rows
)

fig, axes = plt.subplots(1, 2, figsize=(13.4, 5.6), gridspec_kw={"width_ratios": [1.05, 1]})
ax = axes[0]
stages = [
    "خط پایه (dual-arm)",
    "fast-path تهاجمی (ردشده)",
    "fast-path نهایی (انتخابی)",
]
means = [base_sum["mean_elapsed_s"], agg_sum["mean_elapsed_s"], final_sum["mean_elapsed_s"]]
doc_hits = [base_sum["doc_hit"] * 100, agg_sum["doc_hit"] * 100, final_sum["doc_hit"] * 100]
colors = [GRAY, "#f2c6a0", GREEN]
y = np.arange(3)
bars = ax.barh(y, means, height=0.50, color=colors, edgecolor="white", zorder=3)
for i, (bar, val, doc) in enumerate(zip(bars, means, doc_hits)):
    ax.text(val + 0.25, bar.get_y() + bar.get_height() / 2,
            f"{val:.2f}s  |  doc_hit {doc:.2f}٪", va="center", fontsize=8.8,
            color=DARK, fontweight="bold")
ax.set_yticks(y)
ax.set_yticklabels(stages, fontsize=9)
ax.invert_yaxis()
ax.set_xlim(0, 22.0)
ax.set_xlabel("میانگین زمان بازیابی (ثانیه، n=۳۱ سناریو)")
ax.set_title("روند تکامل طراحی fast-path", fontsize=11, pad=10)
style_axes(ax, grid_axis="x")
ax.annotate("", xy=(final_sum["mean_elapsed_s"], 2), xytext=(base_sum["mean_elapsed_s"], 0),
            arrowprops=dict(arrowstyle="->", color=GREEN, lw=1.2, ls="--", alpha=0.6,
                            connectionstyle="arc3,rad=-0.18"))
ax.text(0.97, 0.06, "انتخاب نهایی: سریع‌تر و دقیق‌تر از خط پایه",
        transform=ax.transAxes, ha="right", va="bottom", fontsize=8.3, color=GREEN,
        bbox=dict(boxstyle="round,pad=0.32", facecolor=PALE_GREEN, edgecolor="#a5d6a7"))

ax = axes[1]
components = [
    ("rerank (ONNX/int8)", [base_rr_mean, final_rr_mean], ORANGE),
    ("جستجو / فشرده‌سازی / سرباره", [base_other_mean, final_other_mean], LIGHT_BLUE),
]
labels = ["خط پایه (dual-arm)", "fast-path نهایی"]
y2 = np.arange(2)
left = np.zeros(2)
for name, vals, color in components:
    vals = np.asarray(vals)
    ax.barh(y2, vals, left=left, height=0.46, color=color, edgecolor="white",
            label=name, zorder=3)
    for i, (val, start) in enumerate(zip(vals, left)):
        if val >= 0.9:
            ax.text(start + val / 2, y2[i], f"{val:.2f}", ha="center", va="center",
                    fontsize=8, color="white" if color == ORANGE else DARK)
    left = left + vals
for i, total in enumerate([base_total_mean, final_total_mean]):
    ax.text(left[i] + 0.25, y2[i], f"میانگین کل: {total:.2f}s", va="center",
            fontsize=8.8, color=DARK)
ax.set_yticks(y2)
ax.set_yticklabels(labels, fontsize=9)
ax.invert_yaxis()
ax.set_xlim(0, max(left) * 1.33)
ax.set_xlabel("میانگین زمان بازیابی (ثانیه)")
ax.set_title("تفکیک سهم rerank و سایر مراحل بازیابی (n=۳۱)", fontsize=11, pad=10)
style_axes(ax, grid_axis="x")
handles, labels_ = ax.get_legend_handles_labels()
fig.legend(handles, labels_, loc="lower center", bbox_to_anchor=(0.5, -0.02),
           ncol=2, frameon=False, fontsize=8.2)
fig.suptitle("اثر زنجیرهٔ بهینه‌سازی بر زمان بازیابی پرسش‌های چندنوبتی", fontsize=12.5, y=1.02)
fig.text(0.5, -0.12,
         "همهٔ نتایج از A/B کامل روی ۳۱ سناریوی مثبت مجموعهٔ چندنوبتی استخراج شده‌اند (نه نمونهٔ موردی)؛ "
         "زمان‌ها شامل فشرده‌سازی پرسش و بازیابی است و تولید پاسخ در هر دو حالت یکسان است.",
         ha="center", fontsize=8, color="#555555")
save(fig, "fig_6_13_followup_latency_trend")


# ── 3. Quality–latency Pareto (31 multi-turn scenarios) ─────────────────────
base_sum = ab_final["baseline"]["summary"]
final_sum = ab_final["fastpath2"]["summary"]
agg_sum = ab_v1["fastpath"]["summary"]
points = [
    ("خط پایه (dual-arm)", base_sum, GRAY, "o"),
    ("fast-path تهاجمی (ردشده)", agg_sum, ORANGE, "^"),
    ("fast-path نهایی (انتخابی)", final_sum, GREEN, "*"),
]
fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.9))
for ax, metric_key, metric_label, title in [
    (axes[0], "doc_hit", "doc_hit@4 (%)", "پوشش سند (doc_hit@4)"),
    (axes[1], "alias", "alias@4 (%)", "پوشش گره با تطبیق alias@4"),
]:
    for name, summ, color, marker in points:
        x = summ["mean_elapsed_s"]
        y = summ[metric_key] * 100
        size = 190 if marker == "*" else 110
        ax.scatter(x, y, s=size, color=color, marker=marker, edgecolor="white",
                   linewidth=1.2, zorder=4)
        dy = 0.55 if metric_key == "doc_hit" else -0.9
        if name.startswith("fast-path نهایی"):
            dy = 0.55
        ax.annotate(
            f"{name}\n({x:.2f}s، {y:.2f}٪)",
            (x, y), xytext=(10, 8 if dy > 0 else -26),
            textcoords="offset points", fontsize=7.8, color=DARK,
        )
    # direction arrow baseline -> final
    ax.annotate(
        "", xy=(final_sum["mean_elapsed_s"], final_sum[metric_key] * 100),
        xytext=(base_sum["mean_elapsed_s"], base_sum[metric_key] * 100),
        arrowprops=dict(arrowstyle="->", color=GREEN, lw=1.4, linestyle="--", alpha=0.8),
    )
    ax.set_xlabel("میانگین زمان بازیابی (ثانیه) — کمتر بهتر")
    ax.set_ylabel(metric_label)
    ax.set_title(title, fontsize=11, pad=10)
    ax.set_xlim(6.2, 14.4)
    if metric_key == "doc_hit":
        ax.set_ylim(76, 86.5)
    else:
        ax.set_ylim(56, 64)
    style_axes(ax, grid_axis="both")
    ax.text(0.98, 0.04, "بهتر: بالا-چپ", transform=ax.transAxes, ha="right",
            va="bottom", fontsize=8, color="#607d8b")

fig.suptitle("مرز کیفیت–زمان در ۳۱ سناریوی چندنوبتی (معیار انتخاب fast-path)", fontsize=12.5, y=1.02)
fig.text(0.5, -0.05,
         "نقطهٔ نهایی نسبت به خط پایه هم سریع‌تر (۱۳٫۰۵s → ۱۰٫۳۸s) و هم دقیق‌تر (doc_hit ۸۰٫۶۵٪ → ۸۳٫۸۷٪) است؛ "
         "نسخهٔ تهاجمی به‌دلیل افت doc_hit رد شد.",
         ha="center", fontsize=8.2, color="#555555")
save(fig, "fig_6_14_followup_quality_latency_pareto")


# ── 4. Paired before/after across ALL 31 multi-turn scenarios ───────────────
base_by_id = {r["id"]: r for r in ab_final["baseline"]["rows"]}
final_by_id = {r["id"]: r for r in ab_final["fastpath2"]["rows"]}
paired_ids = [rid for rid in base_by_id if rid in final_by_id]
before_scores = np.array([float(base_by_id[i]["elapsed_s"]) for i in paired_ids])
after_scores = np.array([float(final_by_id[i]["elapsed_s"]) for i in paired_ids])
deltas = before_scores - after_scores
rng = np.random.default_rng(42)
boot_means = [
    float(np.mean(rng.choice(deltas, size=len(deltas), replace=True)))
    for _ in range(4000)
]
ci_low, ci_high = np.percentile(boot_means, [2.5, 97.5])
n_improved = int(np.sum(deltas > 0.05))
n_worse = int(np.sum(deltas < -0.05))
n_same = len(deltas) - n_improved - n_worse

fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.1), gridspec_kw={"width_ratios": [1, 1.15]})
ax = axes[0]
positions = [0, 1]
box = ax.boxplot([before_scores, after_scores], positions=positions, widths=0.46,
                 patch_artist=True, showfliers=False,
                 medianprops=dict(color=DARK, linewidth=1.8),
                 whiskerprops=dict(color="#607d8b"), capprops=dict(color="#607d8b"))
for patch, color in zip(box["boxes"], [GRAY, GREEN]):
    patch.set_facecolor(color)
    patch.set_alpha(0.28)
    patch.set_edgecolor(color)
rng_x = np.random.default_rng(7)
for i, (b, a) in enumerate(zip(before_scores, after_scores)):
    jitter = rng_x.uniform(-0.08, 0.08, 2)
    ax.plot([0 + jitter[0], 1 + jitter[1]], [b, a], color="#b0bec5", linewidth=0.45, alpha=0.55, zorder=1)
    ax.scatter(0 + jitter[0], b, s=16, color=GRAY, alpha=0.65, edgecolor="none", zorder=3)
    ax.scatter(1 + jitter[1], a, s=16, color=GREEN, alpha=0.65, edgecolor="none", zorder=3)
ax.set_xticks(positions)
ax.set_xticklabels(["خط پایه (dual-arm)", "fast-path نهایی"], fontsize=9)
ax.set_ylabel("زمان بازیابی هر سناریو (ثانیه)")
ax.set_title(f"توزیع زوجی زمان بازیابی (n={len(paired_ids)})", fontsize=11, pad=10)
ylim_top = max(before_scores) * 1.26
ax.text(0, ylim_top * 0.90,
        f"میانه {np.median(before_scores):.2f}s\nمیانگین {np.mean(before_scores):.2f}s",
        ha="center", fontsize=8, color="#455a64",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="none", alpha=0.8))
ax.text(1, ylim_top * 0.90,
        f"میانه {np.median(after_scores):.2f}s\nمیانگین {np.mean(after_scores):.2f}s",
        ha="center", fontsize=8, color="#1b5e20",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="none", alpha=0.8))
ax.set_ylim(0, ylim_top)
style_axes(ax, grid_axis="y")

ax = axes[1]
cat_order = ["coreference", "topic_pivot", "cumulative", "comparative"]
cat_labels = {
    "coreference": "ارجاع / ضمیر",
    "topic_pivot": "چرخش موضوع",
    "cumulative": "تجمعی",
    "comparative": "مقایسه‌ای",
}
cat_before, cat_after, cat_n = [], [], []
for cat in cat_order:
    ids = [i for i in paired_ids if base_by_id[i]["category"] == cat]
    cat_before.append(float(np.mean([base_by_id[i]["elapsed_s"] for i in ids])) if ids else 0.0)
    cat_after.append(float(np.mean([final_by_id[i]["elapsed_s"] for i in ids])) if ids else 0.0)
    cat_n.append(len(ids))
x = np.arange(len(cat_order))
width = 0.34
bars1 = ax.bar(x - width / 2, cat_before, width=width, color=GRAY, edgecolor="white", label="خط پایه")
bars2 = ax.bar(x + width / 2, cat_after, width=width, color=GREEN, edgecolor="white", label="fast-path نهایی")
for bars, vals in ((bars1, cat_before), (bars2, cat_after)):
    for bar, val in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.25,
                f"{val:.1f}", ha="center", fontsize=7.8, color=DARK)
ax.set_xticks(x)
ax.set_xticklabels([f"{cat_labels[c]}\n(n={n})" for c, n in zip(cat_order, cat_n)], fontsize=8.5)
ax.set_ylabel("میانگین زمان بازیابی (ثانیه)")
ax.set_title("به تفکیک دستهٔ سناریو", fontsize=11, pad=10)
ax.set_ylim(0, max(cat_before) * 1.22)
style_axes(ax, grid_axis="y")
ax.legend(loc="upper right", frameon=False, fontsize=8)

fig.suptitle("مقایسهٔ جفت‌شدهٔ زمان بازیابی در ۳۱ سناریوی چندنوبتی: قبل و بعد از fast-path", fontsize=12.2, y=1.02)
fig.text(
    0.5, -0.07,
    f"کاهش میانگین: {np.mean(deltas):.2f}s (بازهٔ اطمینان ۹۵٪ بوت‌استرپ: {ci_low:.2f}–{ci_high:.2f}s)؛ "
    f"کاهش میانه: {np.median(deltas):.2f}s؛ {n_improved} سناریو بهتر، {n_same} بدون تغییر، {n_worse} بدتر.\n"
    "زمان‌ها زمان بازیابی (شامل فشرده‌سازی پرسش) هستند؛ تولید پاسخ در هر دو حالت یکسان است.",
    ha="center", fontsize=8, color="#555555",
)
save(fig, "fig_6_15_followup_paired_before_after")
print("done")
