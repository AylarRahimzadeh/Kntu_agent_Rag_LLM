# -*- coding: utf-8 -*-
"""Node-level error analysis for a B2/B3 run (Phase 1).

Reads the untouched ``items.jsonl`` of a B2/B3 run, joins the frozen test
metadata (category / table_based) and optionally a retrieval-only top-10 run,
and writes ``node_error_analysis.json`` + ``.md`` next to the run.

Taxonomy over expected-answer (positive) questions:
  * ``node_hit``             — cited sources contain the exact gold node path
  * ``doc_hit_node_miss``    — correct document, wrong structural node
  * ``wrong_doc_answered``   — answered with citations but no gold document
  * ``refused_no_citation``  — no cited sources (refusal / clarify)

Usage:
    python testing/analyze_node_errors.py \
      --run testing/reports/b2_b3_20261221_valid
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FROZEN = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)
DEFAULT_RETRIEVAL = (
    ROOT / "testing" / "reports" / "b1_retrieval_table_engine_20261221"
    / "items.jsonl"
)


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _rate(numerator: int, denominator: int) -> Optional[float]:
    return round(numerator / denominator, 4) if denominator else None


def _classify_positive(item: Dict[str, Any]) -> str:
    retrieval = item.get("retrieval") or {}
    if item.get("policy_decision") != "answer":
        return "refused_no_citation"
    if retrieval.get("node_hit") is True:
        return "node_hit"
    if retrieval.get("doc_hit"):
        return "doc_hit_node_miss"
    return "wrong_doc_answered"


def analyze(
    run_dir: Path,
    frozen_path: Path = DEFAULT_FROZEN,
    retrieval_path: Path = DEFAULT_RETRIEVAL,
) -> Dict[str, Any]:
    items = [item for item in _load_jsonl(run_dir / "items.jsonl") if item.get("ok")]
    frozen = {row["id"]: row for row in _load_jsonl(frozen_path)}
    retrieval_map: Dict[str, Dict[str, Any]] = {}
    if retrieval_path.exists():
        retrieval_map = {
            row["id"]: row for row in _load_jsonl(retrieval_path) if row.get("ok")
        }

    positives = [
        item for item in items if item.get("expected_decision") == "answer"
    ]
    answered = [item for item in positives if item.get("policy_decision") == "answer"]
    taxonomy = Counter(_classify_positive(item) for item in positives)

    def group_stats(group: List[Dict[str, Any]]) -> Dict[str, Any]:
        count = len(group)
        node_hits = sum(
            1 for item in group
            if (item.get("retrieval") or {}).get("node_hit") is True
        )
        doc_hits = sum(
            1 for item in group
            if (item.get("retrieval") or {}).get("doc_hit")
        )
        answered_group = [
            item for item in group if item.get("policy_decision") == "answer"
        ]
        top10_doc = sum(
            1 for item in group if retrieval_map.get(item["id"], {}).get("doc_hit")
        )
        top10_node = sum(
            1 for item in group
            if retrieval_map.get(item["id"], {}).get("node_hit") is True
        )
        return {
            "n": count,
            "answered": len(answered_group),
            "doc_hit_cited": doc_hits,
            "node_hit_cited": node_hits,
            "node_hit_rate": _rate(node_hits, count),
            "doc_hit_rate": _rate(doc_hits, count),
            "node_hit_answered_rate": _rate(
                sum(
                    1 for item in answered_group
                    if (item.get("retrieval") or {}).get("node_hit") is True
                ),
                len(answered_group),
            ),
            "retrieval_top10_doc_hit": top10_doc,
            "retrieval_top10_node_hit": top10_node,
            "retrieval_top10_doc_hit_rate": _rate(top10_doc, count),
            "retrieval_top10_node_hit_rate": _rate(top10_node, count),
        }

    by_category: Dict[str, Any] = {}
    for category in sorted({item.get("category") for item in positives}):
        group = [item for item in positives if item.get("category") == category]
        stats = group_stats(group)
        stats["taxonomy"] = dict(Counter(_classify_positive(item) for item in group))
        by_category[category] = stats

    by_table: Dict[str, Any] = {}
    for table_flag, label in ((0, "non_table_147"), (1, "table_20")):
        group = [
            item for item in positives
            if int((frozen.get(item["id"]) or {}).get("table_based") or 0)
            == table_flag
        ]
        stats = group_stats(group)
        stats["taxonomy"] = dict(Counter(_classify_positive(item) for item in group))
        by_table[label] = stats

    groups: Dict[str, Any] = {}
    for name in (
        "node_hit",
        "doc_hit_node_miss",
        "wrong_doc_answered",
        "refused_no_citation",
    ):
        group = [item for item in positives if _classify_positive(item) == name]
        groups[name] = group_stats(group)

    all_retrieval = [
        retrieval_map[item["id"]] for item in positives if item["id"] in retrieval_map
    ]
    overall = group_stats(positives)
    overall.update(
        {
            "total_items": len(items),
            "expected_answer": len(positives),
            "expected_decline": sum(
                1 for item in items if item.get("expected_decision") == "decline"
            ),
            "answered_positive_n": len(answered),
            "node_hit_rate_all_positives": _rate(taxonomy["node_hit"], len(positives)),
            "node_hit_rate_answered_positives": _rate(
                taxonomy["node_hit"], len(answered)
            ),
            "doc_hit_rate_answered_positives": _rate(
                sum(
                    1 for item in answered
                    if (item.get("retrieval") or {}).get("doc_hit")
                ),
                len(answered),
            ),
            "retrieval_top10": {
                "n": len(all_retrieval),
                "doc_hit": sum(1 for row in all_retrieval if row.get("doc_hit")),
                "node_hit": sum(
                    1 for row in all_retrieval if row.get("node_hit") is True
                ),
                "node_known": sum(
                    1 for row in all_retrieval if row.get("node_hit") is not None
                ),
            },
            "taxonomy": dict(taxonomy),
            "taxonomy_rates": {
                key: _rate(value, len(positives))
                for key, value in taxonomy.items()
            },
        }
    )

    return {
        "run": str(run_dir),
        "frozen_dataset": str(frozen_path),
        "retrieval_run": str(retrieval_path) if retrieval_path.exists() else None,
        "definitions": {
            "node_hit": "gold node path matched in node_path of final cited sources",
            "doc_hit_node_miss": "cited source is from a gold document but no gold node path matched",
            "wrong_doc_answered": "answer with citations but no gold document among cited sources",
            "refused_no_citation": "expected answer but final answer has no cited sources",
        },
        "overall": overall,
        "groups": groups,
        "by_category": by_category,
        "by_table_flag": by_table,
    }


def render_markdown(result: Dict[str, Any]) -> str:
    o = result["overall"]
    lines = [
        "# تحلیل خطای سطح گره — اجرای ۱۶۷ سؤالی",
        "",
        f"- اجرای مبنا: `{result['run']}`",
        f"- مجموعهٔ منجمد: `{result['frozen_dataset']}`",
        f"- اجرای بازیابی مستقل: `{result['retrieval_run']}`",
        "",
        "## خلاصه",
        "",
        "| سنجه | مقدار |",
        "| :--- | ---: |",
        f"| کل پرسش‌ها | {o['total_items']} |",
        f"| پرسش‌های مثبت (انتظار پاسخ) | {o['expected_answer']} |",
        f"| پرسش‌های منفی (انتظار خودداری) | {o['expected_decline']} |",
        f"| پاسخ‌داده‌شده در مثبت‌ها | {o['answered_positive_n']} |",
        f"| برخورد گره (کل مثبت‌ها) | {o['taxonomy']['node_hit']} از {o['expected_answer']} = {o['node_hit_rate_all_positives']} |",
        f"| برخورد گره (مثبت‌های پاسخ‌داده‌شده) | {o['taxonomy']['node_hit']} از {o['answered_positive_n']} = {o['node_hit_rate_answered_positives']} |",
        f"| برخورد سند (منابع نهایی) | {o['doc_hit_cited']} از {o['expected_answer']} = {o['doc_hit_rate']} |",
        f"| بازیابی مستقل top-10: سند | {o['retrieval_top10']['doc_hit']} از {o['expected_answer']} |",
        f"| بازیابی مستقل top-10: گره | {o['retrieval_top10']['node_hit']} از {o['expected_answer']} |",
        "",
        "## تاکسونومی خطای مثبت‌ها",
        "",
        "| گروه | تعداد | سهم از ۱۴۷ | پاسخ‌داده‌شده | top-10 سند | top-10 گره |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    labels = {
        "node_hit": "برخورد گره",
        "doc_hit_node_miss": "سند درست، گره نادرست",
        "wrong_doc_answered": "پاسخ با سند اشتباه",
        "refused_no_citation": "غیرپاسخ/بدون استناد",
    }
    for key, label in labels.items():
        g = result["groups"][key]
        lines.append(
            f"| {label} | {g['n']} | {_rate(g['n'], o['expected_answer'])} | "
            f"{g['answered']} | {g['retrieval_top10_doc_hit']} | "
            f"{g['retrieval_top10_node_hit']} |"
        )
    lines += [
        "",
        "## به تفکیک دسته",
        "",
        "| دسته | تعداد | پاسخ‌داده‌شده | برخورد سند | برخورد گره | top-10 گره |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for category, g in result["by_category"].items():
        lines.append(
            f"| {category} | {g['n']} | {g['answered']} | {g['doc_hit_cited']} | "
            f"{g['node_hit_cited']} | {g['retrieval_top10_node_hit']} |"
        )
    lines += [
        "",
        "## به تفکیک جدولی/غیرجدولی",
        "",
        "| گروه | تعداد | پاسخ‌داده‌شده | برخورد سند | برخورد گره | غیرپاسخ/بدون استناد |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, g in result["by_table_flag"].items():
        lines.append(
            f"| {label} | {g['n']} | {g['answered']} | {g['doc_hit_cited']} | "
            f"{g['node_hit_cited']} | {g['taxonomy'].get('refused_no_citation', 0)} |"
        )
    lines += [
        "",
        "نکته: `doc_hit` و `node_hit` در بخش «منابع نهایی» روی منابع استنادشدهٔ پاسخ",
        "محاسبه شده‌اند؛ اعداد `top-10` از اجرای مستقل بازیابی با ده نتیجهٔ اول آمده‌اند",
        "و با اعداد سرتاسری هم‌دامنه نیستند.",
        "",
    ]
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run",
        type=Path,
        default=ROOT / "testing" / "reports" / "b2_b3_20261221_valid",
    )
    parser.add_argument("--frozen", type=Path, default=DEFAULT_FROZEN)
    parser.add_argument("--retrieval-run", type=Path, default=DEFAULT_RETRIEVAL)
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    run_dir = args.run.resolve()
    result = analyze(
        run_dir,
        frozen_path=args.frozen,
        retrieval_path=args.retrieval_run,
    )
    out_dir = (args.out_dir or run_dir).resolve()
    (out_dir / "node_error_analysis.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "node_error_analysis.md").write_text(
        render_markdown(result), encoding="utf-8"
    )
    print(json.dumps(result["overall"], ensure_ascii=False, indent=2))
    print(f"wrote {out_dir / 'node_error_analysis.json'}")
    print(f"wrote {out_dir / 'node_error_analysis.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
