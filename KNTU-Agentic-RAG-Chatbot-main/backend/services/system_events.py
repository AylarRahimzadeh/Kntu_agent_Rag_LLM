"""
System Events — degradation/fallback visibility for the admin panel.

Whenever any arm of the pipeline degrades (a fusion level falls back, a search
arm fails, the LLM endpoint drops, the engine is unreachable, ...) the event is
recorded here IN ADDITION to the backend log, so the admin can see it live on
the settings page (`GET /api/admin/system-events`) and fix the root cause
early — per the operator-visibility requirement.

In-memory ring buffer (last 100 events), reset on backend restart — these are
operational signals, not an audit log. Every `record()` also emits a WARNING
to the backend console so the uvicorn log stays the source of truth.
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

_MAX_EVENTS = 100
_events: "deque[Dict[str, Any]]" = deque(maxlen=_MAX_EVENTS)
_lock = threading.Lock()


def record(code: str, message: str, *, level: str = "warning") -> None:
    """Record a degradation event (and mirror it as a log WARNING).

    Args:
        code:    Stable machine code, e.g. "rerank_fallback_rrf",
                 "search_condensed_failed", "generation_offline".
        message: Human-readable Persian description shown to the admin.
        level:   "warning" | "error" — drives the badge colour in the panel.
    """
    event = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "code": code,
        "message": message,
    }
    with _lock:
        _events.append(event)
    logger.warning("[system-event:%s] %s", code, message)


def list_events(limit: int = 50) -> List[Dict[str, Any]]:
    """Most-recent-first list of recorded events."""
    with _lock:
        items = list(_events)
    return list(reversed(items))[: max(1, limit)]


def clear() -> int:
    """Drop all events (admin acknowledged them). Returns how many were cleared."""
    with _lock:
        n = len(_events)
        _events.clear()
    return n
