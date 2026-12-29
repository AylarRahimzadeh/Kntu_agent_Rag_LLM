# -*- coding: utf-8 -*-
"""Compare end-to-end B2/B3 runs (baseline vs phase-1 v3) node-aware."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
import sys

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing.node_aware_metrics import (  # noqa: E402
    load_doc_map,
    load_jsonl,
    source_hit_modes,
)

DEFAULT_FROZEN = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)
DEFAULT_BASELINE = ROOT / "testing" / "reports" / "b2_b3_20261221_valid"
DEFAULT_NEW = (
    ROOT / "testing" / "reports" / "phase1_prod_v3_e2e_all167_20261228"
)


def classify(item: Dict[str, Any]) -> str:
    retrieval = item.get("retrieval") or {}
    if item.get("policy_decision") != "answer":
        return "refused_no_citation"
    if retrieval.get("node_hit") is True:
        return "node_hit"
    if retrieval.get("doc_hit"):
        return "doc_hit_node_miss"
    return "wrong_doc_answered"


def analyze(run_dir: Path, frozen_path: Path, doc_map_path: Path) -> Dict[str, Any]:
    frozen = {r["id"]: r for r in load_jsonl(frozen_path)}
    items = {
        r["id"]: r for r in load_jsonl(run_dir / "items.jsonl") if r.get("ok")
    }
    dm = load_doc_map(doc_map_path)
    positives = [
        (qid, frozen[qid])
        for qid in frozen
        if frozen[qid].get("relevant")
    ]
    buckets = {
        "overall": {"n": 0, "answered": 0, "doc_hit": 0, "node_strict": 0,
                    "node_canonical": 0, "node_alias": 0, "taxonomy": Counter()},
        "table_20": {"n": 0, "answered": 0, "doc_hit": 0, "node_strict": 0,
                     "node_canonical": 0, "node_alias": 0, "taxonomy": Counter()},
        "non_table_147": {"n": 0, "answered": 0, "doc_hit": 0, "node_strict": 0,
                          "node_canonical": 0, "node_alias": 0, "taxonomy": Counter()},
    }
    decision_correct = 0
    binary_correct = 0
    decision_n = 0
    mock_turns = 0
    for qid, record in positives:
        item = items.get(qid)
        if item is None:
            continue
        sources = item.get("sources") or []
        modes = source_hit_modes(
            record,
            source_docs=[s.get("doc_id") for s in sources],
            source_paths=[s.get("node_path") for s in sources],
            doc_map=dm,
        )
        label = classify(item)
        group = "table_20" if record.get("table_based") else "non_table_147"
        for bucket_name in ("overall", group):
            b = buckets[bucket_name]
            b["n"] += 1
            b["answered"] += int(item.get("policy_decision") == "answer")
            b["doc_hit"] += int(bool(modes["doc_hit"]))
            b["node_strict"] += int(modes["node_hit_strict"] is True)
            b["node_canonical"] += int(modes["node_hit_canonical"] is True)
            b["node_alias"] += int(modes["node_hit_alias"] is True)
            b["taxonomy"][label] += 1
        expected = "answer"  # positives only here
        if item.get("policy_decision"):
            decision_n += 1
            decision_correct += int(item["policy_decision"] == expected)
            binary_correct += int((item.get("policy_decision") == "answer") == (expected == "answer"))
        mock_turns += int(bool(item.get("mock")))
    # negatives
    negatives = [
        (qid, frozen[qid])
        for qid in frozen
        if not frozen[qid].get("relevant")
    ]
    neg_declined = 0
    neg_mock = 0
    for qid, _ in negatives:
        item = items.get(qid)
        if item and item.get("ok"):
            neg_declined += int(item.get("policy_decision") == "decline")
            neg_mock += int(bool(item.get("mock")))
    overall = buckets["overall"]
    n = overall["n"]
    summary = {
        "run": str(run_dir),
        "n_positive": n,
        "n_negative": len(negatives),
        "mock_turns": mock_turns + neg_mock,
        "decision_accuracy_positives": round(decision_correct / decision_n, 4) if decision_n else None,
        "positive_answer_rate": round(overall["answered"] / n, 4) if n else None,
        "negative_decline_rate": round(neg_declined / len(negatives), 4) if negatives else None,
        "overall": {
            "n": n,
            "answered": overall["answered"],
            "doc_hit": overall["doc_hit"],
            "node_strict": overall["node_strict"],
            "node_canonical": overall["node_canonical"],
            "node_alias": overall["node_alias"],
            "doc_hit_rate": round(overall["doc_hit"] / n, 4) if n else None,
            "node_strict_rate": round(overall["node_strict"] / n, 4) if n else None,
            "node_canonical_rate": round(overall["node_canonical"] / n, 4) if n else None,
            "node_alias_rate": round(overall["node_alias"] / n, 4) if n else None,
            "node_strict_answered_rate": round(overall["node_strict"] / overall["answered"], 4)
            if overall["answered"] else None,
            "taxonomy": dict(overall["taxonomy"]),
        },
    }
    for group in ("table_20", "non_table_147"):
        b = buckets[group]
        summary[group] = {
            "n": b["n"],
            "answered": b["answered"],
            "doc_hit": b["doc_hit"],
            "node_strict": b["node_strict"],
            "node_canonical": b["node_canonical"],
            "node_alias": b["node_alias"],
            "doc_hit_rate": round(b["doc_hit"] / b["n"], 4) if b["n"] else None,
            "node_strict_rate": round(b["node_strict"] / b["n"], 4) if b["n"] else None,
            "node_canonical_rate": round(b["node_canonical"] / b["n"], 4) if b["n"] else None,
            "node_alias_rate": round(b["node_alias"] / b["n"], 4) if b["n"] else None,
            "taxonomy": dict(b["taxonomy"]),
        }
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--new-run", type=Path, default=DEFAULT_NEW)
    parser.add_argument("--frozen", type=Path, default=DEFAULT_FROZEN)
    parser.add_argument(
        "--doc-map",
        type=Path,
        default=ROOT / "testing/reports/b1_frozen_test_set_20261209/production_doc_map.json",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = {
        "baseline": analyze(args.baseline, args.frozen, args.doc_map),
        "new": analyze(args.new_run, args.frozen, args.doc_map),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
