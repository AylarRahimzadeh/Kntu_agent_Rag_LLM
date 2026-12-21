# -*- coding: utf-8 -*-
"""Small dependency-free TTL + LRU cache for hot-path responses.

Single-process and in-memory by design (the deployment model is one uvicorn
worker). Entries expire after ``ttl_seconds`` and the oldest entry is evicted
when ``max_entries`` is exceeded. Callers that mutate cached values must copy
them first (``rag_remote`` deep-copies search responses).
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple

#: Sentinel returned by :meth:`TTLCache.get` on a miss (``None`` is a value).
MISS = object()


class TTLCache:
    def __init__(
        self,
        *,
        ttl_seconds: float = 60.0,
        max_entries: int = 256,
        clock=None,
    ) -> None:
        self._ttl = max(0.0, float(ttl_seconds))
        self._max_entries = max(1, int(max_entries))
        self._clock = clock
        self._data: "OrderedDict[Any, Tuple[float, Any]]" = OrderedDict()
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._expirations = 0

    def _now(self) -> float:
        return float(self._clock()) if self._clock is not None else time.monotonic()

    def get(
        self,
        key: Any,
        *,
        ttl_seconds: Optional[float] = None,
        now: Optional[float] = None,
    ) -> Any:
        ttl = self._ttl if ttl_seconds is None else max(0.0, float(ttl_seconds))
        current = self._now() if now is None else float(now)
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                self._misses += 1
                return MISS
            stored_at, value = entry
            if ttl <= 0 or (current - stored_at) >= ttl:
                del self._data[key]
                self._expirations += 1
                self._misses += 1
                return MISS
            self._data.move_to_end(key)
            self._hits += 1
            return value

    def set(
        self,
        key: Any,
        value: Any,
        *,
        ttl_seconds: Optional[float] = None,
        max_entries: Optional[int] = None,
        now: Optional[float] = None,
    ) -> None:
        ttl = self._ttl if ttl_seconds is None else max(0.0, float(ttl_seconds))
        if ttl <= 0:
            return
        limit = self._max_entries
        if max_entries is not None:
            limit = max(1, int(max_entries))
        current = self._now() if now is None else float(now)
        with self._lock:
            self._data[key] = (current, value)
            self._data.move_to_end(key)
            while len(self._data) > limit:
                self._data.popitem(last=False)
                self._evictions += 1

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "entries": len(self._data),
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "expirations": self._expirations,
                "ttl_seconds": self._ttl,
                "max_entries": self._max_entries,
            }


__all__ = ["MISS", "TTLCache"]
