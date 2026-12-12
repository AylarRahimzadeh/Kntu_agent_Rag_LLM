# -*- coding: utf-8 -*-
"""Engine-level load test (D2, retrieval-real / generation-excluded).

Talks to the remote engine's ``/search`` only — no LLM generation — so it can
run while LM Studio is offline.  For each concurrency level it reports:

* request throughput and p50/p95/p99 latency,
* HTTP/transport error rate,
* ``/health`` latency sampled in the background (D1's "health p99 < 50 ms"),
* source counts (a 0-source answer usually means a retrieval problem).

Usage:
    python testing/engine_load.py --levels 1,5,10,20 --duration 12
    python testing/engine_load.py --base-url ... --api-key ... --json-out x.json

Defaults come from ``RAG_REMOTE_URL`` / ``RAG_REMOTE_API_KEY``; with no URL the
run is BLOCKED (exit 2), never faked.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_QUESTIONS = (
    "شرایط فارغ‌التحصیلی در شیوه‌نامه اجرایی آموزش چیست؟",
    "حداقل واحد لازم برای فارغ‌التحصیلی کارشناسی چقدر است؟",
    "مدت مجاز تحصیل در دوره کارشناسی پیوسته چند نیمسال است؟",
    "الحاقیه دستورالعمل دکتری پژوهش محور چه تاریخ تصویب و اجرایی دارد؟",
    "آیین‌نامه استخدامی اعضای هیئت علمی چه شرایطی دارد؟",
    "تبصره ماده ۴۳ شیوه‌نامه اجرایی آموزش چه می‌گوید؟",
    "شرایط انتقالی و مهمانی دانشجویان چیست؟",
    "نحوه اعتراض به نتایج امتحانات چگونه است؟",
)


def percentile(values: List[float], p: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 3)
    rank = (len(ordered) - 1) * (p / 100.0)
    low, high = math.floor(rank), math.ceil(rank)
    if low == high:
        return round(ordered[low], 3)
    weight = rank - low
    return round(ordered[low] * (1 - weight) + ordered[high] * weight, 3)


def _headers(api_key: str) -> Dict[str, str]:
    headers = {
        "Accept": "application/json",
        "ngrok-skip-browser-warning": "true",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


async def _worker(
    client: httpx.AsyncClient,
    deadline: float,
    questions: List[str],
    offset: int,
    results: List[Dict[str, Any]],
) -> None:
    index = offset
    while time.perf_counter() < deadline:
        question = questions[index % len(questions)]
        index += 1
        started = time.perf_counter()
        try:
            response = await client.post(
                "/search",
                json={"question": question, "agent_mode": "rag"},
                timeout=120.0,
            )
            elapsed = time.perf_counter() - started
            ok = response.status_code == 200
            body: Dict[str, Any] = {}
            if ok:
                try:
                    body = response.json()
                except ValueError:
                    ok = False
            results.append(
                {
                    "ok": ok,
                    "status": response.status_code,
                    "latency_s": elapsed,
                    "sources": len(body.get("sources") or []),
                    "mock": bool(body.get("mock")),
                    "error": None,
                }
            )
        except Exception as exc:  # noqa: BLE001 — counted, not raised
            results.append(
                {
                    "ok": False,
                    "status": None,
                    "latency_s": time.perf_counter() - started,
                    "sources": 0,
                    "mock": None,
                    "error": f"{type(exc).__name__}: {str(exc)[:200]}",
                }
            )


async def _health_sampler(
    client: httpx.AsyncClient,
    stop: asyncio.Event,
    samples: List[Dict[str, Any]],
) -> None:
    while not stop.is_set():
        started = time.perf_counter()
        try:
            response = await client.get("/health", timeout=10.0)
            samples.append(
                {
                    "latency_s": time.perf_counter() - started,
                    "status": response.status_code,
                }
            )
        except Exception as exc:  # noqa: BLE001
            samples.append(
                {
                    "latency_s": time.perf_counter() - started,
                    "status": None,
                    "error": f"{type(exc).__name__}: {str(exc)[:120]}",
                }
            )
        try:
            await asyncio.wait_for(stop.wait(), timeout=0.5)
        except asyncio.TimeoutError:
            pass


async def _run_level(
    base_url: str,
    api_key: str,
    level: int,
    duration: float,
    questions: List[str],
) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    health: List[Dict[str, Any]] = []
    stop = asyncio.Event()
    limits = httpx.Limits(
        max_connections=level + 4, max_keepalive_connections=level + 4
    )
    async with httpx.AsyncClient(
        base_url=base_url,
        headers=_headers(api_key),
        timeout=180.0,
        follow_redirects=True,
        limits=limits,
    ) as client:
        sampler = asyncio.create_task(_health_sampler(client, stop, health))
        started = time.perf_counter()
        deadline = started + duration
        await asyncio.gather(
            *[
                _worker(client, deadline, questions, offset, results)
                for offset in range(level)
            ]
        )
        wall = time.perf_counter() - started
        stop.set()
        await sampler

    ok = [r for r in results if r["ok"]]
    latencies = [r["latency_s"] for r in ok]
    errors = [r for r in results if not r["ok"]]
    health_latencies = [
        sample["latency_s"] for sample in health if sample.get("status") == 200
    ]
    return {
        "level": level,
        "wall_s": round(wall, 2),
        "requests": len(results),
        "ok": len(ok),
        "errors": len(errors),
        "error_rate": round(len(errors) / len(results), 4) if results else 0.0,
        "error_sample": [r["error"] for r in errors if r.get("error")][:3],
        "throughput_rps": round(len(ok) / wall, 3) if wall else 0.0,
        "p50_s": percentile(latencies, 50),
        "p95_s": percentile(latencies, 95),
        "p99_s": percentile(latencies, 99),
        "min_s": round(min(latencies), 3) if latencies else None,
        "max_s": round(max(latencies), 3) if latencies else None,
        "zero_source": sum(1 for r in ok if r["sources"] == 0),
        "mean_sources": (
            round(sum(r["sources"] for r in ok) / len(ok), 2) if ok else 0.0
        ),
        "health_samples": len(health_latencies),
        "health_p50_ms": (
            round(percentile(health_latencies, 50) * 1000, 1)
            if health_latencies
            else None
        ),
        "health_p95_ms": (
            round(percentile(health_latencies, 95) * 1000, 1)
            if health_latencies
            else None
        ),
        "health_p99_ms": (
            round(percentile(health_latencies, 99) * 1000, 1)
            if health_latencies
            else None
        ),
        "health_errors": sum(1 for s in health if s.get("status") != 200),
        "raw": results,
    }


async def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url", default=os.environ.get("RAG_REMOTE_URL", "").rstrip("/")
    )
    parser.add_argument(
        "--api-key", default=os.environ.get("RAG_REMOTE_API_KEY", "")
    )
    parser.add_argument("--levels", default="1,5,10,20")
    parser.add_argument("--duration", type=float, default=12.0)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)

    if not args.base_url:
        print(json.dumps({"status": "BLOCKED", "reason": "RAG_REMOTE_URL is empty"}))
        return 2

    levels = [int(item) for item in args.levels.split(",") if item.strip()]
    questions = list(DEFAULT_QUESTIONS)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = ROOT / "testing" / "reports" / f"engine_load_{stamp}"
    report: Dict[str, Any] = {
        "task": "D2 engine load (retrieval-real, generation-excluded)",
        "base_url": args.base_url,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "duration_s": args.duration,
        "levels": [],
        "status": "RUNNING",
    }

    async with httpx.AsyncClient(
        base_url=args.base_url,
        headers=_headers(args.api_key),
        timeout=180.0,
        follow_redirects=True,
    ) as client:
        health = await client.get("/health", timeout=15.0)
        health.raise_for_status()
        report["engine_health"] = health.json()
        for _ in range(max(0, args.warmup)):
            await client.post(
                "/search",
                json={"question": questions[0], "agent_mode": "rag"},
                timeout=180.0,
            )

    for level in levels:
        print(f"=== concurrency {level} ===", flush=True)
        data = await _run_level(
            args.base_url, args.api_key, level, args.duration, questions
        )
        report["levels"].append(data)
        print(
            f"requests={data['requests']} ok={data['ok']} errors={data['errors']} "
            f"rps={data['throughput_rps']} p50={data['p50_s']}s "
            f"p95={data['p95_s']}s p99={data['p99_s']}s "
            f"health_p99={data['health_p99_ms']}ms",
            flush=True,
        )
        if data["errors"]:
            print(f"  errors: {data['error_sample']}", flush=True)

    report["status"] = "PASS" if all(
        level["error_rate"] == 0 for level in report["levels"]
    ) else "PARTIAL"
    report["finished_at"] = datetime.now(timezone.utc).isoformat()

    out_dir.mkdir(parents=True, exist_ok=True)
    output = args.json_out or (out_dir / "results.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\nreport: {output}", flush=True)
    print(f"status: {report['status']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
