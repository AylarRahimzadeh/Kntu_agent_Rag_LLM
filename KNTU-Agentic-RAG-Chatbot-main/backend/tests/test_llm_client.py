# -*- coding: utf-8 -*-
"""Shared LLM transport: unified headers, per-call timeout/retry, streaming."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

import config
from agentic_v2 import citation_verifier as cv
from agentic_v2 import evidence
from agentic_v2 import pipeline as v2
from services import llm_client

MESSAGES = [{"role": "user", "content": "سلام"}]


class _Response:
    def __init__(self, *, status_code=200, data=None, lines=None):
        self.status_code = status_code
        self._data = data or {}
        self._lines = lines or []

    def json(self):
        return self._data

    async def aread(self):
        return b""

    async def aiter_lines(self):
        for line in self._lines:
            yield line


class _StreamCtx:
    def __init__(self, response):
        self.response = response

    async def __aenter__(self):
        return self.response

    async def __aexit__(self, *exc):
        return False


class _FakeClient:
    def __init__(self, *, responses=None, lines=None, timeout=None, calls=None):
        self.responses = responses if responses is not None else []
        self.lines = list(lines or [])
        self.timeout = timeout
        self.calls = calls if calls is not None else []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, **kwargs):
        self.calls.append({"url": url, "timeout": self.timeout, **kwargs})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def stream(self, method, url, **kwargs):
        self.calls.append(
            {"url": url, "timeout": self.timeout, "method": method, **kwargs}
        )
        return _StreamCtx(_Response(lines=self.lines))


def _install(monkeypatch, *, responses=None, lines=None):
    calls = []
    queue = list(responses or [])

    def factory(*args, **kw):
        return _FakeClient(
            responses=queue,
            lines=lines,
            timeout=kw.get("timeout"),
            calls=calls,
        )

    monkeypatch.setattr(llm_client.httpx, "AsyncClient", factory)
    return calls


def test_headers_always_include_ngrok_and_optional_auth(monkeypatch):
    monkeypatch.setattr(config, "LMSTUDIO_API_KEY", "secret")
    h = llm_client.headers()
    assert h["ngrok-skip-browser-warning"] == "true"
    assert h["Authorization"] == "Bearer secret"
    assert h["Content-Type"] == "application/json"

    h_no_auth = llm_client.headers(api_key="")
    assert h_no_auth["ngrok-skip-browser-warning"] == "true"
    assert "Authorization" not in h_no_auth

    h_override = llm_client.headers(api_key="other")
    assert h_override["Authorization"] == "Bearer other"


def test_chat_uses_unified_headers_timeout_and_payload(monkeypatch):
    monkeypatch.setattr(config, "LMSTUDIO_API_KEY", "secret")
    monkeypatch.setattr(config, "LMSTUDIO_MODEL", "gemma-4-e4b")
    calls = _install(
        monkeypatch,
        responses=[
            _Response(
                data={
                    "choices": [
                        {
                            "message": {"content": "  پاسخ  "},
                            "finish_reason": "stop",
                        }
                    ]
                }
            )
        ],
    )
    state = {}
    text = asyncio.run(
        llm_client.chat(
            MESSAGES,
            temperature=0.2,
            max_tokens=64,
            timeout=7,
            finish_state=state,
            strip=True,
        )
    )
    assert text == "پاسخ"
    assert state == {"finish_reason": "stop"}
    call = calls[0]
    assert call["url"] == config.LMSTUDIO_BASE_URL.rstrip("/") + "/chat/completions"
    assert call["timeout"] == 7
    assert call["headers"]["ngrok-skip-browser-warning"] == "true"
    assert call["headers"]["Authorization"] == "Bearer secret"
    assert call["json"]["stream"] is False
    assert call["json"]["model"] == "gemma-4-e4b"
    assert call["json"]["messages"] == MESSAGES


def test_chat_retries_once_on_http_status_and_not_on_transport_error(monkeypatch):
    calls = _install(
        monkeypatch,
        responses=[
            _Response(status_code=503),
            _Response(data={"choices": [{"message": {"content": "ok"}}]}),
        ],
    )
    text = asyncio.run(
        llm_client.chat(
            MESSAGES,
            temperature=0,
            max_tokens=10,
            retries=1,
            retry_backoff=0,
        )
    )
    assert text == "ok"
    assert len(calls) == 2

    calls2 = _install(
        monkeypatch,
        responses=[httpx.ConnectError("tunnel down")],
    )
    with pytest.raises(llm_client.LLMUnavailable):
        asyncio.run(
            llm_client.chat(
                MESSAGES,
                temperature=0,
                max_tokens=10,
                retries=1,
                retry_backoff=0,
            )
        )
    assert len(calls2) == 1


def test_chat_no_choices_behaviour(monkeypatch):
    _install(monkeypatch, responses=[_Response(data={"choices": []})])
    assert asyncio.run(
        llm_client.chat(MESSAGES, temperature=0, max_tokens=10)
    ) == ""
    _install(monkeypatch, responses=[_Response(data={"choices": []})])
    with pytest.raises(llm_client.LLMUnavailable):
        asyncio.run(
            llm_client.chat(
                MESSAGES, temperature=0, max_tokens=10, require_choices=True
            )
        )


def test_stream_chat_parses_sse_and_finish_reason(monkeypatch):
    lines = [
        "data: " + json.dumps({"choices": [{"delta": {"content": "الف"}}]}),
        "",
        "data: not-json",
        "data: " + json.dumps(
            {"choices": [{"delta": {}, "finish_reason": "length"}]}
        ),
        "data: [DONE]",
    ]
    calls = _install(monkeypatch, lines=lines)

    async def run():
        state = {}
        parts = []
        async for token in llm_client.stream_chat(
            MESSAGES,
            temperature=0,
            max_tokens=10,
            timeout=9,
            finish_state=state,
        ):
            parts.append(token)
        return parts, state

    parts, state = asyncio.run(run())
    assert parts == ["الف"]
    assert state["finish_reason"] == "length"
    call = calls[0]
    assert call["timeout"] == 9
    assert call["headers"]["ngrok-skip-browser-warning"] == "true"
    assert call["json"]["stream"] is True


def test_evidence_and_verifier_route_through_shared_client(monkeypatch):
    captured = []

    async def fake_chat(messages, **kwargs):
        captured.append(kwargs)
        if kwargs["max_tokens"] == 200:
            return '{"level": "sufficient", "confidence": 0.9, "reason": "ok"}'
        return '{"status": "supported", "reason": "same"}'

    monkeypatch.setattr(llm_client, "chat", fake_chat)
    monkeypatch.setattr(config, "LMSTUDIO_BASE_URL", "http://llm.test/v1")
    monkeypatch.setattr(config, "LMSTUDIO_MODEL", "gemma-4-e4b")
    monkeypatch.setattr(config, "LMSTUDIO_API_KEY", "k")

    assessment = asyncio.run(
        evidence.assess("سوال", [{"excerpt": "شاهد"}])
    )
    assert assessment.level == "sufficient"

    verifier = cv.LlmVerifier(
        base_url="http://llm.test/v1", model="gemma-4-e4b", timeout=42
    )
    result = asyncio.run(verifier.verify("ادعا", {"excerpt": "شاهد"}))
    assert result.status == "supported"

    ev_kwargs, cv_kwargs = captured
    assert ev_kwargs["timeout"] == 60.0
    assert ev_kwargs["retries"] == 1
    assert ev_kwargs["api_key"] == "k"
    assert ev_kwargs["base_url"] == "http://llm.test/v1"
    assert cv_kwargs["timeout"] == 42
    assert cv_kwargs["retries"] == 1
    assert cv_kwargs["require_choices"] is True
    assert cv_kwargs["model"] == "gemma-4-e4b"


def test_pipeline_transport_wrappers_delegate_to_shared_client(monkeypatch):
    captured = []

    async def fake_chat(messages, **kwargs):
        captured.append(("chat", messages, kwargs))
        return "ok"

    async def fake_stream(messages, **kwargs):
        captured.append(("stream", messages, kwargs))
        yield "a"

    monkeypatch.setattr(llm_client, "chat", fake_chat)
    monkeypatch.setattr(llm_client, "stream_chat", fake_stream)

    async def run():
        out = await v2._chat(MESSAGES, temperature=0, max_tokens=10)
        streamed = [
            tok
            async for tok in v2._stream_chat(
                MESSAGES, temperature=0, max_tokens=10
            )
        ]
        return out, streamed

    out, streamed = asyncio.run(run())
    assert out == "ok"
    assert streamed == ["a"]
    assert captured[0][0] == "chat"
    assert captured[0][2]["timeout"] == config.LMSTUDIO_TIMEOUT
    assert captured[0][2]["require_choices"] is True
    assert captured[1][0] == "stream"
    assert captured[1][2]["timeout"] == config.LMSTUDIO_TIMEOUT
