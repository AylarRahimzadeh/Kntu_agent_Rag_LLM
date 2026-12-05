"""Read-only SQLAlchemy/SQLite instrumentation (Phase 0 of the SQLite roadmap).

Purpose: observe connection-pool usage and transaction/statement duration on
the *existing* code path without changing behaviour, SQL, PRAGMAs or pool
settings. Listeners only read timings and counters; every callback is wrapped
so an instrumentation bug can never break a request.

What it records
---------------
* pool checkout / checkin events and ``pool.checkedout()`` high-water marks;
* transaction begin → commit/rollback durations (including implicit BEGIN);
* per-statement duration and the slowest statements (SQL prefix only — never
  bound parameters, to avoid leaking chat text);
* currently-open transactions with their age, so a caller can assert that no
  write transaction was open while RAG/LLM ran.

How to read it
--------------
``snapshot()`` is safe from any thread and is consumed by the Phase-0 harness
(``project-audit/phase0/phase0_baseline.py``). There is intentionally no HTTP
endpoint: exposing DB internals over the API would be a behaviour change.

Configuration (environment, read at import time)
------------------------------------------------
DB_METRICS_ENABLED   default ``1``; ``0`` detaches the listeners.
DB_METRICS_SLOW_MS   default ``200``; statements/transactions above this are
                     logged at WARNING with a truncated SQL prefix.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, Optional

logger = logging.getLogger("kntu.db")

_ENABLED_DEFAULT = os.environ.get("DB_METRICS_ENABLED", "1").strip().lower()
ENABLED = _ENABLED_DEFAULT not in ("0", "false", "no", "off")
SLOW_MS = float(os.environ.get("DB_METRICS_SLOW_MS", "200"))

_MAX_SLOW = 50
_MAX_TX_SAMPLES = 5000
_SQL_PREFIX = 220

_lock = threading.Lock()
_tls = threading.local()

_stats: Dict[str, float] = {
    "statements": 0,
    "statement_ms_total": 0.0,
    "statement_ms_max": 0.0,
    "slow_statements": 0,
    "transactions": 0,
    "tx_ms_total": 0.0,
    "tx_ms_max": 0.0,
    "slow_transactions": 0,
    "checkouts": 0,
    "checkins": 0,
    "checkedout_max": 0,
}
_tx_samples: Deque[float] = deque(maxlen=_MAX_TX_SAMPLES)
_slow_sql: Deque[Dict[str, Any]] = deque(maxlen=_MAX_SLOW)
_open_tx: Dict[int, Dict[str, Any]] = {}
_attached: set[int] = set()


def _one_line(sql: str) -> str:
    text = " ".join((sql or "").split())
    return text[:_SQL_PREFIX]


def _percentile(values: list[float], p: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (len(ordered) - 1) * (p / 100.0)
    low, high = int(rank), min(int(rank) + 1, len(ordered) - 1)
    weight = rank - low
    return round(ordered[low] * (1 - weight) + ordered[high] * weight, 2)


def _checkedout(engine: Any) -> Optional[int]:
    pool = getattr(engine, "pool", None)
    if pool is None:
        return None
    fn = getattr(pool, "checkedout", None)
    if fn is None:
        return None
    try:
        return int(fn())
    except Exception:  # noqa: BLE001 — metrics must never raise
        return None


def _conn_key(conn: Any) -> int:
    """Stable key for a Connection *or* a raw DBAPI connection."""
    target = getattr(conn, "connection", None)
    dbapi = getattr(target, "dbapi_connection", None)
    if dbapi is None:
        dbapi = getattr(conn, "dbapi_connection", None)
    return id(dbapi if dbapi is not None else conn)


def _drop_open_tx(dbapi_connection: Any) -> None:
    try:
        with _lock:
            _open_tx.pop(_conn_key(dbapi_connection), None)
    except Exception:  # noqa: BLE001
        pass


def attach(engine: Any) -> None:
    """Register listeners on ``engine`` once. No-op when disabled."""
    if not ENABLED or id(engine) in _attached:
        return
    _attached.add(id(engine))

    from sqlalchemy import event

    @event.listens_for(engine, "checkout")
    def _on_checkout(dbapi_connection, connection_record, connection_proxy) -> None:
        try:
            current = _checkedout(engine)
            with _lock:
                _stats["checkouts"] += 1
                if current is not None and current > _stats["checkedout_max"]:
                    _stats["checkedout_max"] = current
        except Exception:  # noqa: BLE001
            pass

    @event.listens_for(engine, "checkin")
    def _on_checkin(dbapi_connection, connection_record) -> None:
        try:
            current = _checkedout(engine)
            key = _conn_key(dbapi_connection)
            with _lock:
                _stats["checkins"] += 1
                if current is not None and current > _stats["checkedout_max"]:
                    _stats["checkedout_max"] = current
                # A connection returned to the pool cannot still own a
                # transaction; drop any entry kept open by a Session that was
                # GC'd instead of closed (observed on /stream in Phase 0).
                _open_tx.pop(key, None)
        except Exception:  # noqa: BLE001
            pass

    @event.listens_for(engine, "begin")
    def _on_begin(conn) -> None:
        try:
            with _lock:
                _open_tx[_conn_key(conn)] = {
                    "started": time.perf_counter(),
                    "thread": threading.current_thread().name,
                }
        except Exception:  # noqa: BLE001
            pass

    def _finish_tx(conn, outcome: str) -> None:
        try:
            with _lock:
                info = _open_tx.pop(_conn_key(conn), None)
                if info is None:
                    return
                ms = (time.perf_counter() - info["started"]) * 1000.0
                _stats["transactions"] += 1
                _stats["tx_ms_total"] += ms
                _stats["tx_ms_max"] = max(_stats["tx_ms_max"], ms)
                _tx_samples.append(ms)
                slow = ms >= SLOW_MS
                if slow:
                    _stats["slow_transactions"] += 1
                    thread_name = info["thread"]
                else:
                    thread_name = ""
            if slow:
                logger.warning(
                    "db_tx_slow outcome=%s duration_ms=%.1f thread=%s open_txs=%d",
                    outcome, ms, thread_name, snapshot().get("open_transactions"),
                )
        except Exception:  # noqa: BLE001
            pass

    @event.listens_for(engine, "commit")
    def _on_commit(conn) -> None:
        _finish_tx(conn, "commit")

    @event.listens_for(engine, "rollback")
    def _on_rollback(conn) -> None:
        _finish_tx(conn, "rollback")

    @event.listens_for(engine, "close")
    def _on_close(conn) -> None:
        _drop_open_tx(conn)

    @event.listens_for(engine, "before_cursor_execute")
    def _before_execute(conn, cursor, statement, parameters, context, executemany) -> None:
        try:
            _tls.stmt_started = time.perf_counter()
        except Exception:  # noqa: BLE001
            pass

    @event.listens_for(engine, "after_cursor_execute")
    def _after_execute(conn, cursor, statement, parameters, context, executemany) -> None:
        started = getattr(_tls, "stmt_started", None)
        if started is None:
            return
        _tls.stmt_started = None
        try:
            ms = (time.perf_counter() - started) * 1000.0
            with _lock:
                _stats["statements"] += 1
                _stats["statement_ms_total"] += ms
                _stats["statement_ms_max"] = max(_stats["statement_ms_max"], ms)
                slow = ms >= SLOW_MS
                if slow:
                    _stats["slow_statements"] += 1
                    entry = {
                        "duration_ms": round(ms, 1),
                        "sql": _one_line(statement),
                        "thread": threading.current_thread().name,
                    }
                    _slow_sql.append(entry)
            if slow:
                logger.warning(
                    "db_stmt_slow duration_ms=%.1f sql=%s", ms, _one_line(statement)
                )
        except Exception:  # noqa: BLE001
            pass


def snapshot(engine: Any = None) -> Dict[str, Any]:
    """Return a point-in-time copy of the counters (thread-safe)."""
    now = time.perf_counter()
    with _lock:
        stats = dict(_stats)
        samples = list(_tx_samples)
        slow_sql = list(_slow_sql)
        open_txs = [
            {
                "age_ms": round((now - info["started"]) * 1000.0, 1),
                "thread": info["thread"],
            }
            for info in _open_tx.values()
        ]
    pool_info: Dict[str, Any] = {}
    if engine is not None:
        pool = getattr(engine, "pool", None)
        if pool is not None:
            pool_info = {
                "class": type(pool).__name__,
                "size": getattr(pool, "size", lambda: None)(),
                "overflow": getattr(pool, "overflow", lambda: None)(),
                "checkedout": _checkedout(engine),
                "timeout": getattr(pool, "_timeout", None),
            }
    return {
        "enabled": ENABLED,
        "slow_threshold_ms": SLOW_MS,
        "statements": int(stats["statements"]),
        "statement_ms_avg": round(
            stats["statement_ms_total"] / stats["statements"], 2
        ) if stats["statements"] else 0.0,
        "statement_ms_max": round(stats["statement_ms_max"], 1),
        "slow_statements": int(stats["slow_statements"]),
        "transactions": int(stats["transactions"]),
        "tx_ms_avg": round(stats["tx_ms_total"] / stats["transactions"], 2)
        if stats["transactions"] else 0.0,
        "tx_ms_max": round(stats["tx_ms_max"], 1),
        "tx_ms_p95": _percentile(samples, 95),
        "slow_transactions": int(stats["slow_transactions"]),
        "open_transactions": len(open_txs),
        "open_transaction_ages_ms": sorted(
            (t["age_ms"] for t in open_txs), reverse=True
        )[:10],
        "checkouts": int(stats["checkouts"]),
        "checkins": int(stats["checkins"]),
        "checkedout_max": int(stats["checkedout_max"]),
        "slow_sql": slow_sql[-10:],
        "pool": pool_info,
        "sampled_at": time.time(),
    }


def reset() -> None:
    """Clear counters (used between baseline scenarios)."""
    with _lock:
        for key in _stats:
            _stats[key] = 0
        _stats["statement_ms_total"] = 0.0
        _stats["tx_ms_total"] = 0.0
        _tx_samples.clear()
        _slow_sql.clear()
        _open_tx.clear()
    try:
        _tls.stmt_started = None
    except Exception:  # noqa: BLE001
        pass
