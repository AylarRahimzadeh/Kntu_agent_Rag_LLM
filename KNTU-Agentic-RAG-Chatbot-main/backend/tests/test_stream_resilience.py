# -*- coding: utf-8 -*-
"""#6: first-token watchdog and stream fallback observability."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from agentic_v2 import pipeline  # noqa: E402
from services import generation_service, llm_client, observability, rag_service  # noqa: E402


class _Response:
    status_code = 200

    def __init__(self, lines):
        self._lines = lines

    async def aread(self):
        return b""

    async def aiter_lines(self):
        for line in self._lines:
            if isinstance(line, tuple) and line[0] == "sleep":
                await asyncio.sleep(line[1])
                continue
            yield line


class _StreamCtx:
    def __init__(self, response):
        self.response = response

    async def __aenter__(self):
        return self.response

    async def __aexit__(self, *exc):
        return False


class _FakeClient:
    def __init__(self, lines):
        self.lines = lines

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def stream(self, method, url, **kwargs):
        return _StreamCtx(_Response(self.lines))


def _sse(content):
    return "data: " + json.dumps({"choices": [{"delta": {"content": content}}]})


def test_first_token_timeout_raises_reason(monkeypatch):
    monkeypatch.setattr(config, "LLM_FIRST_TOKEN_TIMEOUT_SECONDS", 0.05)
    lines = [("sleep", 0.5), _sse("دیر"), "data: [DONE]"]
    monkeypatch.setattr(
        llm_client.httpx, "AsyncClient", lambda *a, **k: _FakeClient(lines)
    )

    async def run():
        async for _ in llm_client.stream_chat(
            [{"role": "user", "content": "x"}],
            temperature=0,
            max_tokens=10,
        ):
            pass

    with pytest.raises(llm_client.LLMUnavailable) as exc_info:
        asyncio.run(run())
    assert getattr(exc_info.value, "reason", None) == "first_token_timeout"
    assert "first token timed out" in str(exc_info.value)


def test_first_token_watchdog_does_not_cut_later_tokens(monkeypatch):
    monkeypatch.setattr(config, "LLM_FIRST_TOKEN_TIMEOUT_SECONDS", 0.05)
    lines = [
        _sse("الف"),
        ("sleep", 0.12),
        _sse("ب"),
        "data: [DONE]",
    ]
    monkeypatch.setattr(
        llm_client.httpx, "AsyncClient", lambda *a, **k: _FakeClient(lines)
    )

    async def run():
        parts = []
        async for token in llm_client.stream_chat(
            [{"role": "user", "content": "x"}],
            temperature=0,
            max_tokens=10,
        ):
            parts.append(token)
        return parts

    assert asyncio.run(run()) == ["الف", "ب"]


def test_first_token_timeout_zero_disables_watchdog(monkeypatch):
    monkeypatch.setattr(config, "LLM_FIRST_TOKEN_TIMEOUT_SECONDS", 0)
    lines = [("sleep", 0.08), _sse("بعد"), "data: [DONE]"]
    monkeypatch.setattr(
        llm_client.httpx, "AsyncClient", lambda *a, **k: _FakeClient(lines)
    )

    async def run():
        parts = []
        async for token in llm_client.stream_chat(
            [{"role": "user", "content": "x"}],
            temperature=0,
            max_tokens=10,
        ):
            parts.append(token)
        return parts

    assert asyncio.run(run()) == ["بعد"]


def _counter(name):
    return observability.snapshot()["counters"].get(name, 0)


def test_pipeline_records_first_token_timeout_counter(monkeypatch):
    async def fake_stream(*args, **kwargs):
        raise llm_client.LLMUnavailable(
            "first token timed out", reason="first_token_timeout"
        )
        yield ""  # pragma: no cover - makes this an async generator

    monkeypatch.setattr(pipeline.llm_client, "stream_chat", fake_stream)
    before = _counter("stream_first_token_timeout")

    async def run():
        async for _ in pipeline._stream_chat(
            [{"role": "user", "content": "x"}],
            temperature=0,
            max_tokens=10,
        ):
            pass

    with pytest.raises(llm_client.LLMUnavailable):
        asyncio.run(run())
    assert _counter("stream_first_token_timeout") == before + 1


def test_rag_service_empty_stream_fallback_counter(monkeypatch):
    async def empty_stream(*args, **kwargs):
        if False:  # pragma: no cover - async generator
            yield ""
        return

    async def fake_nonstream(*args, **kwargs):
        return "پاسخ جایگزین"

    monkeypatch.setattr(generation_service, "stream_generate", empty_stream)
    monkeypatch.setattr(generation_service, "generate_nonstream", fake_nonstream)
    monkeypatch.setattr(
        rag_service.settings_service, "load_settings", lambda: {"temperature": 0}
    )
    before = _counter("stream_empty_fallback")

    async def run():
        events = []
        async for event in rag_service._generate_events(
            "سوال",
            [{"excerpt": "منبع"}],
            None,
            stream=True,
        ):
            events.append(event)
        return events

    events = asyncio.run(run())
    final = next(payload for kind, payload in events if kind == "final")
    assert final["answer"] == "پاسخ جایگزین"
    assert _counter("stream_empty_fallback") == before + 1
