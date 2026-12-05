"""Standalone tests for the in-process observability snapshot (no network)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import observability  # noqa: E402


def main() -> int:
    observability.bind_request("req-test")
    observability.bind_session(42)
    observability.incr("unit_counter", 2)
    observability.record_latency("unit_stage", 0.010)
    observability.record_latency("unit_stage", 0.030)
    observability.record_tokens(10, 5)

    snap = observability.snapshot()
    assert snap["counters"].get("unit_counter") == 2
    assert snap["latencies"]["unit_stage"]["samples"] == 2
    assert snap["latencies"]["unit_stage"]["p50_ms"] == 20.0
    assert snap["tokens"]["prompt"] == 10
    assert snap["tokens"]["completion"] == 5
    assert snap["tokens"]["turns"] == 1
    assert snap["in_flight"]["request_id"] == "req-test"
    assert snap["in_flight"]["session_id"] == 42
    print("all observability tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
