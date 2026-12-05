"""Summarise JMeter JTL (CSV) files: percentiles, throughput, error rate.

Usage:
    python testing/scripts/jtl_stats.py testing/jmeter/results/J01.jtl ...

Writes <jtl>.summary.json next to each file and prints a markdown table.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def pct(sorted_values, q: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    idx = (len(sorted_values) - 1) * q
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return float(sorted_values[lo])
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (idx - lo)


def summarise(path: Path) -> dict:
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[row["label"]].append(row)

    out = {"file": str(path), "samples": len(rows), "labels": {}}

    all_elapsed = []
    t0 = None
    t1 = None
    total_errors = 0
    for label, rs in groups.items():
        elapsed = sorted(int(r["elapsed"]) for r in rs)
        errs = sum(1 for r in rs if r["success"].lower() != "true")
        total_errors += errs
        for r in rs:
            ts = int(r["timeStamp"])
            t0 = ts if t0 is None else min(t0, ts)
            t1 = ts if t1 is None else max(t1, ts + int(r["elapsed"]))
        all_elapsed.extend(elapsed)
        span = max(1, (max(int(r["timeStamp"]) + int(r["elapsed"]) for r in rs)
                       - min(int(r["timeStamp"]) for r in rs)) / 1000.0)
        out["labels"][label] = {
            "count": len(rs),
            "errors": errs,
            "error_pct": round(100.0 * errs / len(rs), 2),
            "mean_ms": round(statistics.fmean(elapsed), 1),
            "min_ms": elapsed[0],
            "p50_ms": round(pct(elapsed, 0.50), 1),
            "p90_ms": round(pct(elapsed, 0.90), 1),
            "p95_ms": round(pct(elapsed, 0.95), 1),
            "p99_ms": round(pct(elapsed, 0.99), 1),
            "max_ms": elapsed[-1],
            "throughput_rps": round(len(rs) / span, 2),
        }

    all_elapsed.sort()
    overall_span = max(1, ((t1 or 0) - (t0 or 0)) / 1000.0)
    out["overall"] = {
        "count": len(rows),
        "errors": total_errors,
        "error_pct": round(100.0 * total_errors / len(rows), 2) if rows else 0.0,
        "p50_ms": round(pct(all_elapsed, 0.50), 1),
        "p90_ms": round(pct(all_elapsed, 0.90), 1),
        "p95_ms": round(pct(all_elapsed, 0.95), 1),
        "p99_ms": round(pct(all_elapsed, 0.99), 1),
        "max_ms": all_elapsed[-1] if all_elapsed else 0,
        "throughput_rps": round(len(rows) / overall_span, 2),
    }
    return out


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    for name in argv:
        path = Path(name)
        if not path.exists():
            print(f"MISSING {path}")
            continue
        summary = summarise(path)
        path.with_suffix(".summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\n## {path.name}")
        print("| label | n | err% | p50 | p90 | p95 | p99 | max | rps |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for label, s in summary["labels"].items():
            print(
                f"| {label} | {s['count']} | {s['error_pct']} | {s['p50_ms']} | "
                f"{s['p90_ms']} | {s['p95_ms']} | {s['p99_ms']} | {s['max_ms']} | "
                f"{s['throughput_rps']} |"
            )
        o = summary["overall"]
        print(
            f"| **TOTAL** | {o['count']} | {o['error_pct']} | {o['p50_ms']} | "
            f"{o['p90_ms']} | {o['p95_ms']} | {o['p99_ms']} | {o['max_ms']} | "
            f"{o['throughput_rps']} |"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
