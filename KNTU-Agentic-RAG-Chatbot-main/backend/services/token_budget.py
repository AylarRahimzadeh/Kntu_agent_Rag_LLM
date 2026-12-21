"""Per-turn token budget, daily quota and usage accounting.

The AI provider does not always return a usage block (notably on concurrent SSE
streams), so the admission layer uses a **conservative** character-based
estimator for Persian (default 1.6 chars/token, matching prompt_contract.json
for the live prompts). A turn reserves
``CHAT_MAX_INPUT_TOKENS + CHAT_MAX_OUTPUT_TOKENS`` before the LLM call and is
settled to the provider-reported usage when available, otherwise to the
conservative estimate.

This is separate from ``gemini_rate_limiter``: that limiter reserves the shared
Gemini key's RPM/TPM for PDF conversion only, not for chat.
"""

from __future__ import annotations

import asyncio
import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError

import config
from database import SessionLocal
from models import ChatMessage, ChatSession, TokenUsageDaily

logger = logging.getLogger(__name__)

_lock: Optional[asyncio.Lock] = None
_day: Optional[str] = None
_used: Dict[str, int] = {}
_reserved: Dict[str, int] = {}


def estimate_tokens(text: Any) -> int:
    """Conservative token estimate for Persian text."""
    value = str(text or "")
    if not value:
        return 0
    ratio = max(0.5, float(config.TOKEN_ESTIMATE_CHARS_PER_TOKEN))
    return max(1, math.ceil(len(value) / ratio))


def usage_payload(
    finish_state: Optional[Dict[str, Any]],
    *,
    prompt_estimate: int,
    answer: str,
    model: str,
) -> Dict[str, Any]:
    """Build the final usage block, preferring provider-reported counts.

    ``llm_client`` stores the endpoint's ``usage`` object in ``finish_state``
    when it is present (non-streaming responses, and streaming servers that
    emit a usage chunk). Any missing half falls back to the conservative
    estimator and the block is marked ``estimated``.
    """
    provider = {}
    if isinstance(finish_state, dict):
        raw = finish_state.get("usage")
        if isinstance(raw, dict):
            provider = raw
    try:
        prompt_tokens = int(provider.get("prompt_tokens") or 0)
    except (TypeError, ValueError):
        prompt_tokens = 0
    try:
        completion_tokens = int(provider.get("completion_tokens") or 0)
    except (TypeError, ValueError):
        completion_tokens = 0
    estimated = prompt_tokens <= 0 or completion_tokens <= 0
    if prompt_tokens <= 0:
        prompt_tokens = int(prompt_estimate or 0)
    if completion_tokens <= 0:
        completion_tokens = estimate_tokens(answer)
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "model": model,
        "estimated": estimated,
    }


_BOUNDARIES = (
    "\n\n",
    "\n",
    ". ",
    "؟ ",
    "? ",
    "! ",
    "؛ ",
    "; ",
    "، ",
    ", ",
    " ",
)


def trim_text_to_budget(
    text: Any,
    max_tokens: int,
    counter,
    *,
    boundaries=_BOUNDARIES,
) -> str:
    """Longest prefix of ``text`` that fits ``max_tokens`` per ``counter``.

    Unlike a raw ``text[:max_chars]`` slice, the cut prefers the last safe
    boundary (paragraph, newline, sentence punctuation, then whitespace) so a
    hard-cap fallback does not split a word or sentence mid-way. Falls back to
    the binary-searched character cut only when no boundary exists.
    """
    value = str(text or "")
    cap = int(max_tokens)
    if not value or cap <= 0:
        return ""
    if counter(value) <= cap:
        return value
    lo, hi = 0, len(value)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if counter(value[:mid]) <= cap:
            lo = mid
        else:
            hi = mid - 1
    cut = lo
    if cut <= 0:
        return ""
    prefix = value[:cut]
    if cut >= len(value):
        return prefix
    min_keep = max(1, int(cut * 0.6))
    boundary_cut = None
    for separator in boundaries:
        idx = prefix.rfind(separator)
        if idx >= min_keep:
            boundary_cut = idx + len(separator)
            break
    if boundary_cut is None:
        # Even a weak boundary is better than cutting inside a word.
        idx = prefix.rfind(" ")
        if idx > 0:
            boundary_cut = idx
    if boundary_cut is not None:
        candidate = prefix[:boundary_cut].rstrip()
        if candidate and counter(candidate) <= cap:
            return candidate
    return prefix


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _seconds_to_reset() -> int:
    now = datetime.now(timezone.utc)
    next_midnight = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(1, int((next_midnight - now).total_seconds()))


