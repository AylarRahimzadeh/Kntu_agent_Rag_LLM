# -*- coding: utf-8 -*-
"""API tests for form downloads and chat persistence of form payloads."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import config
from database import Base, SessionLocal, engine, ensure_schema
from main import app
from models import ChatMessage, ChatSession, ChatTurn
from services import forms_service, rag_service

HEADER = {"X-Demo-User": "student"}
BAD_HEADER = {"X-Demo-User": "ali"}  # disabled account


@pytest.fixture(autouse=True)
def _disable_rate_limit(monkeypatch):
    monkeypatch.setattr(config, "CHAT_RATE_LIMIT_PER_MINUTE", 0)
    monkeypatch.setattr(config, "CHAT_DAILY_TOKEN_QUOTA", 0)


def _client() -> TestClient:
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    return TestClient(app)


def _cleanup_session(session_id: int) -> None:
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


def test_form_file_download_for_student():
    client = _client()
    response = client.get("/api/forms/bachelor-form-001/file", headers=HEADER)
    assert response.status_code == 200
    assert response.content
    disposition = response.headers.get("content-disposition", "")
    assert "attachment" in disposition
    assert ".doc" in disposition


def test_form_download_formats_pdf_and_docx():
    client = _client()
    for doc_id, ext in (
        ("master-form-001", ".pdf"),
        ("master-form-005", ".docx"),
    ):
        response = client.get(f"/api/forms/{doc_id}/file", headers=HEADER)
        assert response.status_code == 200, doc_id
        assert ext in response.headers.get("content-disposition", "")


def test_form_download_requires_auth_and_blocks_non_forms():
    client = _client()
    assert client.get("/api/forms/bachelor-form-001/file").status_code == 401
    assert (
        client.get("/api/forms/bachelor-form-001/file", headers=BAD_HEADER).status_code
        == 401
    )
    assert (
        client.get("/api/forms/bachelor-regulation-001/file", headers=HEADER).status_code
        == 404
    )
    assert (
        client.get("/api/forms/not-a-form-999/file", headers=HEADER).status_code
        == 404
    )


def test_chat_query_persists_attachments_and_history(monkeypatch):
    attachment = forms_service.build_turn_forms(
        "فرم دفاع از پروژه کارشناسی را بفرست"
    )["attachments"][0]

    async def fake_get_answer(question, session_id, agent_mode="rag", student_facts=None,
                              *, history=None, settings=None):
        return {
            "answer": "فایل فرم پیوست شد.",
            "sources": [],
            "agent_steps": None,
            "mock": False,
            "prompt": {},
            "policy": {},
            "usage": None,
            "attachments": [attachment],
            "form_offers": [],
            "truncated": False,
            "finish_reason": None,
            "citation_verification": None,
        }

    monkeypatch.setattr(rag_service, "get_answer", fake_get_answer)
    client = _client()
    response = client.post(
        "/api/chat/query",
        headers=HEADER,
        json={"question": "فرم دفاع از پروژه کارشناسی را بفرست"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    session_id = data["session_id"]
    try:
        assert [a["doc_id"] for a in data["attachments"]] == ["bachelor-form-001"]
        assert data["attachments"][0]["download_url"] == "/api/forms/bachelor-form-001/file"
        assert data["form_offers"] == []

        history = client.get(
            f"/api/chat/sessions/{session_id}/messages", headers=HEADER
        )
        assert history.status_code == 200
        messages = history.json()
        assistant = next(m for m in messages if m["role"] == "assistant")
        assert [a["doc_id"] for a in assistant["attachments"]] == ["bachelor-form-001"]
        assert assistant["form_offers"] == []
    finally:
        _cleanup_session(session_id)


def test_chat_query_persists_form_offer(monkeypatch):
    offer = forms_service.build_turn_forms(
        "فرم دفاع از پروژه کارشناسی چه زمانی تحویل می‌شود؟"
    )["form_offers"][0]

    async def fake_get_answer(question, session_id, agent_mode="rag", student_facts=None,
                              *, history=None, settings=None):
        return {
            "answer": "فرم تکمیل‌شده پنج روز قبل از دفاع تحویل می‌شود.\n\n"
                      "آیا مایلید فایل «فرم دفاع از پروژه کارشناسی» برایتان ارسال شود؟",
            "sources": [],
            "agent_steps": None,
            "mock": False,
            "prompt": {},
            "policy": {},
            "usage": None,
            "attachments": [],
            "form_offers": [offer],
            "truncated": False,
            "finish_reason": None,
            "citation_verification": None,
        }

    monkeypatch.setattr(rag_service, "get_answer", fake_get_answer)
    client = _client()
    response = client.post(
        "/api/chat/query",
        headers=HEADER,
        json={"question": "فرم دفاع از پروژه کارشناسی چه زمانی تحویل می‌شود؟"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    session_id = data["session_id"]
    try:
        assert data["attachments"] == []
        assert [o["doc_id"] for o in data["form_offers"]] == ["bachelor-form-001"]
        history = client.get(
            f"/api/chat/sessions/{session_id}/messages", headers=HEADER
        ).json()
        assistant = next(m for m in history if m["role"] == "assistant")
        assert [o["doc_id"] for o in assistant["form_offers"]] == ["bachelor-form-001"]
    finally:
        _cleanup_session(session_id)
