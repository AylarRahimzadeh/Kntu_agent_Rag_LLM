# -*- coding: utf-8 -*-
"""Turn cached hybrid pools + /rerank scores into a scored retrieval run.

Applies optional node-aware selection rules (score boost, exact dedup) and
writes an ``items.jsonl`` + ``summary.json`` compatible with the Phase 1
production run shape, plus a node-aware scorecard vs the v3 baseline.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.node_aware_metrics import load_doc_map, load_jsonl, source_hit_modes  # noqa: E402
from testing.node_scorecard import (  # noqa: E402
    compare_runs,
    evaluate_run,
    render_markdown,
    DEFAULT_BASELINE,
    DEFAULT_GOLD,
)
from testing.phase2_node_utils import (  # noqa: E402
    extract_node_intent,
    node_match_score,
    select_topk,
)


def build_run(
    *,
    pools_dir: Path,
    rerank_dir: Path,
    out_dir: Path,
    alpha: float,
    dedup_text: bool,
    dedup_path: bool,
    top_k: int,
    pool_limit: int = 0,
) -> Dict[str, Any]:
    pool_items = {
        row["id"]: row for row in load_jsonl(pools_dir / "items.jsonl") if row.get("ok")
    }
    score_items = {
        row["id"]: row
        for row in load_jsonl(rerank_dir / "rerank_scores.jsonl")
        if row.get("ok")
    }
    records = {row["id"]: row for row in load_jsonl(DEFAULT_GOLD)}
    items: List[Dict[str, Any]] = []
    for qid, pool in pool_items.items():
        record = records.get(qid)
        scored = score_items.get(qid)
        if record is None or scored is None:
            continue
        intent = extract_node_intent(record["question"])
        candidates: List[Dict[str, Any]] = []
        sources = list(pool.get("sources") or [])
        scores = list(scored.get("scores") or [])
        if pool_limit and pool_limit > 0:
            sources = sources[:pool_limit]
            scores = scores[:pool_limit]
        for source, score in zip(sources, scores):
            candidate = dict(source)
            raw = float(score)
            boost = node_match_score(candidate, intent) if alpha else 0.0
            candidate["rerank_score"] = raw
            candidate["node_boost"] = round(boost, 4)
            candidate["final_score"] = round(raw + alpha * boost, 6)
            candidates.append(candidate)
        candidates.sort(
            key=lambda s: (
                float(s.get("final_score") or 0.0),
                float(s.get("rerank_score") or 0.0),
            ),
            reverse=True,
        )
        selected = select_topk(
            candidates,
            top_k,
            dedup_text=dedup_text,
            dedup_path=dedup_path,
        )
        items.append(
            {
                "id": qid,
                "category": record.get("category"),
                "ok": True,
                "top": [
                    {
                        "doc_id": s.get("doc_id"),
                        "doc_name": s.get("doc_name"),
                        "chunk_id": s.get("chunk_id"),
                        "node_path": s.get("node_path"),
                        "score": s.get("final_score"),
                        "rerank_score": s.get("rerank_score"),
                        "node_boost": s.get("node_boost"),
                        "retriever": "rerank+node" if alpha else "rerank",
                    }
                    for s in selected
                ],
            }
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "items.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in items) + "\n",
        encoding="utf-8",
    )
    result = evaluate_run(out_dir)
    (out_dir / "summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "scorecard.md").write_text(render_markdown(result), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pools-dir", type=Path, required=True)
    parser.add_argument("--rerank-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--alpha", type=float, default=0.0)
    parser.add_argument("--dedup-text", action="store_true")
    parser.add_argument("--dedup-path", action="store_true")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--pool-limit", type=int, default=0)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    args = parser.parse_args()

    new = build_run(
        pools_dir=args.pools_dir,
        rerank_dir=args.rerank_dir,
        out_dir=args.out_dir,
        alpha=args.alpha,
        dedup_text=args.dedup_text,
        dedup_path=args.dedup_path,
        top_k=args.top_k,
        pool_limit=args.pool_limit,
    )
    baseline = evaluate_run(args.baseline)
    records = {row["id"]: row for row in load_jsonl(DEFAULT_GOLD)}
    diff = compare_runs(new, baseline, records)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "baseline_scorecard.json").write_text(
        json.dumps({"new": new, "baseline": baseline, "diff": diff},
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "scorecard.md").write_text(
        render_markdown(new, baseline, diff), encoding="utf-8"
    )
    print(render_markdown(new, baseline, diff))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
