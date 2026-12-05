"""Bounded admission + per-user rate limit for chat turns.

Why: each chat turn holds one DB connection for the whole retrieval/generation
window. Without a cap, a burst of concurrent turns exhausts SQLAlchemy's pool,
waits 30s, and on Windows can take down the Uvicorn accept loop (finding F1).
This module admits at most ``CHAT_MAX_CONCURRENCY`` turns, queues the rest with
a bounded wait, and returns a controlled 503/429 instead of a 500/timeout.

Kept dependency-free (only FastAPI's HTTPException) so it can be unit-tested.
"""

from __future__ import annotations

import asyncio
import time
from typing import Dict, List, Optional

from fastapi import HTTPException

import config
from services import observability

_semaphore: Optional[asyncio.Semaphore] = None
_rate_lock: Optional[asyncio.Lock] = None
_user_windows: Dict[str, List[float]] = {}
_active = 0
_waiting = 0


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(max(1, config.CHAT_MAX_CONCURRENCY))
    return _semaphore


def _get_rate_lock() -> asyncio.Lock:
    global _rate_lock
    if _rate_lock is None:
        _rate_lock = asyncio.Lock()
    return _rate_lock


async def _check_rate(username: str) -> None:
    limit = int(config.CHAT_RATE_LIMIT_PER_MINUTE)
    if limit <= 0:
        return
    now = time.monotonic()
    async with _get_rate_lock():
        window = _user_windows.setdefault(username, [])
        cutoff = now - 60.0
        while window and window[0] < cutoff:
            window.pop(0)
        if len(window) >= limit:
            retry_after = max(1, int(60.0 - (now - window[0])))
            observability.incr("chat_429")
            raise HTTPException(
                status_code=429,
                detail="تعداد درخواست‌های شما در یک دقیقه بیش از حد مجاز است؛ کمی بعد دوباره تلاش کنید.",
                headers={"Retry-After": str(retry_after)},
            )
        window.append(now)


async def acquire(username: str) -> None:
    """Rate-limit, then wait for a chat slot or raise a controlled error."""
    global _active, _waiting
    await _check_rate(username)
    sem = _get_semaphore()
    _waiting += 1
    started = time.perf_counter()
    try:
        await asyncio.wait_for(
            sem.acquire(), timeout=max(0.1, config.CHAT_QUEUE_TIMEOUT_SECONDS)
        )
    except asyncio.TimeoutError as exc:
        observability.incr("chat_503")
        raise HTTPException(
            status_code=503,
            detail="ظرفیت پاسخ‌دهی در حال حاضر تکمیل است؛ لطفاً چند لحظه بعد دوباره تلاش کنید.",
            headers={"Retry-After": "5"},
        ) from exc
    finally:
        _waiting = max(0, _waiting - 1)
    _active += 1
    observability.log_stage("queue", time.perf_counter() - started)


def release() -> None:
    global _active
    _active = max(0, _active - 1)
    _get_semaphore().release()


def stats() -> Dict[str, int]:
    return {
        "active": _active,
        "waiting": _waiting,
        "max_concurrency": max(1, int(config.CHAT_MAX_CONCURRENCY)),
    }