def preload_committed_usage(db, username: str) -> int:
    """Committed token usage for this user today (assistant rows).

    Called by the turn-preparation service inside its own short Session, before
    the Session is released. The live chat path no longer calls this while
    holding a request transaction.
    """
    try:
        total = (
            db.query(
                func.coalesce(
                    func.sum(
                        func.coalesce(ChatMessage.prompt_tokens, 0)
                        + func.coalesce(ChatMessage.completion_tokens, 0)
                    ),
                    0,
                )
            )
            .join(ChatSession, ChatSession.id == ChatMessage.session_id)
            .filter(
                ChatSession.username == username,
                func.date(ChatMessage.created_at) == _today(),
            )
            .scalar()
        )
        return int(total or 0)
    except Exception:  # noqa: BLE001 — accounting must never break a chat turn
        logger.warning(
            "token usage preload failed for %s; counting today's committed usage as 0",
            username,
            exc_info=True,
        )
        return 0


# Backwards-compatible name for any external caller of the old private helper.
_db_usage = preload_committed_usage


def _get_lock() -> asyncio.Lock:
    global _lock
    if _lock is None:
        _lock = asyncio.Lock()
    return _lock


def _roll_day() -> None:
    global _day
    today = _today()
    if _day != today:
        _day = today
        _used.clear()
        _reserved.clear()


def _quota_error() -> HTTPException:
    return HTTPException(
        status_code=429,
        detail=(
            "سهمیهٔ توکن امروز شما تکمیل شده است؛ فردا دوباره تلاش کنید "
            "یا با مسئول آموزش تماس بگیرید."
        ),
        headers={"Retry-After": str(_seconds_to_reset())},
    )


def _reserve_db(username: str, amount: int, committed_usage: int) -> int:
    """Atomic shared reservation in `token_usage_daily` (multi-worker safe)."""
    quota = int(config.CHAT_DAILY_TOKEN_QUOTA)
    day = _today()
    for _attempt in range(3):
        db = SessionLocal()
        try:
            query = db.query(TokenUsageDaily).filter(
                TokenUsageDaily.username == username,
                TokenUsageDaily.day == day,
            )
            if quota > 0:
                query = query.filter(
                    TokenUsageDaily.used_tokens
                    + TokenUsageDaily.reserved_tokens
                    + amount
                    <= quota
                )
            updated = query.update(
                {
                    TokenUsageDaily.reserved_tokens:
                        TokenUsageDaily.reserved_tokens + amount,
                    TokenUsageDaily.updated_at: datetime.now(timezone.utc),
                },
                synchronize_session=False,
            )
            if updated:
                db.commit()
                return amount

            exists = (
                db.query(TokenUsageDaily.username)
                .filter(
                    TokenUsageDaily.username == username,
                    TokenUsageDaily.day == day,
                )
                .first()
            )
            if exists is not None:
                db.rollback()
                raise _quota_error()

            db.add(
                TokenUsageDaily(
                    username=username,
                    day=day,
                    used_tokens=max(0, int(committed_usage or 0)),
                    reserved_tokens=amount,
                )
            )
            try:
                db.commit()
                return amount
            except IntegrityError:
                db.rollback()  # another worker created the row; retry update
                continue
        finally:
            db.close()
    raise _quota_error()


