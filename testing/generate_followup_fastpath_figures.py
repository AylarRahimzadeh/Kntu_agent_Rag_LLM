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
    "نتیجه بر ۳۱ سناریوی مثبت چندنوبتی: doc_hit@4 از ۸۰٫۶۵٪ به ۸۳٫۸۷٪ و میانگین زمان بازیابی از ۱۳٫۰۵s به ۱۰٫۳۸s؛\n"
    "میانهٔ زمان پاسخ زندهٔ ادامه‌دار وابسته از ۲۱٫۹۸s به ۸٫۱۴s کاهش یافت.",
    ha="center", va="center", fontsize=8.4, color="#37474f",
    bbox=dict(boxstyle="round,pad=0.55", facecolor="#f7fafc", edgecolor="#cfd8dc"),
)
fig.suptitle("معماری fast-path برای پرسش‌های ادامه‌دار وابسته", fontsize=13.5, y=0.99)
save(fig, "fig_6_12_followup_fastpath_diagram")


# ── 2. Optimization-stage trend + component decomposition ────────────────────
# pre-fastpath component means (dependent follow-ups)
pre_total_mean = statistics.mean(r["live_total_s"] for r in dep_pre_rows)
pre_ret_mean = statistics.mean(r["retrieval_s"] for r in dep_pre_rows)
pre_rr_mean = statistics.mean((r.get("rerank_ms") or 0) / 1000.0 for r in dep_pre_rows)
pre_other_mean = max(0.0, pre_ret_mean - pre_rr_mean)
pre_gen_mean = statistics.mean(
    max(0.0, float(r["live_total_s"]) - float(r["retrieval_s"])) for r in dep_pre_rows
)
# after fast-path component means (paired live totals + direct retrieval components)
after_live_by_id = {r["id"]: float(r["elapsed_s"]) for r in dep_after_rows}
after_total_mean = statistics.mean(after_live_by_id.values())
after_ret_mean = statistics.mean(float(r["retrieval_s"]) for r in fast_comp)
after_rr_mean = statistics.mean(float(r.get("rerank_ms") or 0) / 1000.0 for r in fast_comp)
after_other_mean = max(0.0, after_ret_mean - after_rr_mean)
after_gen_mean = statistics.mean(
    max(0.0, after_live_by_id[r["id"]] - float(r["retrieval_s"])) for r in fast_comp
)

fig, axes = plt.subplots(1, 2, figsize=(13.4, 5.6), gridspec_kw={"width_ratios": [1, 1.15]})
ax = axes[0]
stages = [BASELINE_DEP_LABEL, PRE_DEP_LABEL, FINAL_DEP_LABEL]
medians = [BASELINE_DEP_MEDIAN, pre_total_median, after_total_median]
colors = ["#90a4ae", BLUE, GREEN]
y = np.arange(len(stages))
bars = ax.barh(y, medians, height=0.50, color=colors, edgecolor="white", zorder=3)
for bar, val in zip(bars, medians):
    ax.text(val * 1.12, bar.get_y() + bar.get_height() / 2,
            f"{val:.1f}s", va="center", fontsize=9.5, color=DARK, fontweight="bold")
ax.set_yticks(y)
ax.set_yticklabels(stages, fontsize=9)
ax.invert_yaxis()
ax.set_xscale("log")
ax.set_xlim(5, 260)
ax.set_xlabel("میانهٔ زمان پاسخ زنده (ثانیه، مقیاس لگاریتمی)")
ax.set_title("روند کاهش زمان پاسخ ادامه‌دار وابسته", fontsize=11, pad=10)
style_axes(ax, grid_axis="x")
# speedup annotations
ax.text(BASELINE_DEP_MEDIAN * 0.95, 0.55,
        f"×{BASELINE_DEP_MEDIAN / pre_total_median:.1f}", ha="right", va="center",
        fontsize=9, color="#455a64", fontweight="bold")
ax.text(pre_total_median * 0.95, 1.55,
        f"×{pre_total_median / after_total_median:.1f}", ha="right", va="center",
        fontsize=9, color=GREEN, fontweight="bold")
