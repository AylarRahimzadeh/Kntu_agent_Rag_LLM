"""Bounded read/write lock for the serving engine (D1).

Searches are read-only against the live engine; re-indexing, settings changes
and document uploads mutate it.  With a plain ``RLock`` every search — including
the ``/health`` probe — queues behind every other search, which is what the
2026-12-12 engine load test measured (p99 health > 2 s, throughput flat at
~1.75 rps from 1 to 20 concurrent callers).

This lock allows up to ``max_readers`` concurrent readers, keeps writers
exclusive, and gives waiting writers priority so a rebuild cannot starve behind
a steady stream of searches.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Iterator


class ReadWriteLock:
    """Reader/writer lock with a bounded number of concurrent readers."""

    def __init__(self, max_readers: int = 4) -> None:
        self._cond = threading.Condition(threading.Lock())
        self._readers = 0
        self._writer_active = False
        self._waiting_writers = 0
        self._max_readers = max(1, int(max_readers))

    @property
    def readers(self) -> int:
        return self._readers

    @property
    def writer_active(self) -> bool:
        return self._writer_active

    @contextmanager
    def read(self) -> Iterator[None]:
        with self._cond:
            while (
                self._writer_active
                or self._waiting_writers > 0
                or self._readers >= self._max_readers
            ):
                self._cond.wait()
            self._readers += 1
        try:
            yield
        finally:
            with self._cond:
                self._readers -= 1
                if self._readers == 0:
                    self._cond.notify_all()

    @contextmanager
    def write(self) -> Iterator[None]:
        with self._cond:
            self._waiting_writers += 1
            try:
                while self._writer_active or self._readers > 0:
                    self._cond.wait()
            finally:
                self._waiting_writers -= 1
            self._writer_active = True
        try:
            yield
        finally:
            with self._cond:
                self._writer_active = False
                self._cond.notify_all()
