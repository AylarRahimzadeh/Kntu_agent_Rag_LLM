# -*- coding: utf-8 -*-
"""Regression tests: admin roles can use the chat pipeline.

Education officers (``admin``) and the system supervisor (``supervisor``) test
the same answering pipeline as students from their own panel. Chat endpoints
require an authenticated user but must not be restricted to the student role.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import config
from database import Base, SessionLocal, engine, ensure_schema
from main import app
from models import ChatMessage, ChatSession, ChatTurn
from services import rag_service

ADMIN = {"X-Demo-User": "admin"}
SUPERVISOR = {"X-Demo-User": "supervisor"}


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    monkeypatch.setattr(config, "CHAT_RATE_LIMIT_PER_MINUTE", 0)
    monkeypatch.setattr(config, "CHAT_DAILY_TOKEN_QUOTA", 0)
    Base.metadata.create_all(bind=engine)
    ensure_schema()


def _client() -> TestClient:
    return TestClient(app)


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


@pytest.mark.parametrize("headers", [ADMIN, SUPERVISOR])
def test_admin_roles_can_query_and_stream_chat(monkeypatch, headers):
    async def fake_get_answer(*args, **kwargs):
        return {
            "answer": "پاسخ آزمایشی مدیریت",
            "sources": [],
            "agent_steps": None,
            "mock": False,
            "prompt": {},
            "policy": {},
            "usage": None,
        }

    async def fake_events(*args, **kwargs):
        yield (
            "meta",
            {"sources": [], "agent_steps": None, "mock": False, "prompt": {}},
        )
        yield ("token", "پاسخ آزمایشی مدیریت")
        yield (
            "final",
            {
                "answer": "پاسخ آزمایشی مدیریت",
                "sources": [],
                "mock": False,
                "prompt": {},
                "policy": {},
            },
        )

    monkeypatch.setattr(rag_service, "get_answer", fake_get_answer)
    monkeypatch.setattr(rag_service, "answer_events", fake_events)

    client = _client()
    session_ids: list[int] = []
    try:
        query = client.post(
            "/api/chat/query",
            json={"question": "شرایط انتقال به رشتهٔ دیگر چیست؟"},
            headers=headers,
        )
        assert query.status_code == 200, query.text
        query_data = query.json()
        assert query_data["answer"] == "پاسخ آزمایشی مدیریت"
        session_ids.append(query_data["session_id"])

        with client.stream(
            "POST",
            "/api/chat/stream",
            json={"question": "حداکثر واحدهای مجاز چقدر است؟"},
            headers=headers,
        ) as response:
            assert response.status_code == 200
            body = "".join(response.iter_text())
        frames = [
            json.loads(line[len("data:"):].strip())
            for line in body.splitlines()
            if line.startswith("data:")
        ]
        done = next(frame for frame in frames if frame.get("type") == "done")
        assert done["answer"] == "پاسخ آزمایشی مدیریت"
        stream_session = frames[0]["session_id"]
        session_ids.append(stream_session)

        sessions = client.get("/api/chat/sessions", headers=headers)
        assert sessions.status_code == 200
        assert {session["id"] for session in sessions.json()} >= set(session_ids)

        history = client.get(
            f"/api/chat/sessions/{stream_session}/messages", headers=headers
        )
        assert history.status_code == 200
        assert history.json()[-1]["content"] == "پاسخ آزمایشی مدیریت"

        other = SUPERVISOR if headers == ADMIN else ADMIN
        assert (
            client.get(
                f"/api/chat/sessions/{stream_session}/messages", headers=other
            ).status_code
            == 404
        )
    finally:
        for session_id in session_ids:
            _cleanup(session_id)
