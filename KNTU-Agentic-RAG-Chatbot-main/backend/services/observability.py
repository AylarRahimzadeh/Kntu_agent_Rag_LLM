"""Lightweight in-process observability for the chat path.

Provides:
- request/session correlation via contextvars (structured log lines);
- per-stage latency samples (search / rerank / condense / generation / total);
- counters (requests, success, error, mock, offline, 429/503, tokens);
- a snapshot consumed by the admin metrics endpoint.

This is intentionally dependency-free and single-process. Multi-worker
deployments should export these values to Prometheus/OTel instead.
"""

from __future__ import annotations

import contextvars
import logging
import math
import threading
import time
import uuid
from collections import Counter, defaultdict, deque
from typing import Any, Deque, Dict, List, Optional

logger = logging.getLogger("kntu.observability")

_MAX_SAMPLES = 1000
_request_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "request_id", default=None
)
_session_id: contextvars.ContextVar[Optional[int]] = contextvars.ContextVar(
    "session_id", default=None
)

_lock = threading.Lock()
_counters: Counter = Counter()
_latencies: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=_MAX_SAMPLES))
_token_totals = {"prompt": 0, "completion": 0, "turns": 0}


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


def bind_request(request_id: Optional[str] = None) -> str:
    value = request_id or new_request_id()
    _request_id.set(value)
    return value


def bind_session(session_id: Optional[int]) -> None:
    _session_id.set(session_id)


def get_request_id() -> Optional[str]:
    return _request_id.get()


def get_session_id() -> Optional[int]:
    return _session_id.get()


def incr(name: str, amount: int = 1) -> None:
    with _lock:
        _counters[name] += amount


def record_latency(stage: str, duration_s: float) -> None:
    with _lock:
        _latencies[stage].append(max(0.0, float(duration_s)))


def log_stage(stage: str, duration_s: float, **fields: Any) -> None:
    """Record + emit one structured stage log line."""
    record_latency(stage, duration_s)
    parts = [
        "event=stage",
        f"stage={stage}",
        f"duration_ms={round(duration_s * 1000, 1)}",
        f"request_id={get_request_id() or '-'}",
        f"session_id={get_session_id() or '-'}",
    ]
    for key, value in fields.items():
        if value is not None:
            parts.append(f"{key}={value}")
    logger.info(" ".join(parts))


def record_tokens(prompt: int, completion: int) -> None:
    with _lock:
        _token_totals["prompt"] += max(0, int(prompt))
        _token_totals["completion"] += max(0, int(completion))
        _token_totals["turns"] += 1


def _percentile(values: List[float], p: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0] * 1000, 1)
    rank = (len(ordered) - 1) * (p / 100.0)
    low, high = math.floor(rank), math.ceil(rank)
    if low == high:
        return round(ordered[low] * 1000, 1)
    weight = rank - low
    return round(
        (ordered[low] * (1 - weight) + ordered[high] * weight) * 1000, 1
    )


def snapshot() -> Dict[str, Any]:
    with _lock:
        counters = dict(_counters)
        latencies = {
            stage: {
                "samples": len(samples),
                "p50_ms": _percentile(list(samples), 50),
                "p95_ms": _percentile(list(samples), 95),
                "p99_ms": _percentile(list(samples), 99),
            }
            for stage, samples in _latencies.items()
        }
        tokens = dict(_token_totals)
    return {
        "counters": counters,
        "latencies": latencies,
        "tokens": tokens,
        "in_flight": {
            "request_id": get_request_id(),
            "session_id": get_session_id(),
        },
        "sampled_at": time.time(),
        "note": "in-process, single-worker snapshot; reset on restart",
    }
