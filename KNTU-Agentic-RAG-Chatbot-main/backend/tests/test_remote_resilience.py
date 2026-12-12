# -*- coding: utf-8 -*-
"""D3: remote engine resilience — jittered retry budget, circuit breaker,
shared HTTP clients and fail-fast when the tunnel is down.

No network is touched: the shared clients and the breaker are the units under
test, and ``httpx`` is replaced where a real call would happen.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from services import rag_remote  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    monkeypatch.setattr(config, "RAG_REMOTE_RETRIES", 0)
    monkeypatch.setattr(config, "RAG_REMOTE_BREAKER_THRESHOLD", 2)
    monkeypatch.setattr(config, "RAG_REMOTE_BREAKER_COOLDOWN", 3600.0)
    rag_remote.reset_breaker()
    yield
    rag_remote.reset_breaker()
    rag_remote.close()


class _FailingAsyncClient:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc
        self.calls = 0
        self.is_closed = False

    async def post(self, *args, **kwargs):
        self.calls += 1
        raise self.exc

    async def aclose(self) -> None:
        self.is_closed = True


def _search():
    return asyncio.run(rag_remote.search("سوال", top_k=3))


def test_retry_delay_is_jittered_and_capped(monkeypatch):
    monkeypatch.setattr(config, "RAG_REMOTE_RETRY_BACKOFF", 1.0)
    monkeypatch.setattr(config, "RAG_REMOTE_RETRY_MAX_DELAY", 2.0)
    seen = []

    def fake_uniform(low, high):
        seen.append((low, high))
        return (low + high) / 2

    monkeypatch.setattr(rag_remote.random, "uniform", fake_uniform)

    assert rag_remote._retry_delay(0) == pytest.approx(0.75)  # [0.5, 1.0]
    assert rag_remote._retry_delay(1) == pytest.approx(1.5)   # [1.0, 2.0]
    assert rag_remote._retry_delay(9) == pytest.approx(1.5)   # capped: [1.0, 2.0]
    assert all(0 < low < high for low, high in seen)


def test_breaker_opens_and_half_opens_after_cooldown(monkeypatch):
    monkeypatch.setattr(config, "RAG_REMOTE_BREAKER_COOLDOWN", 3600.0)
    breaker = rag_remote.CircuitBreaker()
    assert breaker.allow()

    breaker.record_failure()
    assert breaker.state == "closed"
    breaker.record_failure()
    assert breaker.state == "open"
    assert not breaker.allow()  # inside the cooldown window

    # After the cooldown the next call is the single half-open probe.
    monkeypatch.setattr(config, "RAG_REMOTE_BREAKER_COOLDOWN", 0.0)
    assert breaker.allow()
    assert breaker.state == "half_open"
    breaker.record_failure()
    assert breaker.state == "open"
    assert breaker.trips == 2


def test_breaker_success_closes_it():
    breaker = rag_remote.CircuitBreaker()
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state == "open"
    breaker.record_success()
    assert breaker.state == "closed"
    assert breaker.failures == 0
    assert breaker.allow()


def test_search_fails_fast_when_breaker_is_open(monkeypatch):
    def explode():
        raise AssertionError("no HTTP call may happen while the breaker is open")

    monkeypatch.setattr(rag_remote, "_async_client", explode)
    rag_remote._BREAKER.record_failure()
    rag_remote._BREAKER.record_failure()

    with pytest.raises(rag_remote.RemoteUnavailable, match="circuit open"):
        _search()


def test_transport_failures_open_the_breaker(monkeypatch):
    client = _FailingAsyncClient(httpx.ConnectError("tunnel down"))
    monkeypatch.setattr(rag_remote, "_async_client", lambda: client)

    with pytest.raises(rag_remote.RemoteUnavailable):
        _search()
    assert rag_remote.breaker_state() == "closed"  # 1 failure, threshold 2

    with pytest.raises(rag_remote.RemoteUnavailable):
        _search()
    assert rag_remote.breaker_state() == "open"

    calls = client.calls
    with pytest.raises(rag_remote.RemoteUnavailable, match="circuit open"):
        _search()
    assert client.calls == calls  # fail fast, no extra request


def test_http_status_errors_do_not_open_the_breaker(monkeypatch):
    request = httpx.Request("POST", "https://example.test/search")
    response = httpx.Response(500, request=request)

    class _StatusClient(_FailingAsyncClient):
        async def post(self, *args, **kwargs):
            self.calls += 1
            raise httpx.HTTPStatusError("boom", request=request, response=response)

    client = _StatusClient(RuntimeError())
    monkeypatch.setattr(rag_remote, "_async_client", lambda: client)

    for _ in range(3):
        with pytest.raises(rag_remote.RemoteUnavailable):
            _search()
    assert rag_remote.breaker_state() == "closed"


def test_sync_client_is_reused(monkeypatch):
    created = []

    class _Client:
        is_closed = False

        def __init__(self, *args, **kwargs):
            created.append(self)

        def close(self):
            self.is_closed = True

    rag_remote.close()
    monkeypatch.setattr(rag_remote.httpx, "Client", _Client)

    first = rag_remote._sync_http_client()
    second = rag_remote._sync_http_client()
    assert first is second
    assert len(created) == 1


def test_async_client_is_reused_per_loop(monkeypatch):
    created = []

    class _Client:
        is_closed = False

        def __init__(self, *args, **kwargs):
            created.append(self)

        async def aclose(self):
            self.is_closed = True

    monkeypatch.setattr(rag_remote.httpx, "AsyncClient", _Client)

    async def run():
        a = rag_remote._async_client()
        b = rag_remote._async_client()
        assert a is b
        await rag_remote.aclose()

    asyncio.run(run())
    assert len(created) == 1
