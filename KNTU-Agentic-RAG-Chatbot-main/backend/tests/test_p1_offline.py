# -*- coding: utf-8 -*-
"""P1 offline pieces: retrieval metadata persistence + dual-arm rerank fields."""
from __future__ import annotations

import asyncio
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

from agentic_v2 import fusion  # noqa: E402
from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import ChatMessage, ChatSession, ChatTurn  # noqa: E402
from services import chat_turn_service, rag_service  # noqa: E402

HEADER = {"X-Demo-User": "student"}
client = TestClient(app)


@pytest.fixture(autouse=True)
def _disable_rate_limit(monkeypatch):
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


def test_chat_turn_has_nullable_retrieval_meta_column():
    columns = {
        column["name"]: column
        for column in inspect(engine).get_columns("chat_turns")
    }
    assert "retrieval_meta" in columns
    assert columns["retrieval_meta"]["nullable"] is True


def test_set_turn_status_persists_and_reads_retrieval_meta():
    db = SessionLocal()
    try:
        session = ChatSession(username="test-p1-retrieval")
        db.add(session)
        db.flush()
        turn = ChatTurn(session_id=session.id, status="pending")
        db.add(turn)
        db.flush()
        session_id, turn_id = session.id, turn.id
        db.commit()
    finally:
        db.close()
    try:
        meta = {
            "fusion": "anchored",
            "node_aware": True,
            "node_aware_rerank": "rerank",
            "curriculum_expand": {"doc_id": "bachelor-curriculum-004"},
        }
        assert chat_turn_service.set_turn_status(
            turn_id, "complete", retrieval_meta=meta
        )
        info = chat_turn_service.get_turn(turn_id)
        assert info["retrieval_meta"] == meta
        db = SessionLocal()
        try:
            row = db.get(ChatTurn, turn_id)
            assert json.loads(row.retrieval_meta) == meta
        finally:
            db.close()
    finally:
        _cleanup(session_id)


def test_non_stream_chat_persists_retrieval_meta(monkeypatch):
    retrieval = {"fusion": "single", "node_aware_rerank": "rerank"}

    async def fake_get_answer(*args, **kwargs):
        return {
            "answer": "پاسخ آزمایشی",
            "sources": [],
            "agent_steps": None,
            "mock": False,
            "retrieval": retrieval,
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "model": "test-model",
                "estimated": True,
            },
            "prompt": {"id": "policy.live", "version": "legacy-v5"},
            "policy": {},
        }

    monkeypatch.setattr(rag_service, "get_answer", fake_get_answer)
    response = client.post(
        "/api/chat/query",
        json={"question": "سوال تست retrieval"},
        headers=HEADER,
    )
    assert response.status_code == 200
    data = response.json()
    session_id = data["session_id"]
    try:
        info = chat_turn_service.get_turn(data["turn_id"])
        assert info["retrieval_meta"] == retrieval
    finally:
        _cleanup(session_id)


def test_stream_chat_persists_retrieval_meta(monkeypatch):
    retrieval = {"fusion": "anchored", "node_aware": True}

    async def fake_events(*args, **kwargs):
        yield (
            "meta",
            {
                "sources": [],
                "agent_steps": None,
                "mock": False,
                "retrieval": retrieval,
                "prompt": {"id": "policy.live", "version": "legacy-v5"},
            },
        )
        yield ("token", "پاسخ ")
        yield (
            "final",
            {
                "answer": "پاسخ آزمایشی",
                "sources": [],
                "mock": False,
                "prompt": {"id": "policy.live", "version": "legacy-v5"},
                "policy": {},
            },
        )

    monkeypatch.setattr(rag_service, "answer_events", fake_events)
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"question": "سوال تست retrieval stream"},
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
    session_id = frames[0]["session_id"]
    try:
        info = chat_turn_service.get_turn(done["turn_id"])
        assert info["retrieval_meta"] == retrieval
    finally:
        _cleanup(session_id)


def test_anchored_select_exposes_rerank_score_and_node_boost():
    s1 = {"chunk_id": "c1", "doc_id": "d1", "node_path": "p1", "excerpt": "x", "score": 0.5}
    s2 = {"chunk_id": "c2", "doc_id": "d1", "node_path": "p2", "excerpt": "y", "score": 0.4}
    pool, ann = fusion.dedupe([s1], [s1, s2])
    selected = fusion.anchored_select(
        pool,
        ann,
        [0.9, 0.2],
        [0.8, 0.3],
        rerank_k=2,
        boosts=[0.05, 0.0],
    )
    assert selected[0]["chunk_id"] == "c1"
    assert selected[0]["rerank_score"] == 0.86
    assert selected[0]["node_boost"] == 0.05
    assert selected[0]["score"] == 0.91
    assert selected[1]["rerank_score"] == 0.24


def test_dual_arm_node_aware_uses_path_context_and_rerank_labels(monkeypatch):
    from agentic_v2 import pipeline

    monkeypatch.setattr(pipeline.config, "NODE_AWARE_RETRIEVAL", True)
    monkeypatch.setattr(pipeline.config, "NODE_AWARE_POOL_K", 4)
    monkeypatch.setattr(pipeline.config, "NODE_AWARE_PATH_CONTEXT", True)
    monkeypatch.setattr(pipeline.config, "NODE_AWARE_BOOST_ALPHA", 0.05)
    monkeypatch.setattr(pipeline.config, "NODE_AWARE_DEDUP", "path")
    monkeypatch.setattr(
        pipeline.settings_service,
        "load_settings",
        lambda: {"retrieval_top_k": 4, "rerank_top_k": 2},
    )

    src = {
        "chunk_id": "c1",
        "doc_id": "d1",
        "node_path": "گرایش الکترونیک > جدول دروس > الکترونیک ۳",
        "excerpt": "نام درس: الکترونیک ۳\nتعداد واحد: ۳",
        "score": 0.5,
    }

    async def fake_condense(question, history):
        return "پرسش بازنویسی‌شده"

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        return [dict(src)], None, {}

    async def fake_rerank(queries, passages):
        return {"scores": [[0.9], [0.8]]}

    monkeypatch.setattr(pipeline, "_condense", fake_condense)
    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(
        pipeline.collect_evidence(
            "شرایط مرخصی تحصیلی چیست",
            [{"role": "user", "content": "سوال قبلی"}],
        )
    )
    # Standalone-work test: here history is passed straight to collect_evidence,
    # so condensation/dual-arm runs.
    assert result["sources"]
    assert result["fusion"] == "anchored"
    assert result["retrieval"]["node_aware"] is True
    assert result["retrieval"]["node_aware_rerank"] == "rerank"
    assert result["sources"][0]["retriever"] == "rerank+node"
    assert result["sources"][0]["rerank_score"] == 0.86
