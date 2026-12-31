# -*- coding: utf-8 -*-
"""Offline A/B for adaptive rerank budgets + ONNX scores on the frozen B1 set.

Reuses the cached Phase-2 hybrid candidate pools (top-40) and the cached
torch/ONNX cross-encoder scores, then applies the exact production node-aware
selection rule (`node_rerank.rank_sources`, alpha=0.05, path dedup, top-10).
No network calls are made.

Example:
    python testing/adaptive_rerank_ab.py \
        --torch-scores testing/reports/phase2_prod_v3_rerank_pathprefix_20261228/rerank_scores.jsonl \
        --onnx-scores testing/reports/adaptive_rerank_onnx_20261231/onnx_scores.jsonl \
        --out-dir testing/reports/adaptive_rerank_onnx_20261231
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from services import node_rerank, query_router  # noqa: E402
from testing.node_aware_metrics import (  # noqa: E402
    load_doc_map,
    source_hit_modes,
)

DEFAULT_GOLD = (
    ROOT
    / "testing"
    / "reports"
    / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)
DEFAULT_POOLS = (
    ROOT
    / "testing"
    / "reports"
    / "phase2_prod_v3_hybrid40_20261228"
    / "items.jsonl"
)
DEFAULT_TORCH = (
    ROOT
    / "testing"
    / "reports"
    / "phase2_prod_v3_rerank_pathprefix_20261228"
    / "rerank_scores.jsonl"
)
DEFAULT_DOC_MAP = (
    ROOT
    / "testing"
    / "reports"
    / "b1_frozen_test_set_20261209"
    / "production_doc_map.json"
)


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def evaluate_mode(
    gold: Dict[str, Dict[str, Any]],
    pools: Dict[str, Dict[str, Any]],
    scores: Dict[str, Dict[str, Any]],
    doc_map: Dict[str, str],
    *,
    mode: str,
    budgets: Dict[str, int],
    fixed_pool: int = 12,
    top_k: int = 10,
    alpha: float = 0.05,
    dedup_mode: str = "path",
) -> Dict[str, Any]:
    groups = ("overall", "table_20", "non_table_147")
    fields = ["doc", "strict", "canonical", "alias"]
    counts = {
        group: {
            "n": 0,
            **{f"{field}@{k}": 0 for k in (4, 10) for field in fields},
        }
        for group in groups
    }
    complexity_counts: Counter = Counter()
    pool_sizes: List[int] = []
    selected_ids: Dict[str, List[str]] = {}

    for qid, record in gold.items():
        if not record.get("relevant"):
            continue
        pool = pools.get(qid)
        scored = scores.get(qid)
        if not pool or not scored:
            continue
        decision = query_router.classify_rerank_complexity(
            record["question"], []
        )
        complexity_counts[decision.complexity] += 1
        pool_k = (
            fixed_pool
            if mode == "fixed"
            else int(budgets[decision.complexity])
        )
        sources = list(pool.get("sources") or [])[:pool_k]
        values = list(scored.get("scores") or [])[:pool_k]
        if len(values) != len(sources):
            continue
        pool_sizes.append(len(sources))
        ranked = node_rerank.rank_sources(
            record["question"],
            sources,
            values,
            alpha=alpha,
            top_k=top_k,
            dedup_mode=dedup_mode,
        )
        selected_ids[qid] = [str(s.get("chunk_id")) for s in ranked]
        group_name = "table_20" if record.get("table_based") else "non_table_147"
        for group in ("overall", group_name):
            counts[group]["n"] += 1
        for k in (4, 10):
            subset = ranked[:k]
            modes = source_hit_modes(
                record,
                source_docs=[s.get("doc_id") for s in subset],
                source_paths=[s.get("node_path") for s in subset],
                doc_map=doc_map,
            )
            for group in ("overall", group_name):
                bucket = counts[group]
                bucket[f"doc@{k}"] += int(bool(modes["doc_hit"]))
                bucket[f"strict@{k}"] += int(modes["node_hit_strict"] is True)
                bucket[f"canonical@{k}"] += int(
                    modes["node_hit_canonical"] is True
                )
                bucket[f"alias@{k}"] += int(modes["node_hit_alias"] is True)

    def _rates(bucket: Dict[str, int]) -> Dict[str, Any]:
        out: Dict[str, Any] = {"n": bucket["n"]}
        for key, value in bucket.items():
            if key == "n":
                continue
            out[key] = round(value / bucket["n"], 4) if bucket["n"] else None
            out[key + "_count"] = value
        return out

    return {
        "mode": mode,
        "budgets": budgets,
        "fixed_pool": fixed_pool,
        "complexity_counts": dict(sorted(complexity_counts.items())),
        "mean_pool": round(sum(pool_sizes) / len(pool_sizes), 2)
        if pool_sizes
        else None,
        "metrics": {group: _rates(bucket) for group, bucket in counts.items()},
        "selected_ids": selected_ids,
    }


def _render_report(results: Dict[str, Any]) -> str:
    lines = [
        "# Adaptive rerank budget + ONNX/int8 A/B (offline on frozen B1 pools)",
        "",
        "Evaluation uses the frozen 167-question B1 set (147 positives; 20",
        "of the positives are the table-20 subset), cached Phase-2 top-40",
        "hybrid pools, and the exact production node-aware selection rule",
        "(alpha=0.05, path dedup, top-k). `fixed` = current pool 12;",
        "`adaptive` = simple/normal/complex budgets (8/12/20, torch scores);",
        "`adaptive_onnx` = same budgets with ONNX/int8 cross-encoder scores.",
        "",
        "## Overall (147 positives)",
        "",
        "| mode | mean pool | doc@4 | strict@4 | canon@4 | alias@4 | doc@10 | strict@10 | canon@10 | alias@10 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name in ("fixed", "adaptive", "adaptive_onnx"):
        res = results[name]
        o = res["metrics"]["overall"]
        lines.append(
            f"| {name} | {res['mean_pool']} | "
            f"{o['doc@4']} | {o['strict@4']} | {o['canonical@4']} | {o['alias@4']} | "
            f"{o['doc@10']} | {o['strict@10']} | {o['canonical@10']} | {o['alias@10']} |"
        )
    lines += [
        "",
        "## Table-20 subset",
        "",
        "| mode | doc@4 | strict@4 | alias@4 | doc@10 | strict@10 | alias@10 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name in ("fixed", "adaptive", "adaptive_onnx"):
        t = results[name]["metrics"]["table_20"]
        lines.append(
            f"| {name} | {t['doc@4']} | {t['strict@4']} | {t['alias@4']} | "
            f"{t['doc@10']} | {t['strict@10']} | {t['alias@10']} |"
        )
    lines += [
        "",
        "## Complexity distribution (147 positives)",
        "",
        "| mode | simple | normal | complex |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for name in ("fixed", "adaptive", "adaptive_onnx"):
        c = results[name]["complexity_counts"]
        lines.append(f"| {name} | {c.get('simple', 0)} | {c.get('normal', 0)} | {c.get('complex', 0)} |")
    lines += [
        "",
        "## Delta vs fixed (overall)",
        "",
        "| mode | Δdoc@4 | Δstrict@4 | Δalias@4 | Δdoc@10 | Δstrict@10 | Δalias@10 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    base = results["fixed"]["metrics"]["overall"]
    for name in ("adaptive", "adaptive_onnx"):
        cur = results[name]["metrics"]["overall"]
        deltas = []
        for key in ("doc@4", "strict@4", "alias@4", "doc@10", "strict@10", "alias@10"):
            deltas.append(f"{round((cur[key] - base[key]) * 100, 2):+} pp")
        lines.append(f"| {name} | " + " | ".join(deltas) + " |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--pools", type=Path, default=DEFAULT_POOLS)
    parser.add_argument("--torch-scores", type=Path, default=DEFAULT_TORCH)
    parser.add_argument("--onnx-scores", type=Path, required=True)
    parser.add_argument("--doc-map", type=Path, default=DEFAULT_DOC_MAP)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--dedup-mode", default="path")
    args = parser.parse_args()
    gold = {r["id"]: r for r in _load_jsonl(args.gold)}
    pools = {r["id"]: r for r in _load_jsonl(args.pools) if r.get("ok")}
    torch_scores = {
        r["id"]: r for r in _load_jsonl(args.torch_scores) if r.get("ok")
    }
    onnx_scores = {
        r["id"]: r for r in _load_jsonl(args.onnx_scores) if r.get("ok")
    }
    doc_map = load_doc_map(args.doc_map)
    budgets = {"simple": 8, "normal": 12, "complex": 20}
    results = {
        "fixed": evaluate_mode(
            gold, pools, torch_scores, doc_map,
            mode="fixed", budgets=budgets, top_k=args.top_k,
            alpha=args.alpha, dedup_mode=args.dedup_mode,
        ),
        "adaptive": evaluate_mode(
            gold, pools, torch_scores, doc_map,
            mode="adaptive", budgets=budgets, top_k=args.top_k,
            alpha=args.alpha, dedup_mode=args.dedup_mode,
        ),
        "adaptive_onnx": evaluate_mode(
            gold, pools, onnx_scores, doc_map,
            mode="adaptive", budgets=budgets, top_k=args.top_k,
            alpha=args.alpha, dedup_mode=args.dedup_mode,
        ),
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    report = _render_report(results)
    (args.out_dir / "AB_REPORT.md").write_text(report, encoding="utf-8")
    compact = {
        name: {k: v for k, v in res.items() if k != "selected_ids"}
        for name, res in results.items()
    }
    (args.out_dir / "ab_summary.json").write_text(
        json.dumps(compact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
