"""D1: bounded read/write lock used by the serving engine."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.rwlock import ReadWriteLock  # noqa: E402


def test_readers_run_concurrently():
    lock = ReadWriteLock(max_readers=3)
    active = 0
    peak = 0
    guard = threading.Lock()
    release = threading.Event()

    def reader():
        nonlocal active, peak
        with lock.read():
            with guard:
                active += 1
                peak = max(peak, active)
            release.wait(1.0)
            with guard:
                active -= 1

    threads = [threading.Thread(target=reader) for _ in range(3)]
    for thread in threads:
        thread.start()
    time.sleep(0.1)
    assert peak == 3  # three readers inside at once
    release.set()
    for thread in threads:
        thread.join(2.0)
        assert not thread.is_alive()


def test_writer_is_exclusive():
    lock = ReadWriteLock(max_readers=4)
    events: list[str] = []

    def reader():
        with lock.read():
            events.append("r-start")
            time.sleep(0.15)
            events.append("r-end")

    def writer():
        time.sleep(0.03)  # let the reader enter first
        with lock.write():
            events.append("w-start")
            time.sleep(0.05)
            events.append("w-end")

    reader_thread = threading.Thread(target=reader)
    writer_thread = threading.Thread(target=writer)
    reader_thread.start()
    writer_thread.start()
    reader_thread.join(2.0)
    writer_thread.join(2.0)

    assert events == ["r-start", "r-end", "w-start", "w-end"]


def test_reader_limit_is_enforced():
    lock = ReadWriteLock(max_readers=1)
    with lock.read():
        # A second reader must wait while the cap is 1.
        acquired = threading.Event()

        def second():
            with lock.read():
                acquired.set()

        thread = threading.Thread(target=second)
        thread.start()
        time.sleep(0.1)
        assert not acquired.is_set()
    thread.join(2.0)
    assert acquired.is_set()


def test_waiting_writer_blocks_new_readers():
    lock = ReadWriteLock(max_readers=4)
    with lock.read():
        writer_started = threading.Event()

        def writer():
            with lock.write():
                writer_started.set()

        thread = threading.Thread(target=writer)
        thread.start()
        time.sleep(0.1)  # writer is now queued
        reader_done = threading.Event()

        def reader():
            with lock.read():
                reader_done.set()

        reader_thread = threading.Thread(target=reader)
        reader_thread.start()
        time.sleep(0.1)
        assert not reader_done.is_set()  # writer priority
    thread.join(2.0)
    reader_thread.join(2.0)
    assert writer_started.is_set()
    assert reader_done.is_set()
