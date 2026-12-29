# -*- coding: utf-8 -*-
"""Generate normalized report artifacts from a B2/B3 run (Phase 1).

Writes into the run directory:
* ``eval_report.md`` — human-readable generated tables (no hand-copied numbers)
* ``report_tables.json`` — machine-readable tables
* ``c1_sufficiency_normalized.json`` — explicit counts/rates for C1
* ``manifest_reconstructed.json`` — provenance reconstructed for the legacy
  2026-12-21 run whose manifest was not captured at runtime.

Usage:
    python testing/build_eval_report.py \
      --run testing/reports/b2_b3_20261221_valid
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.eval_manifest import sha256_file  # noqa: E402
from testing.analyze_node_errors import analyze as analyze_node_errors  # noqa: E402

DEFAULT_RUN = ROOT / "testing" / "reports" / "b2_b3_20261221_valid"
DEFAULT_FROZEN = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)
DEFAULT_BASELINE_BEHAVIOR = ROOT / "testing" / "reports" / "baseline_2026-08-14" / "report.json"
DEFAULT_AFTER_BEHAVIOR = (
    ROOT / "testing" / "reports" / "real_20261104-143902" / "after" / "report.json"
)

BEHAVIOR_LABELS = {
    "answer": "پاسخ مستند",
    "honest_no": "خودداری صادقانه",
    "guide": "شفاف‌سازی",
    "social": "تعامل اجتماعی",
    "redirect": "هدایت پیام",
}


def _load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _rate(n: int, d: int) -> Optional[float]:
    return round(n / d, 4) if d else None


def normalize_c1(sufficiency_path: Path, calibration_path: Path) -> Dict[str, Any]:
    data = _load_json(sufficiency_path, {}) or {}
    rows = data.get("rows") or []
    pos = [row for row in rows if row.get("expected") == "answer"]
    neg = [row for row in rows if row.get("expected") == "decline"]
    levels = Counter(row.get("level") for row in rows)
    partial_pos = [row for row in pos if row.get("level") == "partial"]
    partial_neg = [row for row in neg if row.get("level") == "partial"]
    none_pos = [row for row in pos if row.get("level") == "none"]
    none_neg = [row for row in neg if row.get("level") == "none"]
    sufficient_neg = [row for row in neg if row.get("level") == "sufficient"]
    calibration = _load_json(calibration_path, {}) or {}
    return {
        "source_sufficiency": str(sufficiency_path),
        "source_calibration": str(calibration_path),
        "items": len(rows),
        "positives": len(pos),
        "negatives": len(neg),
        "level_counts": dict(levels),
        "sufficient_on_positives_count": sum(1 for row in pos if row.get("level") == "sufficient"),
        "partial_on_positives_count": len(partial_pos),
        "partial_on_positives_rate": _rate(len(partial_pos), len(pos)),
        "partial_on_negatives_count": len(partial_neg),
        "none_on_positives_count": len(none_pos),
        "none_on_positives_rate": _rate(len(none_pos), len(pos)),
        "none_on_negatives_count": len(none_neg),
        "false_answer_count": len(sufficient_neg),
        "false_answer_rate": _rate(len(sufficient_neg), len(neg)),
        "false_decline_count": len(none_pos),
        "false_decline_rate": _rate(len(none_pos), len(pos)),
        "threshold_sweep": calibration.get("threshold_sweep") or [],
        "ece_binary": (calibration.get("base") or {}).get("binary_ece"),
        "brier_binary": (calibration.get("base") or {}).get("binary_brier"),
    }


def behavior_table(baseline_path: Path, after_path: Path) -> List[Dict[str, Any]]:
    baseline = _load_json(baseline_path, []) or []
    after = _load_json(after_path, []) or []

    def counts(rows: List[Dict[str, Any]]) -> Dict[str, Counter]:
        out: Dict[str, Counter] = defaultdict(Counter)
        for row in rows:
            out[row.get("behavior") or "unknown"][row.get("status") or "unknown"] += 1
        return out

    b_counts = counts(baseline)
    a_counts = counts(after)
    behavior_order = ["answer", "honest_no", "guide", "social", "redirect"]
    rows = []
    for behavior in behavior_order:
        b = b_counts.get(behavior, Counter())
        a = a_counts.get(behavior, Counter())
        b_total = sum(b.values())
        a_total = sum(a.values())
        rows.append(
            {
                "behavior": behavior,
                "label": BEHAVIOR_LABELS.get(behavior, behavior),
                "n_baseline": b_total,
                "pass_baseline": b.get("PASS", 0),
                "n_after": a_total,
                "pass_after": a.get("PASS", 0),
            }
        )
    return rows


def build_tables(run_dir: Path, frozen_path: Path, baseline_behavior: Path, after_behavior: Path) -> Dict[str, Any]:
    items = [item for item in _load_jsonl(run_dir / "items.jsonl") if item.get("ok")]
    conflicts = Counter(
        (item.get("expected_decision"), item.get("policy_decision")) for item in items
    )
    positives = [item for item in items if item.get("expected_decision") == "answer"]
    negatives = [item for item in items if item.get("expected_decision") == "decline"]
    answered = [item for item in items if item.get("policy_decision") == "answer"]
    exact_correct = sum(
        1 for item in items
        if item.get("policy_decision") == item.get("expected_decision")
    )
    binary_correct = sum(
        1 for item in items
        if (item.get("expected_decision") == "answer")
        == (item.get("policy_decision") == "answer")
    )
    cited_sources = sum(1 for item in items if item.get("sources"))
    node_known = [item for item in positives if (item.get("retrieval") or {}).get("node_hit") is not None]
    node_hits = [
        item for item in node_known
        if (item.get("retrieval") or {}).get("node_hit") is True
    ]
    doc_hits = [item for item in items if (item.get("retrieval") or {}).get("doc_hit")]
    positive_doc_hits = [
        item for item in positives if (item.get("retrieval") or {}).get("doc_hit")
    ]
    answered_pos = [item for item in positives if item.get("policy_decision") == "answer"]
    return {
        "total": len(items),
        "expected_answer": len(positives),
        "expected_decline": len(negatives),
        "policy_answer": len(answered),
        "policy_clarify": sum(1 for item in items if item.get("policy_decision") == "clarify"),
        "confusion": {
            f"{expected}->{actual}": count
            for (expected, actual), count in sorted(conflicts.items(), key=lambda pair: str(pair[0]))
        },
        "decision_accuracy_logged": _rate(exact_correct, len(items)),
        "decision_accuracy_answer_vs_non_answer": _rate(binary_correct, len(items)),
        "cited_response_count": cited_sources,
        "false_clarify_on_positives": sum(
            1 for item in positives if item.get("policy_decision") != "answer"
        ),
        "false_clarify_on_positives_rate": _rate(
            sum(1 for item in positives if item.get("policy_decision") != "answer"),
            len(positives),
        ),
        "false_answer_on_negatives": sum(
            1 for item in negatives if item.get("policy_decision") == "answer"
        ),
        "false_answer_on_negatives_rate": _rate(
            sum(1 for item in negatives if item.get("policy_decision") == "answer"),
            len(negatives),
        ),
        "cited_doc_hit": _rate(len(doc_hits), len(items)),
        "cited_doc_hit_n": len(doc_hits),
        "positive_doc_hit": _rate(len(positive_doc_hits), len(positives)),
        "cited_node_hit": _rate(len(node_hits), len(node_known)),
        "cited_node_hit_n": len(node_hits),
        "cited_node_hit_known_n": len(node_known),
        "positive_node_hit_answered": _rate(
            sum(
                1 for item in answered_pos
                if (item.get("retrieval") or {}).get("node_hit") is True
            ),
            len(answered_pos),
        ),
        "positive_answered_n": len(answered_pos),
        "behavior": behavior_table(baseline_behavior, after_behavior),
        "c1": normalize_c1(
            run_dir / "c1_sufficiency.json",
            run_dir / "c1_calibration.json",
        ),
        "node_errors": analyze_node_errors(run_dir, frozen_path),
    }


def reconstructed_manifest(run_dir: Path, frozen_path: Path) -> Dict[str, Any]:
    return {
        "provenance": "post-hoc reconstructed from README.md, rag_settings.json, summary.json; missing fields are null",
        "stage": "b2_b3_c1_c2_valid_20261221",
        "dataset": str(frozen_path.resolve()),
        "dataset_sha256": sha256_file(frozen_path),
        "engine": {
            "build_id": "phase3-v2-table",
            "indexed_chunks": 3491,
            "embedding_model": "HooshvareLab/bert-fa-base-uncased",
            "reranker_model": "safora/reranker-xlm-roberta-large",
        },
        "backend_rag_settings": _load_json(
            ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend" / "rag_settings.json"
        ),
        "policy_mode": "shadow",
        "deterministic_router_mode": None,
        "evidence_sufficiency_enabled": False,
        "generation_model": "gemma-4-e4b",
        "judge_model": "gemma-4-e4b",
        "c2_verifier": "llm-lmstudio",
        "notes": [
            "weights/reranker/embedding inferred from README.md + rag_settings.json",
            "deterministic_router_mode was not recorded at runtime; left null",
            "git_commit not recorded at runtime; left null",
        ],
    }


def render_markdown(tables: Dict[str, Any], manifest: Dict[str, Any], rescored: Dict[str, Any] | None) -> str:
    c1 = tables["c1"]
    node = tables["node_errors"]["overall"]
    lines = [
        "# گزارش تولیدشدهٔ خودکار — اجرای ۱۶۷ سؤالی",
        "",
        "> این فایل از روی `items.jsonl`، `c1_sufficiency.json`، `c1_calibration.json` و گزارش‌های رفتاری تولید شده است؛ اعداد به‌صورت دستی وارد نشده‌اند.",
        "",
        "## ماتریس تصمیم (برچسب logged)",
        "",
        "| انتظار | پاسخ | شفاف‌سازی | مجموع |",
        "| :--- | ---: | ---: | ---: |",
        f"| مثبت (پاسخ) | {tables['confusion'].get('answer->answer', 0)} | {tables['confusion'].get('answer->clarify', 0)} | {tables['expected_answer']} |",
        f"| منفی (خودداری) | {tables['confusion'].get('decline->answer', 0)} | {tables['confusion'].get('decline->clarify', 0)} | {tables['expected_decline']} |",
        "",
        f"- تعداد کل: {tables['total']}؛ پاسخ استناددار: {tables['cited_response_count']}",
        f"- دقت تصمیم exact (logged): {tables['decision_accuracy_logged']}",
        f"- دقت دودویی answer/non-answer: {tables['decision_accuracy_answer_vs_non_answer']}",
        f"- غیرپاسخ روی مثبت‌ها: {tables['false_clarify_on_positives']} از {tables['expected_answer']} = {tables['false_clarify_on_positives_rate']}",
        f"- پاسخ نادرست به منفی‌ها: {tables['false_answer_on_negatives']} از {tables['expected_decline']} = {tables['false_answer_on_negatives_rate']}",
        f"- برخورد سند (منابع نهایی استنادشده): {tables['cited_doc_hit_n']} از {tables['total']} = {tables['cited_doc_hit']}",
        f"- برخورد گره (منابع نهایی، مخرج {tables['cited_node_hit_known_n']} مثبت): {tables['cited_node_hit_n']} از {tables['cited_node_hit_known_n']} = {tables['cited_node_hit']}",
        f"- برخورد گره بین مثبت‌های پاسخ‌داده‌شده: {tables['positive_node_hit_answered']}",
        "",
    ]
    if rescored:
        r = rescored.get("rescored") or {}
        lines += [
            "## بازامتیازدهی معنایی (فایل جداگانهٔ summary_rescored.json)",
            "",
            f"- دقت دقیق پنج‌کلاسه: {r.get('decision_accuracy_exact')}",
            f"- دقت دودویی answer/non-answer: {r.get('decision_accuracy_answer_vs_non_answer')}",
            f"- ماتریس: `{json.dumps(r.get('confusion'), ensure_ascii=False)}`",
            "",
        ]
    lines += [
        "## C1 — کفایت شواهد",
        "",
        "| سنجه | مقدار |",
        "| :--- | ---: |",
        f"| آیتم‌ها (مثبت/منفی) | {c1['items']} ({c1['positives']}/{c1['negatives']}) |",
        f"| توزیع سطوح | `{json.dumps(c1['level_counts'], ensure_ascii=False)}` |",
        f"| `partial` روی مثبت‌ها | {c1['partial_on_positives_count']}/{c1['positives']} = {c1['partial_on_positives_rate']} |",
        f"| `partial` روی منفی‌ها | {c1['partial_on_negatives_count']} |",
        f"| `none` روی مثبت‌ها | {c1['none_on_positives_count']}/{c1['positives']} = {c1['none_on_positives_rate']} |",
        f"| `none` روی منفی‌ها | {c1['none_on_negatives_count']} |",
        f"| نرخ پاسخ نادرست | {c1['false_answer_count']} از {c1['negatives']} = {c1['false_answer_rate']} |",
        f"| نرخ خودداری نادرست | {c1['false_decline_count']} از {c1['positives']} = {c1['false_decline_rate']} |",
        f"| ECE / Brier | {c1['ece_binary']} / {c1['brier_binary']} |",
        "",
        "### جاروب آستانه",
        "",
        "| آستانه | نرخ پاسخ نادرست | نرخ خودداری نادرست | شفاف‌سازی روی مثبت‌ها |",
        "| ---: | ---: | ---: | ---: |",
    ]
    for row in c1["threshold_sweep"]:
        lines.append(
            f"| {row.get('min_confidence')} | {row.get('false_answer_rate')} | "
            f"{row.get('false_decline_rate')} | {row.get('clarify_rate_on_positives')} |"
        )
    lines += [
        "",
        "## تحلیل خطای سطح گره",
        "",
        f"- تاکسونومی: `{json.dumps(node['taxonomy'], ensure_ascii=False)}`",
        f"- برخورد گره در کل مثبت‌ها: {node['node_hit_rate_all_positives']}",
        f"- برخورد گره در مثبت‌های پاسخ‌داده‌شده: {node['node_hit_rate_answered_positives']}",
        f"- بازیابی مستقل top-10: سند {node['retrieval_top10']['doc_hit']}، گره {node['retrieval_top10']['node_hit']}",
        "",
        "## جدول رفتاری",
        "",
        "| رفتار | تعداد | قبولی مبنا | قبولی بازآزمون |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for row in tables["behavior"]:
        lines.append(
            f"| {row['label']} | {row['n_baseline']} | {row['pass_baseline']} | {row['pass_after']} |"
        )
    lines += [
        f"| مجموع | {sum(row['n_baseline'] for row in tables['behavior'])} | "
        f"{sum(row['pass_baseline'] for row in tables['behavior'])} | "
        f"{sum(row['pass_after'] for row in tables['behavior'])} |",
        "",
        "## Provenance",
        "",
        "```json",
        json.dumps(manifest, ensure_ascii=False, indent=2),
        "```",
        "",
    ]
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--frozen", type=Path, default=DEFAULT_FROZEN)
    parser.add_argument("--baseline-behavior", type=Path, default=DEFAULT_BASELINE_BEHAVIOR)
    parser.add_argument("--after-behavior", type=Path, default=DEFAULT_AFTER_BEHAVIOR)
    args = parser.parse_args(argv)
    run_dir = args.run.resolve()
    tables = build_tables(
        run_dir,
        args.frozen.resolve(),
        args.baseline_behavior.resolve(),
        args.after_behavior.resolve(),
    )
    c1_norm = tables["c1"]
    (run_dir / "c1_sufficiency_normalized.json").write_text(
        json.dumps(c1_norm, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    manifest = reconstructed_manifest(run_dir, args.frozen.resolve())
    (run_dir / "manifest_reconstructed.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    rescored_path = run_dir / "summary_rescored.json"
    rescored = _load_json(rescored_path) if rescored_path.exists() else None
    (run_dir / "report_tables.json").write_text(
        json.dumps(tables, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (run_dir / "eval_report.md").write_text(
        render_markdown(tables, manifest, rescored), encoding="utf-8"
    )
    print(f"wrote {run_dir / 'eval_report.md'}")
    print(f"wrote {run_dir / 'report_tables.json'}")
    print(f"wrote {run_dir / 'c1_sufficiency_normalized.json'}")
    print(f"wrote {run_dir / 'manifest_reconstructed.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
