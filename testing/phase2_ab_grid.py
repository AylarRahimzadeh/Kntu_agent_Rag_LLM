# -*- coding: utf-8 -*-
"""Grid-evaluate Phase 2 selection rules on cached pools + rerank scores.

No API calls are made: it reuses ``rerank_scores.jsonl`` from
``phase2_rerank_collect.py`` and scores every combination of pool depth,
node-boost alpha, and exact-dedup policy with the frozen node-aware metrics.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.node_aware_metrics import (  # noqa: E402
    load_doc_map,
    load_jsonl,
    source_hit_modes,
)
from testing.phase2_node_utils import (  # noqa: E402
    extract_node_intent,
    node_match_score,
    select_topk,
)

DEFAULT_GOLD = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)


def _int_list(text: str) -> List[int]:
    return [int(x) for x in text.split(",") if x.strip()]


def _float_list(text: str) -> List[float]:
    return [float(x) for x in text.split(",") if x.strip()]


def evaluate_combo(
    records: Dict[str, Dict[str, Any]],
    pools: Dict[str, Dict[str, Any]],
    scores: Dict[str, Dict[str, Any]],
    doc_map: Dict[str, str],
    *,
    pool_limit: int,
    alpha: float,
    dedup_mode: str,
) -> Dict[str, Any]:
    counts = {
        group: {"n": 0, "doc_hit": 0, "node_strict": 0, "node_canonical": 0, "node_alias": 0}
        for group in ("overall", "table_20", "non_table_147")
    }
    for qid, record in records.items():
        if not record.get("relevant"):
            continue
        pool = pools.get(qid)
        scored = scores.get(qid)
        if not pool or not scored:
            continue
        intent = extract_node_intent(record["question"])
        candidates = []
        sources = list(pool.get("sources") or [])[:pool_limit]
        score_values = list(scored.get("scores") or [])[:pool_limit]
        for source, score in zip(sources, score_values):
            candidate = dict(source)
            boost = node_match_score(candidate, intent) if alpha else 0.0
            candidate["_rank_score"] = float(score) + alpha * boost
            candidates.append(candidate)
        candidates.sort(key=lambda s: s["_rank_score"], reverse=True)
        selected = select_topk(
            candidates,
            10,
            dedup_text=dedup_mode in ("text", "both"),
            dedup_path=dedup_mode in ("path", "both"),
        )
        modes = source_hit_modes(
            record,
            source_docs=[s.get("doc_id") for s in selected],
            source_paths=[s.get("node_path") for s in selected],
            doc_map=doc_map,
        )
        group_name = "table_20" if record.get("table_based") else "non_table_147"
        for group in ("overall", group_name):
            bucket = counts[group]
            bucket["n"] += 1
            bucket["doc_hit"] += int(bool(modes["doc_hit"]))
            bucket["node_strict"] += int(modes["node_hit_strict"] is True)
            bucket["node_canonical"] += int(modes["node_hit_canonical"] is True)
            bucket["node_alias"] += int(modes["node_hit_alias"] is True)
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pools-dir", type=Path, required=True)
    parser.add_argument("--rerank-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--depths", default="10,16,20,24,32,40")
    parser.add_argument("--alphas", default="0,0.05,0.1,0.2")
    parser.add_argument("--dedup-modes", default="none,text,path,both")
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    args = parser.parse_args()

    records = {row["id"]: row for row in load_jsonl(args.gold)}
    pools = {
        row["id"]: row
        for row in load_jsonl(args.pools_dir / "items.jsonl")
        if row.get("ok")
    }
    scores = {
        row["id"]: row
        for row in load_jsonl(args.rerank_dir / "rerank_scores.jsonl")
        if row.get("ok")
    }
    doc_map = load_doc_map()
    rows = []
    for depth in _int_list(args.depths):
        for alpha in _float_list(args.alphas):
            for dedup in [x for x in args.dedup_modes.split(",") if x]:
                metrics = evaluate_combo(
                    records,
                    pools,
                    scores,
                    doc_map,
                    pool_limit=depth,
                    alpha=alpha,
                    dedup_mode=dedup,
                )
                rows.append(
                    {
                        "depth": depth,
                        "alpha": alpha,
                        "dedup": dedup,
                        "metrics": metrics,
                    }
                )
    rows.sort(
        key=lambda row: (
            row["metrics"]["overall"]["node_alias"],
            row["metrics"]["overall"]["node_strict"],
            row["metrics"]["overall"]["doc_hit"],
        ),
        reverse=True,
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "grid.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "| depth | alpha | dedup | doc@10 | strict@10 | canon@10 | alias@10 | table alias |",
        "| ---: | ---: | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows[:40]:
        o = row["metrics"]["overall"]
        t = row["metrics"]["table_20"]
        lines.append(
            f"| {row['depth']} | {row['alpha']} | {row['dedup']} | "
            f"{o['doc_hit']} | {o['node_strict']} | {o['node_canonical']} | "
            f"{o['node_alias']} | {t['node_alias']} |"
        )
    (args.out_dir / "grid.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
