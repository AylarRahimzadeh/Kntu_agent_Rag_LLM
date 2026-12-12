# -*- coding: utf-8 -*-
"""Retrieval quality snapshot / A-B overlap check for the live engine.

The D1 redeploy changes how many rerank passes run per turn.  Before flipping
``DUAL_RETRIEVAL_ENGINE_RERANK`` we compare the *same* questions against a
pre-D1 snapshot and report overlap@10 (chunk ids).

Usage:
    # capture a snapshot (default: new file next to the baseline)
    python testing/engine_quality_snapshot.py --out testing/reports/x/after.json

    # compare the live engine against a saved baseline
    python testing/engine_quality_snapshot.py --baseline testing/reports/d1d2_engine_20261212/baseline_sources.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = (
    ROOT / "testing" / "reports" / "d1d2_engine_20261212" / "baseline_sources.json"
)
QUESTIONS = (
    "شرایط فارغ‌التحصیلی در شیوه‌نامه اجرایی آموزش چیست؟",
    "حداقل واحد لازم برای فارغ‌التحصیلی کارشناسی چقدر است؟",
    "مدت مجاز تحصیل در دوره کارشناسی پیوسته چند نیمسال است؟",
    "الحاقیه دستورالعمل دکتری پژوهش محور چه تاریخ تصویب و اجرایی دارد؟",
    "آیین‌نامه استخدامی اعضای هیئت علمی چه شرایطی دارد؟",
    "تبصره ماده ۴۳ شیوه‌نامه اجرایی آموزش چه می‌گوید؟",
    "شرایط انتقالی و مهمانی دانشجویان چیست؟",
    "نحوه اعتراض به نتایج امتحانات چگونه است؟",
    "حداقل معدل برای مشروط نشدن چقدر است؟",
    "شرایط پذیرش دانشجوی دکتری بدون آزمون چیست؟",
    "آیین‌نامه پوشش و انضباطی دانشجویان چه می‌گوید؟",
    "نحوه درخواست مرخصی تحصیلی چگونه است؟",
)
TOP_K = 12
OVERLAP_AT = 10


def _headers(api_key: str) -> Dict[str, str]:
    headers = {
        "Accept": "application/json",
        "ngrok-skip-browser-warning": "true",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


async def _snapshot(base_url: str, api_key: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(
        base_url=base_url,
        headers=_headers(api_key),
        timeout=180.0,
        follow_redirects=True,
    ) as client:
        for question in QUESTIONS:
            response = await client.post(
                "/search",
                json={"question": question, "top_k": TOP_K, "agent_mode": "rag"},
            )
            response.raise_for_status()
            sources = response.json().get("sources") or []
            rows.append(
                {
                    "question": question,
                    "sources": [
                        {
                            "doc_id": source.get("doc_id"),
                            "chunk_id": source.get("chunk_id"),
                            "score": source.get("score"),
                            "status": source.get("status"),
                        }
                        for source in sources
                    ],
                }
            )
    return rows


def _ids(row: Dict[str, Any]) -> List[str]:
    ids = []
    for source in row.get("sources") or []:
        value = source.get("chunk_id") or source.get("doc_id")
        if value:
            ids.append(str(value))
    return ids


def compare(
    baseline: List[Dict[str, Any]], current: List[Dict[str, Any]]
) -> Dict[str, Any]:
    by_question = {row["question"]: row for row in current}
    overlaps = []
    for row in baseline:
        question = row["question"]
        gold = _ids(row)[:OVERLAP_AT]
        live = _ids(by_question.get(question, {}))[:OVERLAP_AT]
        if not gold:
            continue
        hits = len(set(gold) & set(live))
        overlaps.append({"question": question, "overlap": hits / len(gold)})
    mean = sum(item["overlap"] for item in overlaps) / len(overlaps) if overlaps else 0.0
    worst = sorted(overlaps, key=lambda item: item["overlap"])[:3]
    return {
        "questions": len(overlaps),
        "overlap_at_10_mean": round(mean, 4),
        "worst": worst,
    }


async def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url", default=os.environ.get("RAG_REMOTE_URL", "").rstrip("/")
    )
    parser.add_argument(
        "--api-key", default=os.environ.get("RAG_REMOTE_API_KEY", "")
    )
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    if not args.base_url:
        print(json.dumps({"status": "BLOCKED", "reason": "RAG_REMOTE_URL is empty"}))
        return 2

    rows = await _snapshot(args.base_url, args.api_key)
    result: Dict[str, Any] = {"questions": len(rows)}
    if args.baseline and args.baseline.is_file():
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        result["baseline"] = str(args.baseline)
        result.update(compare(baseline, rows))
    print(json.dumps(result, ensure_ascii=False, indent=2))

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"saved {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
