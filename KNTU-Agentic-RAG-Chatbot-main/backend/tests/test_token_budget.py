"""Standalone tests for token estimation, reservation and quota (no network)."""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from services import token_budget  # noqa: E402


def _reset() -> None:
    token_budget._day = None
    token_budget._used.clear()
    token_budget._reserved.clear()
    token_budget._lock = None


async def test_estimate_and_reservation() -> None:
    original_ratio = config.TOKEN_ESTIMATE_CHARS_PER_TOKEN
    original_quota = config.CHAT_DAILY_TOKEN_QUOTA
    config.TOKEN_ESTIMATE_CHARS_PER_TOKEN = 2.0
    config.CHAT_DAILY_TOKEN_QUOTA = 150
    _reset()
    try:
        assert token_budget.estimate_tokens("abcd") == 2
        assert token_budget.estimate_tokens("") == 0

        # Phase 1: reserve takes preloaded committed usage, not a DB handle.
        first = await token_budget.reserve("test-user", 100, 0)
        try:
            await token_budget.reserve("test-user", 60, 0)
            raise AssertionError("quota should have blocked the second reservation")
        except HTTPException as exc:
            assert exc.status_code == 429, exc.status_code

        await token_budget.settle("test-user", first, 10)
        # 10 used + 60 reserved = 70 <= 150
        second = await token_budget.reserve("test-user", 60, 0)
        await token_budget.settle("test-user", second, 20)
    finally:
        config.TOKEN_ESTIMATE_CHARS_PER_TOKEN = original_ratio
        config.CHAT_DAILY_TOKEN_QUOTA = original_quota
        _reset()


def test_usage_fallback() -> None:
    original = config.TOKEN_ESTIMATE_CHARS_PER_TOKEN
    config.TOKEN_ESTIMATE_CHARS_PER_TOKEN = 2.0
    try:
        usage = token_budget.usage_from_result(None, "abcd", "abcdefgh")
    finally:
        config.TOKEN_ESTIMATE_CHARS_PER_TOKEN = original
    assert usage["prompt_tokens"] == 2
    assert usage["completion_tokens"] == 4
    assert usage["total_tokens"] == 6
    assert usage["estimated"] is True


def test_policy_prompt_respects_input_budget() -> None:
    from agentic_v2 import policy_prompt as pp

    sources = [{"excerpt": "م" * 4000, "node_path": "بخش"} for _ in range(20)]
    messages, kept = pp.build_policy_messages("س" * 2000, sources)
    total = sum(token_budget.estimate_tokens(m.get("content") or "") for m in messages)
    assert kept < len(sources)
    assert total <= config.CHAT_MAX_INPUT_TOKENS + 50, total


def main() -> int:
    original = (
        config.TOKEN_ESTIMATE_CHARS_PER_TOKEN,
        config.CHAT_DAILY_TOKEN_QUOTA,
    )
    try:
        asyncio.run(test_estimate_and_reservation())
        print("ok  test_estimate_and_reservation")
        test_usage_fallback()
        print("ok  test_usage_fallback")
        test_policy_prompt_respects_input_budget()
        print("ok  test_policy_prompt_respects_input_budget")
    finally:
        (
            config.TOKEN_ESTIMATE_CHARS_PER_TOKEN,
            config.CHAT_DAILY_TOKEN_QUOTA,
        ) = original
        _reset()
    print("all token budget tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
