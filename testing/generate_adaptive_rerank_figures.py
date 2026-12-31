# -*- coding: utf-8 -*-
"""Generate thesis-ready charts from the adaptive-rerank / ONNX evaluation data.

Outputs PNG (and SVG) figures into ``payannameh_draft/figures/``.
Run from the repository root:
    python testing/generate_adaptive_rerank_figures.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "testing" / "reports" / "adaptive_rerank_onnx_20261231"
FIG_DIR = ROOT / "payannameh_draft" / "figures"
TORCH_SCORES = (
    ROOT
    / "testing"
    / "reports"
    / "phase2_prod_v3_rerank_pathprefix_20261228"
    / "rerank_scores.jsonl"
)

# Palette aligned with the existing thesis diagrams.
NAVY = "#1f4e79"
BLUE = "#2e75b6"
LIGHT_BLUE = "#9dc3e6"
ORANGE = "#c55a11"
GOLD = "#bf9000"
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


def fa(text: str) -> str:
    """Keep Persian text as-is; matplotlib 3.11 renders bidi/Arabic shaping."""
    return str(text)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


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
ab = load_json(REPORT / "ab_summary.json")
live = load_json(REPORT / "live_after.json")
load_data = load_json(REPORT / "load_small.json")
mt = load_json(REPORT / "multiturn_ab12.json")

# ── 1. Retrieval quality A/B: overall + table-20 ─────────────────────────────
METRICS = ["doc@4", "strict@4", "alias@4", "doc@10", "strict@10", "alias@10"]
METRIC_LABELS = ["doc@4", "strict@4", "alias@4", "doc@10", "strict@10", "alias@10"]
MODES = [
    ("fixed", "ثابت (۱۲ کاندید)", GRAY),
    ("adaptive", "تطبیقی (PyTorch)", BLUE),
    ("adaptive_onnx", "تطبیقی + ONNX/int8", GREEN),
]

fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.2))
for ax, group_key, title in [
    (axes[0], "overall", "کل مجموعهٔ B1 (۱۴۷ پرسش مثبت)"),
    (axes[1], "table_20", "زیرمجموعهٔ جدولی table-20 (۲۰ پرسش)"),
]:
    x = np.arange(len(METRICS))
    width = 0.26
    for idx, (mode_key, label, color) in enumerate(MODES):
        vals = [ab[mode_key]["metrics"][group_key][m] for m in METRICS]
        bars = ax.bar(
            x + (idx - 1) * width,
            [v * 100 for v in vals],
            width=width,
            color=color,
            edgecolor="white",
            linewidth=0.6,
            label=fa(label),
            zorder=3,
        )
        for bar, val in zip(bars, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 1.2,
                f"{val * 100:.0f}",
                ha="center",
                va="bottom",
                fontsize=6.5,
                color=DARK,
            )
    ax.set_xticks(x)
    ax.set_xticklabels(METRIC_LABELS, fontsize=9)
    ax.set_ylim(0, 105)
    ax.set_ylabel(fa("درصد پاسخ صحیح (%)"))
    ax.set_title(fa(title), fontsize=11, pad=10)
    style_axes(ax, grid_axis="y")

axes[0].legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, frameon=False, fontsize=9)
fig.suptitle(fa("مقایسهٔ کیفیت بازیابی: ثابت در برابر بودجهٔ تطبیقی و ONNX/int8"), fontsize=13, y=1.02)
fig.text(0.5, -0.07, fa("مجموعهٔ B1 با استخر ثابت ۱۲، تطبیقی ۸/۱۲/۲۰ و همان قاعدهٔ انتخاب آگاه از گره (آلفا ۰٫۰۵، حذف مسیر تکراری)"),
         ha="center", fontsize=8, color="#555555")
save(fig, "fig_6_2_rerank_quality_ab")

# ── 2. Live latency before / after ──────────────────────────────────────────
scenarios = [
    ("single_simple", "تکی ساده", 11.96, live["single_simple"]["elapsed_s"]),
    ("single_complex", "تکی پیچیده/جدولی", 9.30, live["single_complex_table"]["elapsed_s"]),
    ("followup_self", "ادامه‌دار خودکفا", 17.53, live["followup_self_contained"]["elapsed_s"]),
    ("followup_dep", "ادامه‌دار وابسته", 116.27, live["followup_dependent"]["elapsed_s"]),
]
fig, ax = plt.subplots(figsize=(9.6, 4.8))
y = np.arange(len(scenarios))
height = 0.36
before_vals = [s[2] for s in scenarios]
after_vals = [s[3] for s in scenarios]
ax.barh(y + height / 2, before_vals, height=height, color="#b0bec5", edgecolor="white", label=fa("قبل (PyTorch، pool ثابت ۱۲)"))
bars_after = ax.barh(y - height / 2, after_vals, height=height, color=GREEN, edgecolor="white", label=fa("بعد (تطبیقی + ONNX/int8)"))
ax.set_xscale("log")
ax.set_yticks(y)
ax.set_yticklabels([fa(s[1]) for s in scenarios], fontsize=10)
ax.set_xlabel(fa("زمان پاسخ زنده (ثانیه، مقیاس لگاریتمی)"))
ax.set_title(fa("کاهش زمان پاسخ زنده پس از بهینه‌سازی"), fontsize=12, pad=10)
style_axes(ax, grid_axis="x")
for i, (before, after) in enumerate(zip(before_vals, after_vals)):
    ax.text(before * 1.08, i + height / 2, f"{before:.1f}s", va="center", fontsize=8.5, color="#455a64")
    speed = before / after if after else 0
    ax.text(after * 1.12, i - height / 2, f"{after:.1f}s  (×{speed:.1f})", va="center", fontsize=8.5, color="#1b5e20", fontweight="bold")
ax.set_xlim(3, 220)
ax.legend(loc="lower right", frameon=False, fontsize=8.5)
fig.text(0.5, -0.04, fa("اندازه‌گیری زنده روی دامنه؛ بازهٔ اجراهای تکراری ادامه‌دار وابسته ۱۶٫۷ تا ۲۱٫۲ ثانیه و خودکفا ۵٫۲ تا ۶٫۲ ثانیه بود"),
         ha="center", fontsize=8, color="#555555")
save(fig, "fig_6_3_latency_before_after")

# ── 3. ONNX rerank speedup endpoint ─────────────────────────────────────────
pairs = ["۱۲ جفت\n(۱×۱۲)", "۲۴ جفت\n(۱×۲۴)", "۳۲ جفت\n(۲×۱۶)", "۴۸ جفت\n(۲×۲۴)"]
torch_t = [4.94, 24.59, 18.08, 50.03]
onnx_t = [0.90, 4.57, 3.92, 9.16]
fig, ax = plt.subplots(figsize=(9.6, 4.8))
x = np.arange(len(pairs))
width = 0.34
b1 = ax.bar(x - width / 2, torch_t, width=width, color="#90a4ae", edgecolor="white", label=fa("PyTorch (قبل)"))
b2 = ax.bar(x + width / 2, onnx_t, width=width, color=ORANGE, edgecolor="white", label=fa("ONNX/int8 (بعد)"))
for i, (t, o) in enumerate(zip(torch_t, onnx_t)):
    ax.text(i - width / 2, t + 0.8, f"{t:.1f}s", ha="center", fontsize=8.5, color="#37474f")
    ax.text(i + width / 2, o + 0.8, f"{o:.1f}s", ha="center", fontsize=8.5, color="#7f3f00")
    ax.text(i, max(t, o) + 3.8, f"×{t / o:.1f}", ha="center", fontsize=10, color=GREEN, fontweight="bold")
ax.set_xticks(x)
ax.set_xticklabels([fa(p) for p in pairs], fontsize=9)
ax.set_ylabel(fa("زمان اجرای /rerank روی CPU (ثانیه)"))
ax.set_title(fa("تسریع rerank با مدل ONNX/int8 روی ۴ هستهٔ CPU"), fontsize=12, pad=10)
ax.set_ylim(0, 59)
style_axes(ax, grid_axis="y")
ax.legend(loc="upper left", frameon=False, fontsize=9)
fig.text(0.5, -0.04, fa("مدل Safora XLM-R-Large؛ RERANK_BATCH_SIZE=2، max_length=512، ۴ thread و مرتب‌سازی جفت‌ها بر اساس طول"),
         ha="center", fontsize=8, color="#555555")
save(fig, "fig_6_4_onnx_speedup")

# ── 4. ONNX vs PyTorch score correlation + error histogram ───────────────────
torch_scores = {r["id"]: r for r in load_jsonl(TORCH_SCORES) if r.get("ok")}
onnx_scores = {r["id"]: r for r in load_jsonl(REPORT / "onnx_scores.jsonl") if r.get("ok")}
all_t, all_o, pearson, spearman, top1 = [], [], [], [], []
for qid, rec in onnx_scores.items():
    if qid not in torch_scores:
        continue
    o = np.asarray(rec.get("scores") or [], dtype=float)
    t = np.asarray(torch_scores[qid].get("scores") or [], dtype=float)[: len(o)]
    if len(o) == 0 or len(t) != len(o):
        continue
    all_t.extend(t.tolist())
    all_o.extend(o.tolist())
    if np.std(t) > 1e-12 and np.std(o) > 1e-12:
        pearson.append(float(np.corrcoef(t, o)[0, 1]))
        rt = t.argsort().argsort().astype(float)
        ro = o.argsort().argsort().astype(float)
        spearman.append(float(np.corrcoef(rt, ro)[0, 1]))
    top1.append(int(np.argmax(t) == np.argmax(o)))
all_t = np.asarray(all_t)
all_o = np.asarray(all_o)
diffs = np.abs(all_t - all_o)
mean_pearson = float(np.mean(pearson))
mean_spearman = float(np.mean(spearman))
top1_rate = float(np.mean(top1))

fig, axes = plt.subplots(1, 2, figsize=(12.0, 4.9), gridspec_kw={"width_ratios": [1.15, 1]})
ax = axes[0]
hb = ax.hexbin(all_t, all_o, gridsize=42, cmap="Blues", mincnt=1, linewidths=0.2)
ax.plot([0, 1], [0, 1], linestyle="--", color=ORANGE, linewidth=1.4, label=fa("خط y = x"))
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.set_xlabel(fa("امتیاز PyTorch"))
ax.set_ylabel(fa("امتیاز ONNX/int8"))
ax.set_title(fa("پراکندگی امتیازها (کل ۱۴۷ پرسش B1)"), fontsize=11)
style_axes(ax, grid_axis="both")
ax.text(0.04, 0.95, fa(f"میانگین Pearson = {mean_pearson:.3f}\nمیانگین Spearman = {mean_spearman:.3f}\nتطابق رتبهٔ اول = {top1_rate * 100:.1f}%"),
        transform=ax.transAxes, va="top", fontsize=9,
        bbox=dict(boxstyle="round,pad=0.45", facecolor="white", edgecolor="#b0bec5", alpha=0.95))
ax.legend(loc="lower right", frameon=False, fontsize=8.5)
cb = fig.colorbar(hb, ax=ax, fraction=0.045, pad=0.02)
cb.set_label(fa("تعداد جفت‌ها در هر خانه"), fontsize=8)

ax = axes[1]
ax.hist(diffs, bins=36, color=LIGHT_BLUE, edgecolor="white")
ax.axvline(float(np.mean(diffs)), color=ORANGE, linewidth=1.5, linestyle="--", label=fa(f"میانگین = {np.mean(diffs):.3f}"))
ax.set_xlabel(fa("قدرمطلق اختلاف امتیاز |PyTorch − ONNX|"))
ax.set_ylabel(fa("تعداد جفت‌ها"))
ax.set_title(fa("توزیع خطای مطلق امتیاز"), fontsize=11)
style_axes(ax, grid_axis="y")
ax.legend(frameon=False, fontsize=8.5)
fig.suptitle(fa("هم‌ارزی امتیازدهی reranker در پیاده‌سازی PyTorch و ONNX/int8"), fontsize=12.5, y=1.03)
fig.text(0.5, -0.05, fa(f"MAE = {np.mean(diffs):.3f}؛ میانهٔ خطای مطلق = {np.median(diffs):.3f}؛ میانهٔ همبستگی Pearson = {np.median(pearson):.3f}"),
         ha="center", fontsize=8, color="#555555")
save(fig, "fig_6_5_onnx_score_correlation")

# ── 5. Complexity distribution donut + adaptive budget bars ─────────────────
complexity = ab["adaptive"]["complexity_counts"]
labels = ["complex", "normal", "simple"]
labels_fa = {"complex": "پیچیده", "normal": "معمولی", "simple": "ساده"}
counts = [complexity.get(k, 0) for k in labels]
colors = [ORANGE, GOLD, BLUE]
fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.8), gridspec_kw={"width_ratios": [1, 1.25]})
ax = axes[0]
wedges, _ = ax.pie(counts, colors=colors, startangle=90, counterclock=False,
                   wedgeprops=dict(width=0.38, edgecolor="white", linewidth=1.5))
total = sum(counts)
ax.text(0, 0.08, fa("۱۴۷"), ha="center", va="center", fontsize=20, fontweight="bold", color=NAVY)
ax.text(0, -0.18, fa("پرسش مثبت B1"), ha="center", va="center", fontsize=9, color=DARK)
legend_labels = [fa(f"{labels_fa[k]} — {counts[i]} ({counts[i] / total * 100:.1f}%)") for i, k in enumerate(labels)]
ax.legend(wedges, legend_labels, loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=1, frameon=False, fontsize=8.5)
ax.set_title(fa("توزیع پیچیدگی پرسش‌های B1"), fontsize=11)
ax.set_aspect("equal")

ax = axes[1]
budget_labels = ["ساده", "معمولی", "پیچیده", "ادامه‌دار خودکفا", "ادامه‌دار وابسته (هر بازو)"]
budget_vals = [8, 12, 20, 9, 8]
budget_notes = ["۱ کوئری", "۱ کوئری", "۱ کوئری", "۱ بازو / ۱ کوئری", "۲ بازو / ۲ کوئری"]
budget_colors = [BLUE, GOLD, ORANGE, GREEN, NAVY]
y = np.arange(len(budget_labels))
bars = ax.barh(y, budget_vals, color=budget_colors, edgecolor="white", height=0.62)
ax.set_yticks(y)
ax.set_yticklabels([fa(l) for l in budget_labels], fontsize=9)
ax.invert_yaxis()
ax.set_xlabel(fa("حداکثر کاندید rerank"))
ax.set_xlim(0, 25)
ax.set_title(fa("بودجهٔ تطبیقی rerank بر حسب پیچیدگی"), fontsize=11)
style_axes(ax, grid_axis="x")
for bar, val, note in zip(bars, budget_vals, budget_notes):
    ax.text(val + 0.5, bar.get_y() + bar.get_height() / 2, f"{val} کاندید — {fa(note)}", va="center", fontsize=8.2, color=DARK)
fig.suptitle(fa("سیاست بودجهٔ تطبیقی و توزیع پیچیدگی"), fontsize=12.5, y=1.02)
save(fig, "fig_6_6_complexity_budget")

# ── 6. Small load test: 1/2/4 concurrent requests ───────────────────────────
concs = [1, 2, 4]
walls = [load_data[str(c)]["wall_s"] for c in concs]
fig, axes = plt.subplots(1, 2, figsize=(11.6, 4.7))
ax = axes[0]
bars = ax.bar([fa(f"{c} درخواست") for c in concs], walls, color=[BLUE, GOLD, ORANGE], edgecolor="white", width=0.55)
for bar, val in zip(bars, walls):
    ax.text(bar.get_x() + bar.get_width() / 2, val + 0.45, f"{val:.2f}s", ha="center", fontsize=9, color=DARK)
ax.set_ylabel(fa("زمان کل دیوار (ثانیه)"))
ax.set_title(fa("زمان کل با درخواست‌های هم‌زمان"), fontsize=11)
ax.set_ylim(0, max(walls) * 1.22)
style_axes(ax, grid_axis="y")

ax = axes[1]
for idx, c in enumerate(concs):
    reqs = [r["elapsed_s"] for r in load_data[str(c)]["requests"]]
    xs = np.full(len(reqs), idx) + np.linspace(-0.12, 0.12, len(reqs)) if len(reqs) > 1 else np.array([idx])
    ax.scatter(xs, reqs, s=70, color=[BLUE, GOLD, ORANGE][idx], edgecolor="white", zorder=3, label=fa(f"{c} هم‌زمان"))
    for x_i, val in zip(xs, reqs):
        ax.text(x_i + 0.05, val + 0.35, f"{val:.1f}", fontsize=8, color=DARK)
ax.set_xticks(range(len(concs)))
ax.set_xticklabels([fa(f"{c} هم‌زمان") for c in concs])
ax.set_ylabel(fa("زمان هر درخواست (ثانیه)"))
ax.set_title(fa("پراکندگی زمان تک‌درخواست‌ها"), fontsize=11)
ax.set_ylim(0, max(r["elapsed_s"] for c in concs for r in load_data[str(c)]["requests"]) * 1.22)
style_axes(ax, grid_axis="y")
ax.text(0.98, 0.96, fa("همهٔ درخواست‌ها: ۲۰۰ و mock=false"), transform=ax.transAxes, ha="right", va="top", fontsize=8.5,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#edf7ed", edgecolor="#a5d6a7"))
fig.suptitle(fa("آزمون بار کوچک روی سرور ۴ هسته‌ای: ۱، ۲ و ۴ درخواست هم‌زمان با پرسش‌های متفاوت"), fontsize=12, y=1.02)
save(fig, "fig_6_7_load_concurrency")

# ── 7. Multi-turn A/B on 12 scenarios ───────────────────────────────────────
mt_fixed = mt["fixed"]["summary"]
mt_ad = mt["adaptive_onnx"]["summary"]
fig, axes = plt.subplots(1, 2, figsize=(12.0, 4.7), gridspec_kw={"width_ratios": [1.1, 1]})
ax = axes[0]
metrics_mt = ["doc_hit", "strict", "alias"]
labels_mt = ["doc_hit@4", "strict@4", "alias@4"]
x = np.arange(len(metrics_mt))
width = 0.34
vals_f = [mt_fixed[m] for m in metrics_mt]
vals_a = [mt_ad[m] for m in metrics_mt]
bars1 = ax.bar(x - width / 2, [v * 100 for v in vals_f], width=width, color=GRAY, edgecolor="white", label=fa("ثابت — دو بازو ۱۲+۱۲"))
bars2 = ax.bar(x + width / 2, [v * 100 for v in vals_a], width=width, color=GREEN, edgecolor="white", label=fa("تطبیقی و ONNX — دو بازو ۸+۸"))
for bars, vals in ((bars1, vals_f), (bars2, vals_a)):
    for bar, val in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.5, f"{val * 100:.1f}", ha="center", fontsize=7.5, color=DARK)
ax.set_xticks(x)
ax.set_xticklabels(labels_mt, fontsize=9)
ax.set_ylim(0, 108)
ax.set_ylabel(fa("درصد (%)"))
ax.set_title(fa("کیفیت بازیابی در ۱۲ سناریوی چندنوبتی"), fontsize=11)
style_axes(ax, grid_axis="y")
ax.legend(loc="upper right", frameon=False, fontsize=8)

ax = axes[1]
metrics_lat = ["زمان کل بازیابی", "زمان rerank"]
lat_f = [mt_fixed["mean_elapsed_s"], mt_fixed["mean_rerank_ms"] / 1000.0]
lat_a = [mt_ad["mean_elapsed_s"], mt_ad["mean_rerank_ms"] / 1000.0]
x = np.arange(2)
ax.bar(x - width / 2, lat_f, width=width, color=GRAY, edgecolor="white", label=fa("ثابت"))
ax.bar(x + width / 2, lat_a, width=width, color=GREEN, edgecolor="white", label=fa("تطبیقی و ONNX"))
for i, (vf, va) in enumerate(zip(lat_f, lat_a)):
    ax.text(i - width / 2, vf + 0.4, f"{vf:.1f}s", ha="center", fontsize=8.5, color=DARK)
    ax.text(i + width / 2, va + 0.4, f"{va:.1f}s", ha="center", fontsize=8.5, color="#1b5e20")
    speed = vf / va if va else 0
    ax.text(i, max(vf, va) + 2.1, f"×{speed:.1f}", ha="center", fontsize=9.5, color=GREEN, fontweight="bold")
ax.set_xticks(x)
ax.set_xticklabels([fa(m) for m in metrics_lat], fontsize=9)
ax.set_ylabel(fa("زمان (ثانیه)"))
ax.set_title(fa("کاهش زمان بازیابی چندنوبتی"), fontsize=11)
ax.set_ylim(0, 25)
style_axes(ax, grid_axis="y")
ax.legend(loc="upper right", frameon=False, fontsize=8)
fig.suptitle(fa("مقایسهٔ سناریوهای چندنوبتی: ثابت در برابر تطبیقی و ONNX"), fontsize=12, y=1.02)
fig.text(0.5, -0.04, fa("میانگین ۱۲ سناریوی متنوع؛ یک افت alias@4 در نمونهٔ کوچک رخ داد اما doc_hit و strict@4 ثابت ماندند"),
         ha="center", fontsize=8, color="#555555")
save(fig, "fig_6_8_multiturn_ab")