def _settle_db(username: str, reserved: int, actual: int) -> None:
    day = _today()
    reserved_amount = max(0, int(reserved))
    actual_amount = max(0, int(actual))
    for _attempt in range(3):
        db = SessionLocal()
        try:
            updated = (
                db.query(TokenUsageDaily)
                .filter(
                    TokenUsageDaily.username == username,
                    TokenUsageDaily.day == day,
                )
                .update(
                    {
                        TokenUsageDaily.reserved_tokens: case(
                            (
                                TokenUsageDaily.reserved_tokens >= reserved_amount,
                                TokenUsageDaily.reserved_tokens - reserved_amount,
                            ),
                            else_=0,
                        ),
                        TokenUsageDaily.used_tokens:
                            TokenUsageDaily.used_tokens + actual_amount,
                        TokenUsageDaily.updated_at: datetime.now(timezone.utc),
                    },
                    synchronize_session=False,
                )
            )
            if updated:
                db.commit()
                return
            # The day rolled over or the row was never created.
            db.add(
                TokenUsageDaily(
                    username=username,
                    day=day,
                    used_tokens=actual_amount,
                    reserved_tokens=0,
                )
            )
            try:
                db.commit()
                return
            except IntegrityError:
                db.rollback()
                continue
        finally:
            db.close()


async def reserve(username: str, amount: int, committed_usage: int = 0) -> int:
    """Reserve a conservative token amount for one turn.

    ``committed_usage`` is preloaded from the DB by the caller (short Session)
    so this function never touches a connection while holding the lock. It is
    only applied when this user's counter has not been initialised for the
    current day.

    Phase 5: with ``TOKEN_QUOTA_BACKEND=db`` the counter lives in
    ``token_usage_daily`` and the reservation is one atomic SQL update, so it is
    enforced across worker processes. The default ``memory`` backend keeps the
    original single-process behaviour.

    Raises 429 when the daily quota (committed + in-flight reservations) would
    be exceeded. Returns the reserved amount so it can be settled later.
    """
    amount = max(1, int(amount))
    if config.TOKEN_QUOTA_BACKEND == "db":
        return _reserve_db(username, amount, committed_usage)
    async with _get_lock():
        _roll_day()
        if username not in _used:
            _used[username] = max(0, int(committed_usage or 0))
        quota = int(config.CHAT_DAILY_TOKEN_QUOTA)
        current = _used.get(username, 0) + _reserved.get(username, 0)
        if quota > 0 and current + amount > quota:
            raise _quota_error()
        _reserved[username] = _reserved.get(username, 0) + amount
        return amount


async def settle(username: str, reserved: int, actual: int) -> None:
    """Release the reservation and add the actual usage to today's counter."""
    if config.TOKEN_QUOTA_BACKEND == "db":
        _settle_db(username, reserved, actual)
        return
    async with _get_lock():
        _roll_day()
        _reserved[username] = max(0, _reserved.get(username, 0) - max(0, int(reserved)))
        _used[username] = _used.get(username, 0) + max(0, int(actual))


def usage_from_result(
    usage: Optional[Dict[str, Any]], question: str, answer: str
) -> Dict[str, Any]:
    """Normalise provider usage, falling back to conservative estimates."""
    raw = usage or {}
    prompt = int(raw.get("prompt_tokens") or 0)
    completion = int(raw.get("completion_tokens") or 0)
    estimated = bool(raw.get("estimated", True))
    if prompt <= 0:
        prompt = estimate_tokens(question)
        estimated = True
    if completion <= 0:
        completion = estimate_tokens(answer)
        estimated = True
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "model": raw.get("model") or config.LMSTUDIO_MODEL,
        "estimated": estimated,
        "total_tokens": prompt + completion,
    }
