# -*- coding: utf-8 -*-
"""C1 calibration + threshold sweep on a B2 run.

Reads ``c1_sufficiency.json`` (assessment per item) and ``items.jsonl`` (B2
decisions) from a run directory, then reports:
- C1 mapped-decision confusion (sufficient->answer, partial->clarify, none->decline)
- ECE/Brier for the binary "should answer" score
- threshold sweep for EVIDENCE_SUFFICIENCY_MIN_CONFIDENCE
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

THRESHOLDS = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)


def ece(pairs, bins=10):
    buckets = defaultdict(list)
    for p, y in pairs:
        p = max(0.0, min(1.0, float(p)))
        b = min(bins - 1, int(p * bins))
        buckets[b].append((p, y))
    n = len(pairs)
    out = 0.0
    table = []
    for b in sorted(buckets):
        vals = buckets[b]
        conf = sum(p for p, _ in vals) / len(vals)
        acc = sum(y for _, y in vals) / len(vals)
        out += len(vals) / n * abs(acc - conf)
        table.append({"bin": b, "n": len(vals), "mean_score": round(conf, 4), "accuracy": round(acc, 4)})
    return round(out, 4), table


def brier(pairs):
    return round(sum((max(0.0, min(1.0, p)) - y) ** 2 for p, y in pairs) / len(pairs), 4)


def map_level(level: str) -> str:
    return {"sufficient": "answer", "partial": "clarify", "none": "decline"}.get(level, "unknown")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    run = args.run
    c1 = json.loads((run / "c1_sufficiency.json").read_text(encoding="utf-8"))
    items = {
        json.loads(line)["id"]: json.loads(line)
        for line in (run / "items.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    rows = c1.get("rows") or []
    pairs_binary = []
    mapped = []
    for row in rows:
        expected = row.get("expected")
        level = row.get("level")
        conf = float(row.get("confidence") or 0.0)
        # binary "should answer" probability from chosen-level confidence
        p_answer = conf if level == "sufficient" else (1.0 - conf)
        pairs_binary.append((p_answer, 1.0 if expected == "answer" else 0.0))
        decided = map_level(level)
        mapped.append({"id": row.get("id"), "expected": expected, "level": level, "confidence": conf, "decided": decided})

    e, rel = ece(pairs_binary)
    br = brier(pairs_binary)
    counts = Counter(r["level"] for r in rows)
    pos = [r for r in mapped if r["expected"] == "answer"]
    neg = [r for r in mapped if r["expected"] == "decline"]
    base = {
        "items": len(rows),
        "level_counts": dict(counts),
        "positives": len(pos),
        "negatives": len(neg),
        "false_answer": sum(1 for r in neg if r["decided"] == "answer") / len(neg) if neg else None,
        "false_decline": sum(1 for r in pos if r["decided"] == "decline") / len(pos) if pos else None,
        "partial_on_positives": sum(1 for r in pos if r["decided"] == "clarify") / len(pos) if pos else None,
        "binary_ece": e,
        "binary_brier": br,
        "binary_reliability": rel,
    }

    sweeps = []
    for t in THRESHOLDS:
        decisions = []
        for row in mapped:
            item = items.get(row["id"], {})
            original = item.get("policy_decision", "clarify")
            if row["confidence"] < t or row["level"] == "unknown":
                d = original
            else:
                d = row["decided"]
            decisions.append({**row, "effective": d})
        p = [r for r in decisions if r["expected"] == "answer"]
        n = [r for r in decisions if r["expected"] == "decline"]
        sweeps.append({
            "min_confidence": t,
            "decision_accuracy": round(sum(1 for r in decisions if r["effective"] == r["expected"]) / len(decisions), 4),
            "false_answer_rate": round(sum(1 for r in n if r["effective"] == "answer") / len(n), 4) if n else None,
            "false_decline_rate": round(sum(1 for r in p if r["effective"] == "decline") / len(p), 4) if p else None,
            "clarify_rate_on_positives": round(sum(1 for r in p if r["effective"] == "clarify") / len(p), 4) if p else None,
        })

    out = {
        "run": str(run),
        "prompt": c1.get("prompt"),
        "base": base,
        "threshold_sweep": sweeps,
        "note": "Binary label is expected answer vs decline; p_answer=confidence for sufficient, 1-confidence for partial/none. Proxy label, not human evidence sufficiency.",
    }
    out_path = args.out or (run / "c1_calibration.json")
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
