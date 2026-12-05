from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
sys.path.insert(0, str(BACKEND))

from database import SessionLocal  # noqa: E402
from models import ChatMessage, ChatSession  # noqa: E402

DEFAULT_QUESTION = "مدت مجاز تحصیل در دوره کارشناسی پیوسته چند نیمسال است؟"
DEFAULT_LEVELS = [1, 2, 4, 8]
DEFAULT_DURATION = 60
REQUEST_TIMEOUT = 240.0
HISTORY = [
    ("user", "من دانشجوی کارشناسی مهندسی برق هستم."),
    ("assistant", "سلام! در خدمتم؛ درباره مقررات آموزشی چه سؤالی دارید؟"),
    ("user", "درباره سنوات مجاز تحصیل سؤال دارم."),
    ("assistant", "بپرسید؛ بر اساس شیوه‌نامه اجرایی آموزش پاسخ می‌دهم."),
]


def percentile(values: list[float], p: float) -> float | None:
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


def create_sessions(levels: list[int]) -> dict[str, list[int]]:
    db = SessionLocal()
    created: dict[str, list[int]] = {}
    try:
        for level in levels:
            ids = []
            for index in range(level):
                session = ChatSession(username="student", title=f"capacity-{level}-{index + 1}")
                db.add(session)
                db.flush()
                ids.append(session.id)
                for role, content in HISTORY:
                    db.add(ChatMessage(session_id=session.id, role=role, content=content))
            created[str(level)] = ids
        db.commit()
    finally:
        db.close()
    return created


def cleanup_sessions(created: dict[str, list[int]]) -> None:
    ids = [session_id for values in created.values() for session_id in values]
    if not ids:
        return
    db = SessionLocal()
    try:
        db.query(ChatMessage).filter(ChatMessage.session_id.in_(ids)).delete(synchronize_session=False)
        db.query(ChatSession).filter(ChatSession.id.in_(ids)).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


async def run_worker(
    client: httpx.AsyncClient,
    session_id: int,
    deadline: float,
    question: str,
    results: list,
) -> None:
    while time.perf_counter() < deadline:
        started = time.perf_counter()
        try:
            response = await client.post(
                "/api/chat/query",
                headers={"X-Demo-User": "student"},
                json={"question": question, "session_id": session_id, "agent_mode": "rag"},
                timeout=REQUEST_TIMEOUT,
            )
            elapsed = time.perf_counter() - started
            payload = (
                response.json()
                if response.headers.get("content-type", "").startswith("application/json")
                else {}
            )
            answer = payload.get("answer") or ""
            results.append(
                {
                    "ok": response.status_code == 200,
                    "status": response.status_code,
                    "latency_s": elapsed,
                    "mock": bool(payload.get("mock")),
                    "sources": len(payload.get("sources") or []),
                    "answer_chars": len(answer),
                    "offline_fallback": (
                        "تولید پاسخ" in answer and "در دسترس نیست" in answer
                    ),
                    "error": None,
                }
            )
        except Exception as exc:  # noqa: BLE001
            results.append(
                {
                    "ok": False,
                    "status": None,
                    "latency_s": time.perf_counter() - started,
                    "mock": None,
                    "sources": 0,
                    "answer_chars": 0,
                    "error": f"{type(exc).__name__}: {str(exc)[:200]}",
                }
            )


async def run_level(level: int, sessions: list[int], question: str, duration: int, base: str) -> dict:
    results: list[dict] = []
    deadline = time.perf_counter() + duration
    limits = httpx.Limits(max_connections=level + 5, max_keepalive_connections=level + 5)
    async with httpx.AsyncClient(base_url=base, limits=limits) as client:
        started = time.perf_counter()
        await asyncio.gather(
            *[
                run_worker(client, session_id, deadline, question, results)
                for session_id in sessions
            ]
        )
        wall = time.perf_counter() - started

    valid = [r for r in results if r["ok"] and not r["mock"] and r["answer_chars"] > 0]
    latencies = [r["latency_s"] for r in valid]
    errors = [r for r in results if not r["ok"]]
    mocks = [r for r in results if r["ok"] and r["mock"]]
    empty = [r for r in results if r["ok"] and r["answer_chars"] == 0 and not r["mock"]]
    return {
        "level": level,
        "wall_s": round(wall, 2),
        "requests": len(results),
        "valid": len(valid),
        "http_errors": len(errors),
        "mock_responses": len(mocks),
        "empty_answers": len(empty),
        "offline_fallbacks": sum(1 for r in valid if r.get("offline_fallback")),
        "throughput_rps": round(len(valid) / wall, 3) if wall else 0,
        "p50_s": percentile(latencies, 50),
        "p95_s": percentile(latencies, 95),
        "p99_s": percentile(latencies, 99),
        "min_s": round(min(latencies), 3) if latencies else None,
        "max_s": round(max(latencies), 3) if latencies else None,
        "mean_sources": round(sum(r["sources"] for r in valid) / len(valid), 2) if valid else 0,
        "errors_sample": [r["error"] for r in errors if r["error"]][:3],
        "raw": results,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="Real-mode (non-mock) chat capacity test.")
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--question", default=DEFAULT_QUESTION)
    parser.add_argument("--levels", default="1,2,4,8")
    parser.add_argument("--duration", type=int, default=DEFAULT_DURATION)
    args = parser.parse_args()
    levels = [int(item) for item in args.levels.split(",") if item.strip()]

    created = create_sessions(levels)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = ROOT / "testing" / "reports" / f"capacity_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "base": args.base,
        "question": args.question,
        "duration_s": args.duration,
        "levels": [],
    }
    try:
        for level in levels:
            print(f"\n=== concurrency {level} ===", flush=True)
            data = await run_level(
                level, created[str(level)], args.question, args.duration, args.base
            )
            summary["levels"].append(data)
            print(
                f"requests={data['requests']} valid={data['valid']} errors={data['http_errors']} "
                f"mock={data['mock_responses']} empty={data['empty_answers']} "
                f"offline={data['offline_fallbacks']} "
                f"throughput={data['throughput_rps']} req/s "
                f"p50={data['p50_s']}s p95={data['p95_s']}s p99={data['p99_s']}s",
                flush=True,
            )
    finally:
        cleanup_sessions(created)

    output = out_dir / "results.json"
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nreport: {output}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
