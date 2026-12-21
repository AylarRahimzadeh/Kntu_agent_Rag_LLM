# -*- coding: utf-8 -*-
"""D3: whole-turn deadline on the non-streaming chat endpoint.

A stalled engine or LLM used to keep the admission slot and the pending turn
row forever. ``TURN_DEADLINE_SECONDS`` now bounds the turn: the client gets a
504 and the turn is persisted as failed with ``error_code=turn_deadline``.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import ChatMessage, ChatSession, ChatTurn  # noqa: E402
from routers import chat as chat_router  # noqa: E402
from services import rag_service  # noqa: E402

HEADER = {"X-Demo-User": "student"}
client = TestClient(app)


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    monkeypatch.setattr(config, "CHAT_RATE_LIMIT_PER_MINUTE", 0)
    monkeypatch.setattr(config, "CHAT_DAILY_TOKEN_QUOTA", 0)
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


def test_turn_deadline_returns_504_and_marks_the_turn(monkeypatch):
    async def slow_get_answer(*args, **kwargs):
        await asyncio.sleep(0.5)
        return {"answer": "دیر رسید", "sources": [], "mock": False}

    monkeypatch.setattr(rag_service, "get_answer", slow_get_answer)
    monkeypatch.setattr(chat_router, "TURN_DEADLINE_SECONDS", 0.05)

    response = client.post(
        "/api/chat/query",
        json={"question": "سوال تست deadline"},
        headers=HEADER,
    )

    assert response.status_code == 504
    assert "طول کشید" in response.json()["detail"]

    db = SessionLocal()
    try:
        turn = (
            db.query(ChatTurn)
            .order_by(ChatTurn.id.desc())
            .first()
        )
        session_id = turn.session_id
        assert turn.status == "failed"
        assert turn.error_code == "turn_deadline"
    finally:
        db.close()

    _cleanup(session_id)


def test_deadline_disabled_allows_a_slow_turn(monkeypatch):
    async def slow_get_answer(*args, **kwargs):
        await asyncio.sleep(0.1)
        return {
            "answer": "پاسخ کامل",
            "sources": [],
            "mock": False,
            "usage": {"prompt_tokens": 3, "completion_tokens": 2},
        }

    monkeypatch.setattr(rag_service, "get_answer", slow_get_answer)
    monkeypatch.setattr(chat_router, "TURN_DEADLINE_SECONDS", 0)

    response = client.post(
        "/api/chat/query",
        json={"question": "سوال بدون deadline"},
        headers=HEADER,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["answer"] == "پاسخ کامل"
    _cleanup(data["session_id"])


def test_stream_deadline_marks_turn_and_emits_error(monkeypatch):
    async def slow_events(*args, **kwargs):
        yield (
            "meta",
            {
                "sources": [],
                "agent_steps": None,
                "mock": False,
                "prompt": {"id": "policy.live", "version": "legacy-v4"},
            },
        )
        await asyncio.sleep(0.5)
        yield ("token", "دیر رسید")

    monkeypatch.setattr(rag_service, "answer_events", slow_events)
    monkeypatch.setattr(chat_router, "TURN_DEADLINE_SECONDS", 0.05)

    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"question": "سوال تست deadline stream"},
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
    error = next(frame for frame in frames if frame.get("type") == "error")
    assert error["error_code"] == "turn_deadline"
    assert error["status"] == "failed"

    db = SessionLocal()
    try:
        turn = db.get(ChatTurn, meta["turn_id"])
        assert turn.status == "failed"
        assert turn.error_code == "turn_deadline"
        session_id = meta["session_id"]
    finally:
        db.close()

    _cleanup(session_id)
