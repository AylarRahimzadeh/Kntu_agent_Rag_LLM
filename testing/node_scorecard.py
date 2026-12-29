# -*- coding: utf-8 -*-
"""Node-aware dev-cycle scorecard for retrieval runs.

Compares any retrieval run (directory with ``items.jsonl``) against the frozen
167-question gold set and optionally a baseline run.  Reports the legacy strict
node metric alongside canonical and alias-aware metrics, split by table flag
and category, plus per-question wins/losses vs the baseline.

Usage:
    python testing/node_scorecard.py \
      --run testing/reports/phase2_xxx \
      --baseline testing/reports/phase1_prod_v3_all167_20261228 \
      --out-dir testing/reports/phase2_score_xxx
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.node_aware_metrics import (  # noqa: E402
    load_doc_map,
    load_jsonl,
    source_hit_modes,
)

DEFAULT_GOLD = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)
DEFAULT_BASELINE = (
    ROOT / "testing" / "reports" / "phase1_prod_v3_all167_20261228"
)


def _rate(count: int, n: int) -> Optional[float]:
    return round(count / n, 4) if n else None


def _sources_of(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    top = item.get("top")
    if isinstance(top, list) and top:
        return top
    sources = item.get("sources")
    return list(sources) if isinstance(sources, list) else []


def evaluate_run(
    run: Path | str,
    *,
    gold: Path = DEFAULT_GOLD,
    doc_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    run_path = Path(run)
    items_path = run_path / "items.jsonl" if run_path.is_dir() else run_path
    records = {row["id"]: row for row in load_jsonl(gold)}
    items = {
        row["id"]: row
        for row in load_jsonl(items_path)
        if row.get("ok")
    }
    dm = doc_map if doc_map is not None else load_doc_map()
    positives = [qid for qid, row in records.items() if row.get("relevant")]

    k_values = (1, 4, 5, 10)
    buckets: Dict[str, Dict[int, Dict[str, int]]] = {
        "overall": {k: dict(doc_hit=0, node_strict=0, node_canonical=0, node_alias=0)
                    for k in k_values},
        "table_20": {k: dict(doc_hit=0, node_strict=0, node_canonical=0, node_alias=0)
                     for k in k_values},
        "non_table_147": {k: dict(doc_hit=0, node_strict=0, node_canonical=0, node_alias=0)
                          for k in k_values},
    }
    categories: Dict[str, Dict[int, Dict[str, int]]] = defaultdict(
        lambda: {k: dict(doc_hit=0, node_strict=0, node_canonical=0, node_alias=0)
                 for k in k_values}
    )
    counts = Counter()
    per_question: Dict[str, Dict[str, Any]] = {}

    for qid in positives:
        record = records[qid]
        counts["n"] += 1
        group = "table_20" if record.get("table_based") else "non_table_147"
        category = str(record.get("category") or "unknown")
        item = items.get(qid)
        if item is None:
            counts["missing"] += 1
            continue
        sources = _sources_of(item)
        q_result: Dict[str, Any] = {}
        for k in k_values:
            subset = sources[:k]
            modes = source_hit_modes(
                record,
                source_docs=[s.get("doc_id") for s in subset],
                source_paths=[s.get("node_path") for s in subset],
                doc_map=dm,
            )
            for bucket in (
                buckets["overall"][k],
                buckets[group][k],
                categories[category][k],
            ):
                bucket["doc_hit"] += int(bool(modes["doc_hit"]))
                bucket["node_strict"] += int(modes["node_hit_strict"] is True)
                bucket["node_canonical"] += int(modes["node_hit_canonical"] is True)
                bucket["node_alias"] += int(modes["node_hit_alias"] is True)
            if k == 10:
                q_result = {
                    "doc_hit": bool(modes["doc_hit"]),
                    "node_strict": modes["node_hit_strict"] is True,
                    "node_canonical": modes["node_hit_canonical"] is True,
                    "node_alias": modes["node_hit_alias"] is True,
                }
        per_question[qid] = q_result

    def finalize(per_k: Dict[int, Dict[str, int]], n: int) -> Dict[str, Any]:
        out: Dict[str, Any] = {"n": n}
        for k, bucket in per_k.items():
            out[f"k{k}"] = {
                key: {"count": value, "rate": _rate(value, n)}
                for key, value in bucket.items()
            }
        return out

    category_n: Counter = Counter()
    for qid in positives:
        category_n[str(records[qid].get("category") or "unknown")] += 1
    result = {
        "run": str(run),
        "gold": str(gold),
        "n_positive": counts["n"],
        "missing_items": counts["missing"],
        "overall": finalize(buckets["overall"], counts["n"]),
        "by_table_flag": {
            "table_20": finalize(buckets["table_20"], sum(
                1 for qid in positives if records[qid].get("table_based")
            )),
            "non_table_147": finalize(
                buckets["non_table_147"],
                sum(1 for qid in positives if not records[qid].get("table_based")),
            ),
        },
        "by_category": {
            category: finalize(per_k, category_n[category])
            for category, per_k in sorted(categories.items())
        },
        "per_question": per_question,
    }
    return result


def compare_runs(
    new: Dict[str, Any], baseline: Dict[str, Any], records: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    new_per = new.get("per_question") or {}
    base_per = baseline.get("per_question") or {}
    summary: Dict[str, Any] = {}
    for metric in ("doc_hit", "node_strict", "node_canonical", "node_alias"):
        gained: List[str] = []
        lost: List[str] = []
        for qid in sorted(set(new_per) & set(base_per)):
            before = bool(base_per[qid].get(metric))
            after = bool(new_per[qid].get(metric))
            if after and not before:
                gained.append(qid)
            elif before and not after:
                lost.append(qid)
        summary[metric] = {
            "gained_n": len(gained),
            "lost_n": len(lost),
            "net": len(gained) - len(lost),
            "gained": gained,
            "lost": lost,
        }
    # table/non-table split for lost questions
    for metric in ("node_strict", "node_alias"):
        lost = summary[metric]["lost"]
        summary[metric]["lost_table"] = [
            q for q in lost if records.get(q, {}).get("table_based")
        ]
        summary[metric]["lost_non_table"] = [
            q for q in lost if not records.get(q, {}).get("table_based")
        ]
    return summary


def render_markdown(
    new: Dict[str, Any],
    baseline: Optional[Dict[str, Any]] = None,
    diff: Optional[Dict[str, Any]] = None,
) -> str:
    lines = ["# Node-aware retrieval scorecard", "", f"- run: `{new['run']}`"]
    if baseline:
        lines.append(f"- baseline: `{baseline['run']}`")
    lines += [
        "",
        "## Overall (147 positives)",
        "",
        "| k | doc_hit | node strict | node canonical | node alias |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for k in (1, 4, 5, 10):
        b = new["overall"][f"k{k}"]
        def _fmt(key: str) -> str:
            return f"{b[key]['count']} ({b[key]['rate']:.4f})"
        lines.append(
            f"| {k} | {_fmt('doc_hit')} | {_fmt('node_strict')} | "
            f"{_fmt('node_canonical')} | {_fmt('node_alias')} |"
        )
    lines += [
        "",
        "## By table flag (k=10)",
        "",
        "| group | n | doc_hit | node strict | node canonical | node alias |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for group in ("table_20", "non_table_147"):
        b = new["by_table_flag"][group]["k10"]
        lines.append(
            f"| {group} | {new['by_table_flag'][group]['n']} | "
            f"{b['doc_hit']['count']} ({b['doc_hit']['rate']:.4f}) | "
            f"{b['node_strict']['count']} ({b['node_strict']['rate']:.4f}) | "
            f"{b['node_canonical']['count']} ({b['node_canonical']['rate']:.4f}) | "
            f"{b['node_alias']['count']} ({b['node_alias']['rate']:.4f}) |"
        )
    if baseline and diff:
        lines += [
            "",
            "## Diff vs baseline (k=10)",
            "",
            "| metric | new | base | gained | lost | net |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for metric in ("doc_hit", "node_strict", "node_canonical", "node_alias"):
            nb = new["overall"]["k10"][metric]
            bb = baseline["overall"]["k10"][metric]
            d = diff[metric]
            lines.append(
                f"| {metric} | {nb['count']} | {bb['count']} | "
                f"{d['gained_n']} | {d['lost_n']} | {d['net']:+d} |"
            )
        lines += ["", "### Lost node_strict", ""]
        if diff["node_strict"]["lost"]:
            lines.append(", ".join(f"`{q}`" for q in diff["node_strict"]["lost"]))
        else:
            lines.append("none")
        lines += ["", "### Gained node_strict", ""]
        lines.append(", ".join(f"`{q}`" for q in diff["node_strict"]["gained"]) or "none")
    lines += ["", "## By category (k=10, node alias)", "",
              "| category | n | node strict | node canonical | node alias |",
              "| :--- | ---: | ---: | ---: | ---: |"]
    for category, stats in new["by_category"].items():
        b = stats["k10"]
        lines.append(
            f"| {category} | {stats['n']} | "
            f"{b['node_strict']['count']} ({b['node_strict']['rate']:.4f}) | "
            f"{b['node_canonical']['count']} ({b['node_canonical']['rate']:.4f}) | "
            f"{b['node_alias']['count']} ({b['node_alias']['rate']:.4f}) |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    new = evaluate_run(args.run, gold=args.gold)
    baseline = None
    diff = None
    if args.baseline:
        baseline = evaluate_run(args.baseline, gold=args.gold)
        records = {
            row["id"]: row
            for row in load_jsonl(args.gold)
        }
        diff = compare_runs(new, baseline, records)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    payload = {"new": new, "baseline": baseline, "diff": diff}
    (args.out_dir / "scorecard.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (args.out_dir / "scorecard.md").write_text(
        render_markdown(new, baseline, diff), encoding="utf-8"
    )
    print(render_markdown(new, baseline, diff))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
