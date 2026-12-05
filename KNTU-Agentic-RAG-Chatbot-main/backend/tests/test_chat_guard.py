"""Standalone tests for chat admission control (no network, no DB).

Run from the backend directory:

    python tests/test_chat_guard.py
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from services import chat_guard  # noqa: E402


def _reset() -> None:
    chat_guard._semaphore = None
    chat_guard._rate_lock = None
    chat_guard._user_windows.clear()


async def test_queue_limit() -> None:
    config.CHAT_MAX_CONCURRENCY = 2
    config.CHAT_QUEUE_TIMEOUT_SECONDS = 0.15
    config.CHAT_RATE_LIMIT_PER_MINUTE = 0
    _reset()

    await chat_guard.acquire("u")
    await chat_guard.acquire("u")
    try:
        await chat_guard.acquire("u")
        raise AssertionError("third acquire should have timed out")
    except HTTPException as exc:
        assert exc.status_code == 503, exc.status_code

    chat_guard.release()
    await chat_guard.acquire("u")
    chat_guard.release()
    chat_guard.release()


async def test_rate_limit() -> None:
    config.CHAT_MAX_CONCURRENCY = 5
    config.CHAT_QUEUE_TIMEOUT_SECONDS = 1
    config.CHAT_RATE_LIMIT_PER_MINUTE = 2
    _reset()

    await chat_guard.acquire("u")
    chat_guard.release()
    await chat_guard.acquire("u")
    chat_guard.release()
    try:
        await chat_guard.acquire("u")
        raise AssertionError("third request should have been rate-limited")
    except HTTPException as exc:
        assert exc.status_code == 429, exc.status_code
        assert exc.headers and "Retry-After" in exc.headers


def main() -> int:
    original = (
        config.CHAT_MAX_CONCURRENCY,
        config.CHAT_QUEUE_TIMEOUT_SECONDS,
        config.CHAT_RATE_LIMIT_PER_MINUTE,
    )
    try:
        asyncio.run(test_queue_limit())
        print("ok  test_queue_limit")
        asyncio.run(test_rate_limit())
        print("ok  test_rate_limit")
    finally:
        (
            config.CHAT_MAX_CONCURRENCY,
            config.CHAT_QUEUE_TIMEOUT_SECONDS,
            config.CHAT_RATE_LIMIT_PER_MINUTE,
        ) = original
        _reset()
    print("all chat guard tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
