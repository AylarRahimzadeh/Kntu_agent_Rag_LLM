# -*- coding: utf-8 -*-
"""PE-T13: prompt identity must survive into ChatMessage and API responses.

Covers the additive DB columns, the short-session save/update helpers, the
non-streaming endpoint, and the SSE done frame.  Every created row is removed by
the test so the shared demo DB stays clean.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import ChatMessage, ChatSession, ChatTurn  # noqa: E402
from schemas import ChatMessageOut  # noqa: E402
from services import chat_turn_service, rag_service  # noqa: E402

HEADER = {"X-Demo-User": "student"}
EXPECTED = {"id": "citation.live", "version": "legacy-v1"}

client = TestClient(app)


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


def _make_session(tag: str):
    _setup_db()
    db = SessionLocal()
    try:
        session = ChatSession(username="test-{}".format(tag))
        db.add(session)
        db.flush()
        turn = ChatTurn(session_id=session.id, status="pending")
        db.add(turn)
        db.flush()
        ids = (session.id, turn.id)
        db.commit()
        return ids
    finally:
        db.close()


def test_chat_message_has_nullable_prompt_identity_columns():
    _setup_db()
    columns = {column["name"]: column for column in inspect(engine).get_columns("chat_messages")}
    assert "prompt_id" in columns
    assert "prompt_version" in columns
    assert columns["prompt_id"]["nullable"] is True
    assert columns["prompt_version"]["nullable"] is True


def test_save_and_update_persist_prompt_identity():
    session_id, turn_id = _make_session("save")
    try:
        message_id = chat_turn_service.save_assistant_message(
            session_id=session_id,
            turn_id=turn_id,
            content="پاسخ",
            sources=[],
            agent_mode="rag",
            prompt_id=EXPECTED["id"],
            prompt_version=EXPECTED["version"],
        )
        db = SessionLocal()
        try:
            row = db.get(ChatMessage, message_id)
            assert row.prompt_id == EXPECTED["id"]
            assert row.prompt_version == EXPECTED["version"]
            out = ChatMessageOut.model_validate(row)
            assert out.prompt_id == EXPECTED["id"]
            assert out.prompt_version == EXPECTED["version"]
        finally:
            db.close()

        assert chat_turn_service.update_assistant_message(
            message_id, prompt_version="legacy-v2"
        )
        db = SessionLocal()
        try:
            row = db.get(ChatMessage, message_id)
            assert row.prompt_id == EXPECTED["id"]
            assert row.prompt_version == "legacy-v2"
        finally:
            db.close()

        # None means "leave unchanged", consistent with content/sources.
        assert chat_turn_service.update_assistant_message(message_id, prompt_id=None)
        db = SessionLocal()
        try:
            row = db.get(ChatMessage, message_id)
            assert row.prompt_id == EXPECTED["id"]
        finally:
            db.close()
    finally:
        _cleanup(session_id)


def test_non_stream_response_and_db_carry_prompt_identity(monkeypatch):
    async def fake_get_answer(*args, **kwargs):
        return {
            "answer": "پاسخ آزمایشی",
            "sources": [],
            "agent_steps": None,
            "mock": False,
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "model": "test-model",
                "estimated": True,
            },
            "prompt": dict(EXPECTED),
        }

    monkeypatch.setattr(rag_service, "get_answer", fake_get_answer)
    response = client.post(
        "/api/chat/query",
        json={"question": "سوال تست ذخیره پرامپت"},
        headers=HEADER,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["prompt_id"] == EXPECTED["id"]
    assert data["prompt_version"] == EXPECTED["version"]
    session_id = data["session_id"]
    try:
        db = SessionLocal()
        try:
            row = db.get(ChatMessage, data["message_id"])
            assert row is not None
            assert row.prompt_id == EXPECTED["id"]
            assert row.prompt_version == EXPECTED["version"]
        finally:
            db.close()
    finally:
        _cleanup(session_id)


def test_stream_done_frame_and_db_carry_prompt_identity(monkeypatch):
    async def fake_events(*args, **kwargs):
        yield (
            "meta",
            {
                "sources": [],
                "agent_steps": None,
                "mock": False,
                "prompt": dict(EXPECTED),
            },
        )
        yield ("token", "پاسخ ")
        yield ("token", "آزمایشی")
        yield (
            "final",
            {
                "answer": "پاسخ آزمایشی",
                "sources": [],
                "mock": False,
                "prompt": dict(EXPECTED),
            },
        )

    monkeypatch.setattr(rag_service, "answer_events", fake_events)
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"question": "سوال استریم ذخیره پرامپت"},
        headers=HEADER,
    ) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())

    frames = [
        json.loads(line[len("data:"):].strip())
        for line in body.splitlines()
        if line.startswith("data:")
    ]
    meta = next(frame for frame in frames if frame.get("type") == "meta")
    done = next(frame for frame in frames if frame.get("type") == "done")
    assert meta["prompt_id"] == EXPECTED["id"]
    assert meta["prompt_version"] == EXPECTED["version"]
    assert done["prompt_id"] == EXPECTED["id"]
    assert done["prompt_version"] == EXPECTED["version"]

    session_id = meta["session_id"]
    try:
        db = SessionLocal()
        try:
            row = db.get(ChatMessage, done["message_id"])
            assert row is not None
            assert row.content == "پاسخ آزمایشی"
            assert row.prompt_id == EXPECTED["id"]
            assert row.prompt_version == EXPECTED["version"]
        finally:
            db.close()
    finally:
        _cleanup(session_id)
