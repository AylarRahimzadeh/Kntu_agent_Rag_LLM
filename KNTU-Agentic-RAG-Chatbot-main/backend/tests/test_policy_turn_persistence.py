# -*- coding: utf-8 -*-
"""PE-T20: persist structured policy telemetry on ChatTurn (additive columns)."""
from __future__ import annotations

import json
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

HEADER = {"X-Demo-User": "student"}
POLICY = {
    "decision": "answer",
    "confidence": 0.88,
    "policy_version": "policy-structured-v1",
    "mode": "enforce",
    "degraded": False,
    "risk_flags": [],
}

client = TestClient(app)


@pytest.fixture(autouse=True)
def _disable_rate_limit(monkeypatch):
    """Keep the shared in-memory window/quota from leaking into other API tests."""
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


def _make_turn(tag: str):
    _setup_db()
    db = SessionLocal()
    try:
        session = ChatSession(username="test-policy-{}".format(tag))
        db.add(session)
        db.flush()
        turn = ChatTurn(session_id=session.id, status="pending")
        db.add(turn)
        db.flush()
        turn_id = turn.id
        session_id = session.id
        db.commit()
        return session_id, turn_id
    finally:
        db.close()


def test_chat_turn_has_nullable_policy_columns():
    _setup_db()
    columns = {
        column["name"]: column
        for column in inspect(engine).get_columns("chat_turns")
    }
    for name in ("policy_decision", "policy_confidence", "policy_version"):
        assert name in columns
        assert columns[name]["nullable"] is True


def test_set_turn_status_persists_policy_fields():
    session_id, turn_id = _make_turn("set")
    try:
        assert chat_turn_service.set_turn_status(
            turn_id,
            "complete",
            policy_decision="answer",
            policy_confidence=0.88,
            policy_version="policy-structured-v1",
        )
        db = SessionLocal()
        try:
            turn = db.get(ChatTurn, turn_id)
            assert turn.policy_decision == "answer"
            assert turn.policy_confidence == 0.88
            assert turn.policy_version == "policy-structured-v1"
        finally:
            db.close()
        info = chat_turn_service.get_turn(turn_id)
        assert info["policy_decision"] == "answer"
        assert info["policy_confidence"] == 0.88
        assert info["policy_version"] == "policy-structured-v1"
    finally:
        _cleanup(session_id)


def test_legacy_turn_policy_fields_stay_null():
    session_id, turn_id = _make_turn("legacy")
    try:
        db = SessionLocal()
        try:
            turn = db.get(ChatTurn, turn_id)
            assert turn.policy_decision is None
            assert turn.policy_confidence is None
            assert turn.policy_version is None
        finally:
            db.close()
    finally:
        _cleanup(session_id)


def test_non_stream_response_and_turn_carry_policy(monkeypatch):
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
            "prompt": {"id": "policy.structured", "version": "policy-structured-v1"},
            "policy": dict(POLICY),
        }

    monkeypatch.setattr(rag_service, "get_answer", fake_get_answer)
    response = client.post(
        "/api/chat/query",
        json={"question": "سوال تست policy"},
        headers=HEADER,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["policy_decision"] == "answer"
    assert data["policy_confidence"] == 0.88
    assert data["policy_version"] == "policy-structured-v1"
    session_id = data["session_id"]
    try:
        db = SessionLocal()
        try:
            turn = db.get(ChatTurn, data["turn_id"])
            assert turn.policy_decision == "answer"
            assert turn.policy_confidence == 0.88
            assert turn.policy_version == "policy-structured-v1"
        finally:
            db.close()
    finally:
        _cleanup(session_id)


def test_stream_done_and_turn_carry_policy(monkeypatch):
    async def fake_events(*args, **kwargs):
        yield (
            "meta",
            {
                "sources": [],
                "agent_steps": None,
                "mock": False,
                "prompt": {
                    "id": "policy.structured",
                    "version": "policy-structured-v1",
                },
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
                "prompt": {
                    "id": "policy.structured",
                    "version": "policy-structured-v1",
                },
                "policy": dict(POLICY),
            },
        )

    monkeypatch.setattr(rag_service, "answer_events", fake_events)
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"question": "سوال استریم policy"},
        headers=HEADER,
    ) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())

    frames = [
        json.loads(line[len("data:"):].strip())
        for line in body.splitlines()
        if line.startswith("data:")
    ]
    done = next(frame for frame in frames if frame.get("type") == "done")
    assert done["policy_decision"] == "answer"
    assert done["policy_confidence"] == 0.88
    assert done["policy_version"] == "policy-structured-v1"

    session_id = frames[0]["session_id"]
    try:
        db = SessionLocal()
        try:
            turn = db.get(ChatTurn, done["turn_id"])
            assert turn.policy_decision == "answer"
            assert turn.policy_confidence == 0.88
            assert turn.policy_version == "policy-structured-v1"
        finally:
            db.close()
    finally:
        _cleanup(session_id)
