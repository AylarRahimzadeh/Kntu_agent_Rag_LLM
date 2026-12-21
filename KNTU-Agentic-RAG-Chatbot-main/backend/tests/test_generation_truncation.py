# -*- coding: utf-8 -*-
"""PE-T24: finish_reason capture and truncation flags across LLM paths."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
from agentic_v2 import pipeline as v2
from services import generation_service as gs
from services import llm_client, rag_service

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from main import app  # noqa: E402
from schemas import ChatQueryResponse  # noqa: E402
from database import SessionLocal  # noqa: E402
from models import ChatMessage, ChatSession, ChatTurn  # noqa: E402

SOURCE = {
    "doc_name": "آیین‌نامه",
    "excerpt": "متن ماده ۹.",
    "node_path": "ماده ۹",
    "status": "current",
}


class _FakeResponse:
    def __init__(self, *, lines=None, data=None, status=200):
        self.status_code = status
        self._lines = lines or []
        self._data = data or {}

    async def aiter_lines(self):
        for line in self._lines:
            yield line

    async def aread(self):
        return b""

    def json(self):
        return self._data


class _StreamCtx:
    def __init__(self, response):
        self.response = response

    async def __aenter__(self):
        return self.response

    async def __aexit__(self, *exc):
        return False


class _FakeClient:
    def __init__(self, *, lines=None, data=None):
        self.response = _FakeResponse(lines=lines, data=data)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def stream(self, *args, **kwargs):
        return _StreamCtx(self.response)

    async def post(self, *args, **kwargs):
        return self.response


def _stream_lines(finish_reason):
    payloads = [
        {"choices": [{"delta": {"content": "متن "}, "finish_reason": None}]},
        {"choices": [{"delta": {"content": "پاسخ"}, "finish_reason": None}]},
    ]
    if finish_reason is not None:
        payloads.append(
            {"choices": [{"delta": {}, "finish_reason": finish_reason}]}
        )
    lines = ["data: " + json.dumps(item, ensure_ascii=False) for item in payloads]
    lines.append("data: [DONE]")
    return lines


def _install_client(monkeypatch, *, lines=None, data=None):
    monkeypatch.setattr(
        llm_client.httpx,
        "AsyncClient",
        lambda *args, **kwargs: _FakeClient(lines=lines, data=data),
    )


def _collect_stream(state):
    async def run():
        parts = []
        async for token in gs.stream_generate(
            "سوال", [dict(SOURCE)], temperature=0, max_tokens=10,
            finish_state=state,
        ):
            parts.append(token)
        return parts

    return asyncio.run(run())


def _run_nonstream(state):
    async def run():
        return await gs.generate_nonstream(
            "سوال", [dict(SOURCE)], temperature=0, max_tokens=10,
            finish_state=state,
        )

    return asyncio.run(run())


def test_stream_finish_reason_length(monkeypatch):
    _install_client(monkeypatch, lines=_stream_lines("length"))
    state = {}
    parts = _collect_stream(state)
    assert "".join(parts) == "متن پاسخ"
    assert state["finish_reason"] == "length"


def test_stream_finish_reason_stop(monkeypatch):
    _install_client(monkeypatch, lines=_stream_lines("stop"))
    state = {}
    _collect_stream(state)
    assert state["finish_reason"] == "stop"


def test_stream_finish_reason_absent(monkeypatch):
    _install_client(monkeypatch, lines=_stream_lines(None))
    state = {}
    _collect_stream(state)
    assert "finish_reason" not in state


def test_nonstream_finish_reason_length(monkeypatch):
    _install_client(
        monkeypatch,
        data={"choices": [{"message": {"content": "متن"}, "finish_reason": "length"}]},
    )
    state = {}
    text = _run_nonstream(state)
    assert text == "متن"
    assert state["finish_reason"] == "length"


def test_nonstream_finish_reason_stop(monkeypatch):
    _install_client(
        monkeypatch,
        data={"choices": [{"message": {"content": "متن"}, "finish_reason": "stop"}]},
    )
    state = {}
    _run_nonstream(state)
    assert state["finish_reason"] == "stop"


def test_nonstream_finish_reason_absent(monkeypatch):
    _install_client(
        monkeypatch,
        data={"choices": [{"message": {"content": "متن"}}]},
    )
    state = {}
    _run_nonstream(state)
    assert state.get("finish_reason") is None


def _collect_events(agen):
    async def run():
        return [event async for event in agen]

    return asyncio.run(run())


def test_stable_final_flags_truncation_and_records_event(monkeypatch):
    captured = []
    monkeypatch.setattr(
        rag_service.system_events,
        "record",
        lambda code, message, **kwargs: captured.append(code),
    )

    async def fake_stream(question, sources, *, temperature, max_tokens,
                          student_facts=None, finish_state=None):
        if finish_state is not None:
            finish_state["finish_reason"] = "length"
        yield "پاسخ ناقص"

    monkeypatch.setattr(gs, "stream_generate", fake_stream)
    events = _collect_events(rag_service._generate_events("سوال", [dict(SOURCE)], None))
    final = events[-1][1]
    assert final["truncated"] is True
    assert final["finish_reason"] == "length"
    assert "generation_truncated" in captured


def test_stable_nonstream_final_flags_truncation(monkeypatch):
    async def fake_nonstream(question, sources, *, temperature, max_tokens,
                             student_facts=None, finish_state=None):
        if finish_state is not None:
            finish_state["finish_reason"] = "length"
        return "پاسخ ناقص"

    monkeypatch.setattr(gs, "generate_nonstream", fake_nonstream)
    events = _collect_events(
        rag_service._generate_events("سوال", [dict(SOURCE)], None, stream=False)
    )
    final = events[-1][1]
    assert final["truncated"] is True
    assert final["finish_reason"] == "length"


def test_stable_final_not_truncated_without_finish_reason(monkeypatch):
    async def fake_stream(question, sources, *, temperature, max_tokens,
                          student_facts=None, finish_state=None):
        yield "پاسخ کامل"

    monkeypatch.setattr(gs, "stream_generate", fake_stream)
    events = _collect_events(rag_service._generate_events("سوال", [dict(SOURCE)], None))
    final = events[-1][1]
    assert final["truncated"] is False
    assert final["finish_reason"] is None


def test_v2_stream_flags_truncation(monkeypatch):
    async def fake_collect(question, history, student_facts=None):
        return {
            "sources": [dict(SOURCE)],
            "condensed": None,
            "fusion": "single",
            "pool_size": 1,
            "retrieval": None,
        }

    async def fake_stream(messages, *, temperature, max_tokens, finish_state=None):
        if finish_state is not None:
            finish_state["finish_reason"] = "length"
        yield "پاسخ ناقص"

    monkeypatch.setattr(v2.rag_remote, "is_enabled", lambda: True)
    monkeypatch.setattr(v2, "collect_evidence", fake_collect)
    monkeypatch.setattr(v2, "_stream_chat", fake_stream)
    monkeypatch.setattr(config, "STRUCTURED_POLICY_MODE", "shadow")
    events = _collect_events(v2.answer_events("سوال", 1, "rag"))
    final = events[-1][1]
    assert final["truncated"] is True
    assert final["finish_reason"] == "length"


def test_query_response_schema_carries_truncation():
    response = ChatQueryResponse(
        answer="x", sources=[], session_id=1, truncated=True, finish_reason="length"
    )
    assert response.truncated is True
    assert response.finish_reason == "length"


@pytest.fixture(autouse=True)
def _disable_rate_limit(monkeypatch):
    monkeypatch.setattr(config, "CHAT_RATE_LIMIT_PER_MINUTE", 0)
    monkeypatch.setattr(config, "CHAT_DAILY_TOKEN_QUOTA", 0)


def test_stream_done_frame_carries_truncation(monkeypatch):
    async def fake_events(*args, **kwargs):
        yield (
            "meta",
            {"sources": [], "agent_steps": None, "mock": False, "prompt": {}},
        )
        yield ("token", "پاسخ ناقص")
        yield (
            "final",
            {
                "answer": "پاسخ ناقص",
                "sources": [],
                "mock": False,
                "truncated": True,
                "finish_reason": "length",
            },
        )

    monkeypatch.setattr(rag_service, "answer_events", fake_events)
    client = TestClient(app)
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"question": "سوال truncation"},
        headers={"X-Demo-User": "student"},
    ) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())
    frames = [
        json.loads(line[len("data:"):].strip())
        for line in body.splitlines()
        if line.startswith("data:")
    ]
    done = next(frame for frame in frames if frame.get("type") == "done")
    assert done["truncated"] is True
    assert done["finish_reason"] == "length"
    session_id = frames[0]["session_id"]
    db = SessionLocal()
    try:
        db.query(ChatMessage).filter(
            ChatMessage.session_id == session_id
        ).delete(synchronize_session=False)
        db.query(ChatTurn).filter(
            ChatTurn.session_id == session_id
        ).delete(synchronize_session=False)
        db.query(ChatSession).filter(
            ChatSession.id == session_id
        ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()
