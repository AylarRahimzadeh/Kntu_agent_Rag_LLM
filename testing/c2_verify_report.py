# -*- coding: utf-8 -*-
"""C2: claim-level citation verification over a B2 run (log-only).

Reads ``items.jsonl`` produced by ``testing/b1_real_eval.py`` and asks the LLM
verifier whether each cited claim is supported by its cited source.  Reports
claim/pair counts, status distribution and citation precision
(``supported / (supported + unsupported)``).

No enforcement: the answer is never modified — C2's acceptance requires a
measurement first.

Usage:
    python testing/c2_verify_report.py --run testing/reports/b2_b3_full_20261213 --limit 24
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from agentic_v2 import citation_verifier as cv  # noqa: E402


def load_items(run_dir: Path) -> List[dict]:
    path = run_dir / "items.jsonl"
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


async def verify_items(items: List[dict], verifier) -> Dict[str, Any]:
    statuses = Counter()
    per_item: List[dict] = []
    for item in items:
        sources = item.get("sources") or []
        answer = item.get("answer") or ""
        if not sources or not answer:
            continue
        result = await cv.verify_answer(answer, sources, verifier=verifier)
        for status, count in (result.get("status_counts") or {}).items():
            statuses[status] += count
        per_item.append(
            {
                "id": item["id"],
                "claim_count": result["claim_count"],
                "pair_count": result["pair_count"],
                "status_counts": result["status_counts"],
            }
        )
    supported = statuses.get("supported", 0)
    unsupported = statuses.get("unsupported", 0)
    decided = supported + unsupported
    return {
        "prompt": {
            **cv.prompt_metadata(),
            "sha256": cv.PROMPT_SHA256,
        },
        "items": len(per_item),
        "claims": sum(entry["claim_count"] for entry in per_item),
        "pairs": sum(entry["pair_count"] for entry in per_item),
        "status_counts": dict(statuses),
        "citation_precision": round(supported / decided, 4) if decided else None,
        "verifier": getattr(verifier, "name", "unknown"),
        "per_item": per_item,
    }


async def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    items = load_items(args.run)
    if args.limit:
        items = items[: args.limit]

    verifier = cv.get_verifier("log")
    if verifier is None or isinstance(verifier, cv.NullVerifier):
        print("BLOCKED: no LLM verifier configured (LMSTUDIO_BASE_URL/MODEL)")
        return 2

    report = await verify_items(items, verifier)
    report["run"] = str(args.run)
    print(json.dumps(report, ensure_ascii=False, indent=2))

    out = args.out or (args.run / "c2_verification.json")
    out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
