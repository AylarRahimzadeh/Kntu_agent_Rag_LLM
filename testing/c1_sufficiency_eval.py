# -*- coding: utf-8 -*-
"""C1 measurement: would evidence sufficiency meet the acceptance targets?

Runs the LLM sufficiency classifier over a B2 run's items (question + retrieved
sources) and simulates the enforce policy:

    none      -> decline
    partial   -> clarify
    sufficient-> answer

Reported rates (against B1 expectations):
* false-answer  = negatives classified ``sufficient``
* false-decline = positives classified ``none``
* clarify rate on positives = partial share

Usage:
    python testing/c1_sufficiency_eval.py --run testing/reports/b2_b3_full_20261213
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from agentic_v2 import evidence  # noqa: E402


async def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    items = [
        json.loads(line)
        for line in (args.run / "items.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rows: List[Dict[str, Any]] = []
    for item in items:
        sources = item.get("sources") or []
        if not sources:
            continue
        assessment = await evidence.assess(item["question"], sources)
        await asyncio.sleep(0.2)  # avoid 429 from the local LM server
        rows.append(
            {
                "id": item["id"],
                "category": item["category"],
                "expected": item["expected_decision"],
                "level": assessment.level,
                "confidence": assessment.confidence,
            }
        )
        print(
            f"{item['id']} {item['category']} expected={item['expected_decision']} "
            f"level={assessment.level} conf={assessment.confidence}",
            flush=True,
        )

    positives = [row for row in rows if row["expected"] == "answer"]
    negatives = [row for row in rows if row["expected"] == "decline"]
    false_answer = [row for row in negatives if row["level"] == "sufficient"]
    false_decline = [row for row in positives if row["level"] == "none"]
    partial_pos = [row for row in positives if row["level"] == "partial"]
    partial_neg = [row for row in negatives if row["level"] == "partial"]
    none_pos = [row for row in positives if row["level"] == "none"]
    none_neg = [row for row in negatives if row["level"] == "none"]

    summary = {
        "prompt": {
            **evidence.prompt_metadata(),
            "sha256": evidence.PROMPT_SHA256,
        },
        "items": len(rows),
        "level_counts": dict(Counter(row["level"] for row in rows)),
        "positives": len(positives),
        "negatives": len(negatives),
        "false_answer": len(false_answer),
        "false_answer_rate": round(len(false_answer) / len(negatives), 4) if negatives else None,
        "false_decline": len(false_decline),
        "false_decline_rate": round(len(false_decline) / len(positives), 4) if positives else None,
        # Legacy count kept for backward compatibility; use the explicit
        # *_count / *_rate fields below to avoid confusing total partial (50)
        # with partial on positives (45/125 = 0.36).
        "partial_on_positives": len(partial_pos),
        "partial_on_positives_count": len(partial_pos),
        "partial_on_positives_rate": round(len(partial_pos) / len(positives), 4) if positives else None,
        "partial_on_negatives_count": len(partial_neg),
        "none_on_positives_count": len(none_pos),
        "none_on_positives_rate": round(len(none_pos) / len(positives), 4) if positives else None,
        "none_on_negatives_count": len(none_neg),
        "false_answer_ids": [row["id"] for row in false_answer],
        "false_decline_ids": [row["id"] for row in false_decline],
        "rows": rows,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    out = args.out or (args.run / "c1_sufficiency.json")
    out.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
