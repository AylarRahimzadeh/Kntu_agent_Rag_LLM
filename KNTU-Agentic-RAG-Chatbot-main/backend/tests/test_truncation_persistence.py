# -*- coding: utf-8 -*-
"""PE-T24: persist truncation on ChatTurn and expose it after reload."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

import config

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import ChatMessage, ChatSession, ChatTurn  # noqa: E402
from services import chat_turn_service, rag_service  # noqa: E402

client = TestClient(app)
HEADER = {"X-Demo-User": "student"}


@pytest.fixture(autouse=True)
def _disable_rate_limit(monkeypatch):
    monkeypatch.setattr(config, "CHAT_RATE_LIMIT_PER_MINUTE", 0)
    monkeypatch.setattr(config, "CHAT_DAILY_TOKEN_QUOTA", 0)


def _setup_db() -> None:
    Base.metadata.create_all(bind=engine)
    ensure_schema()


def _cleanup(session_id: int) -> None:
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


def _make_turn(tag: str, *, truncated=None, finish_reason=None, with_message=False):
    _setup_db()
    db = SessionLocal()
    try:
        session = ChatSession(username="student")
        db.add(session)
        db.flush()
        turn = ChatTurn(
            session_id=session.id,
            status="complete",
            truncated=truncated,
            finish_reason=finish_reason,
        )
        db.add(turn)
        db.flush()
        if with_message:
            db.add(
                ChatMessage(
                    session_id=session.id,
                    role="assistant",
                    content="پاسخ آزمایشی",
                    turn_id=turn.id,
                )
            )
        session_id = session.id
        turn_id = turn.id
        db.commit()
        return session_id, turn_id
    finally:
        db.close()


def test_chat_turn_has_nullable_truncation_columns():
    _setup_db()
    columns = {
        column["name"]: column
        for column in inspect(engine).get_columns("chat_turns")
    }
    assert "truncated" in columns
    assert "finish_reason" in columns
    assert columns["truncated"]["nullable"] is True
    assert columns["finish_reason"]["nullable"] is True


def test_set_turn_status_persists_truncation():
    session_id, turn_id = _make_turn("persist")
    try:
        assert chat_turn_service.set_turn_status(
            turn_id,
            "complete",
            truncated=True,
            finish_reason="length",
        )
        db = SessionLocal()
        try:
            turn = db.get(ChatTurn, turn_id)
            assert turn.truncated is True
            assert turn.finish_reason == "length"
        finally:
            db.close()
        info = chat_turn_service.get_turn(turn_id)
        assert info["truncated"] is True
        assert info["finish_reason"] == "length"
    finally:
        _cleanup(session_id)


def test_non_truncated_turn_persists_false():
    session_id, turn_id = _make_turn("complete")
    try:
        assert chat_turn_service.set_turn_status(
            turn_id,
            "complete",
            truncated=False,
            finish_reason="stop",
        )
        db = SessionLocal()
        try:
            turn = db.get(ChatTurn, turn_id)
            assert turn.truncated is False
            assert turn.finish_reason == "stop"
        finally:
            db.close()
    finally:
        _cleanup(session_id)


def test_history_reload_exposes_truncation():
    truncated_session, _ = _make_turn(
        "history-truncated",
        truncated=True,
        finish_reason="length",
        with_message=True,
    )
    complete_session, _ = _make_turn(
        "history-complete",
        truncated=False,
        finish_reason="stop",
        with_message=True,
    )
    try:
        response = client.get(
            "/api/chat/sessions/{}/messages".format(truncated_session),
            headers=HEADER,
        )
        assert response.status_code == 200
        payload = response.json()
        assistant = next(item for item in payload if item["role"] == "assistant")
        assert assistant["truncated"] is True
        assert assistant["finish_reason"] == "length"

        response = client.get(
            "/api/chat/sessions/{}/messages".format(complete_session),
            headers=HEADER,
        )
        assert response.status_code == 200
        assistant = next(
            item for item in response.json() if item["role"] == "assistant"
        )
        assert assistant["truncated"] is False
        assert assistant["finish_reason"] == "stop"
    finally:
        _cleanup(truncated_session)
        _cleanup(complete_session)


def test_non_stream_turn_persists_truncation(monkeypatch):
    async def fake_get_answer(*args, **kwargs):
        return {
            "answer": "پاسخ ناقص",
            "sources": [],
            "agent_steps": None,
            "mock": False,
            "usage": {
                "prompt_tokens": 1,
                "completion_tokens": 1,
                "model": "test",
                "estimated": True,
            },
            "truncated": True,
            "finish_reason": "length",
        }

    monkeypatch.setattr(rag_service, "get_answer", fake_get_answer)
    response = client.post(
        "/api/chat/query",
        json={"question": "سوال truncation persistence"},
        headers=HEADER,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["truncated"] is True
    session_id = data["session_id"]
    try:
        db = SessionLocal()
        try:
            turn = db.get(ChatTurn, data["turn_id"])
            assert turn.truncated is True
            assert turn.finish_reason == "length"
        finally:
            db.close()
    finally:
        _cleanup(session_id)


def test_stream_turn_persists_truncation(monkeypatch):
    async def fake_events(*args, **kwargs):
        yield ("meta", {"sources": [], "agent_steps": None, "mock": False, "prompt": {}})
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
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"question": "سوال truncation stream"},
        headers=HEADER,
    ) as response:
        assert response.status_code == 200, response.text
        body = "".join(response.iter_text())
    import json

    frames = [
        json.loads(line[len("data:"):].strip())
        for line in body.splitlines()
        if line.startswith("data:")
    ]
    done = next(frame for frame in frames if frame.get("type") == "done")
    session_id = frames[0]["session_id"]
    try:
        db = SessionLocal()
        try:
            turn = db.get(ChatTurn, done["turn_id"])
            assert turn.truncated is True
            assert turn.finish_reason == "length"
        finally:
            db.close()
    finally:
        _cleanup(session_id)