ax.text(0.97, 0.06,
        f"کل: ×{BASELINE_DEP_MEDIAN / after_total_median:.1f}",
        transform=ax.transAxes, ha="right", va="bottom", fontsize=9.5,
        color=GREEN, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.35", facecolor=PALE_GREEN, edgecolor="#a5d6a7"))

ax = axes[1]
components = [
    ("rerank (ONNX/int8)", [pre_rr_mean, after_rr_mean], ORANGE),
    ("جستجو / فشرده‌سازی / سرباره", [pre_other_mean, after_other_mean], LIGHT_BLUE),
    ("تولید پاسخ (LLM و شبکه)", [pre_gen_mean, after_gen_mean], GREEN),
]
labels = ["قبل: adaptive + ONNX", "بعد: + fast-path"]
y2 = np.arange(2)
left = np.zeros(2)
for name, vals, color in components:
    vals = np.asarray(vals)
    bars = ax.barh(y2, vals, left=left, height=0.50, color=color, edgecolor="white",
                   label=name, zorder=3)
    for i, (val, start) in enumerate(zip(vals, left)):
        if val >= 0.9:
            ax.text(start + val / 2, y2[i], f"{val:.1f}", ha="center", va="center",
                    fontsize=8, color="white" if color in (ORANGE, GREEN) else DARK)
    left = left + vals
for i, total in enumerate([pre_total_mean, after_total_mean]):
    ax.text(left[i] + 0.35, y2[i], f"میانگین کل: {total:.1f}s", va="center",
            fontsize=8.8, color=DARK)
ax.set_yticks(y2)
ax.set_yticklabels(labels, fontsize=9)
ax.invert_yaxis()
ax.set_xlim(0, max(left) * 1.30)
ax.set_xlabel("میانگین زمان (ثانیه)")
ax.set_title("تفکیک سهم مراحل (میانگین ۳ سناریو)", fontsize=11, pad=10)
style_axes(ax, grid_axis="x")
handles, labels_ = ax.get_legend_handles_labels()
fig.legend(handles, labels_, loc="lower center", bbox_to_anchor=(0.5, -0.02),
           ncol=3, frameon=False, fontsize=8)
fig.suptitle("اثر زنجیرهٔ بهینه‌سازی بر زمان پاسخ پرسش‌های ادامه‌دار وابسته", fontsize=12.5, y=1.02)
fig.text(0.5, -0.12,
         "خط پایه: اندازه‌گیری زندهٔ اولیه (PyTorch، pool=12)؛ قبل: ۳ سناریوی ادامه‌دار وابسته با adaptive+ONNX؛ "
         "بعد: همان سناریوها با fast-path (کوئری condensed تک‌بازویی و هم‌پوشانی condensation).",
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


# ── 4. Paired before/after for the 3 dependent live scenarios ───────────────
pre_by_id = {r["id"]: r for r in dep_pre_rows}
before_scores = [pre_by_id[r["id"]]["live_total_s"] for r in dep_after_rows]
after_scores = [float(r["elapsed_s"]) for r in dep_after_rows]
names = ["سناریوی ۱\n(مرخصی تحصیلی)", "سناریوی ۲\n(کهاد)", "سناریوی ۳\n(حذف اضطراری)"]
fig, ax = plt.subplots(figsize=(9.8, 4.8))
y = np.arange(len(names))
for i, (b, a) in enumerate(zip(before_scores, after_scores)):
    ax.plot([a, b], [i, i], color="#cfd8dc", linewidth=3.0, zorder=2)
    ax.scatter(b, i, s=90, color=GRAY, edgecolor="white", zorder=4)
    ax.scatter(a, i, s=110, color=GREEN, edgecolor="white", zorder=5)
    ax.text(b + 0.25, i + 0.12, f"{b:.1f}s", fontsize=8.8, color="#455a64", va="bottom")
    ax.text(a - 0.25, i - 0.16, f"{a:.1f}s", fontsize=8.8, color=GREEN, ha="right", va="top", fontweight="bold")
    ax.text((a + b) / 2, i + 0.16, f"×{b / a:.1f}", ha="center", fontsize=8.5, color=DARK)
ax.axvline(pre_total_median, color=GRAY, linestyle=":", linewidth=1.1, alpha=0.8)
ax.axvline(after_total_median, color=GREEN, linestyle=":", linewidth=1.1, alpha=0.8)
ax.text(pre_total_median, -0.48, f"میانه قبل: {pre_total_median:.1f}s",
        ha="center", va="bottom", fontsize=8, color="#546e7a")
ax.text(after_total_median, -0.48, f"میانه بعد: {after_total_median:.1f}s",
        ha="center", va="bottom", fontsize=8, color=GREEN)
ax.set_yticks(y)
ax.set_yticklabels(names, fontsize=9.5)
ax.set_ylim(2.65, -0.85)
ax.set_xlabel("زمان پاسخ زنده (ثانیه)")
ax.set_title("مقایسهٔ جفت‌شدهٔ زمان پاسخ ادامه‌دار وابسته: قبل و بعد از fast-path", fontsize=11.5, pad=10)
ax.set_xlim(0, max(before_scores) * 1.14)
style_axes(ax, grid_axis="x")
fig.text(0.5, -0.09,
         "نقاط خاکستری: adaptive+ONNX پیش از fast-path؛ نقاط سبز: بعد از فعال‌سازی fast-path؛ "
         "اعداد بالای خطوط ضریب تسریع هر سناریو است.",
         ha="center", fontsize=8.2, color="#555555")
save(fig, "fig_6_15_followup_paired_before_after")
print("done")
