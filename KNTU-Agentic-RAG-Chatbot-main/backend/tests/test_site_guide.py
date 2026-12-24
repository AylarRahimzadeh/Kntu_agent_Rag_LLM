# -*- coding: utf-8 -*-
"""Role-aware site-guide answers inside the chat endpoints."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import config
from database import Base, SessionLocal, engine, ensure_schema
from main import app
from models import ChatMessage, ChatSession, ChatTurn
from services import rag_service, site_guide_service

STUDENT = {"X-Demo-User": "student"}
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


def test_detects_only_site_questions():
    assert site_guide_service.is_site_question("راهنمای سایت چیست؟")
    assert site_guide_service.is_site_question("چطور سند آپلود کنم؟")
    assert site_guide_service.is_site_question("چطور پرامپت پیشنهادی تعریف کنم؟")
    assert site_guide_service.is_site_question("تنظیمات سامانه چه بخش‌هایی دارد؟")
    assert site_guide_service.is_site_question("تو کی هستی؟")

    # Ordinary regulation questions must continue through the RAG pipeline.
    assert not site_guide_service.is_site_question("شرایط انتقال به رشتهٔ دیگر چیست؟")
    assert not site_guide_service.is_site_question("حداکثر واحدهای مجاز در هر نیمسال چقدر است؟")
    assert not site_guide_service.is_site_question("سامانه جامع گلستان چیست؟")
    assert not site_guide_service.is_site_question("چطور درس را حذف کنم؟")


def test_role_and_topic_routing():
    assert site_guide_service.detect_topic("راهنمای سایت") == "overview"
    assert site_guide_service.detect_topic("چطور از چت‌بات استفاده کنم؟") == "chat"
    assert site_guide_service.detect_topic("چطور سند آپلود کنم؟") == "documents"
    assert site_guide_service.detect_topic("چطور پرامپت پیشنهادی بسازم؟") == "prompts"
    assert site_guide_service.detect_topic("چطور اطلاعیه ثبت کنم؟") == "announcements"
    assert site_guide_service.detect_topic("تنظیمات فنی سامانه چیست؟") == "settings"
    assert site_guide_service.detect_topic("چطور کاربر دانشجو بسازم؟") == "users"
    assert site_guide_service.detect_topic("پروفایل من چه بخش‌هایی دارد؟") == "account"

    student = {"role": "student"}
    officer = {"role": "admin", "admin_level": "faculty"}
    supervisor = {"role": "admin", "admin_level": "super"}

    student_docs = site_guide_service.build_answer("چطور سند آپلود کنم؟", student)
    assert student_docs is not None
    assert "مسئول آموزش" in student_docs["answer"]

    officer_docs = site_guide_service.build_answer("چطور سند آپلود کنم؟", officer)
    assert officer_docs is not None
    assert "بارگذاری آیین‌نامه" in officer_docs["answer"]
    assert "بازبینی ساختار درختی" in officer_docs["answer"]

    officer_settings = site_guide_service.build_answer("تنظیمات فنی سامانه چیست؟", officer)
    assert officer_settings is not None
    assert "مدیر کل سامانه" in officer_settings["answer"]

    super_settings = site_guide_service.build_answer("تنظیمات سامانه چه بخش‌هایی دارد؟", supervisor)
    assert super_settings is not None
    assert "تکه‌بندی" in super_settings["answer"]
    assert "بازرتبه‌بندی" in super_settings["answer"]
    assert "Agentic V2" in super_settings["answer"]


@pytest.mark.parametrize("headers", [STUDENT, ADMIN, SUPERVISOR])
def test_site_question_uses_guide_without_rag(monkeypatch, headers):
    async def _must_not_run(*args, **kwargs):
        raise AssertionError("RAG pipeline should not be called for a site-guide question")

    monkeypatch.setattr(rag_service, "get_answer", _must_not_run)
    monkeypatch.setattr(rag_service, "answer_events", _must_not_run)

    client = _client()
    response = client.post(
        "/api/chat/query",
        json={"question": "راهنمای سایت چیست؟"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    session_id = data["session_id"]
    try:
        assert data["sources"] == []
        assert data["prompt_id"] == "site.guide"
        assert data["policy_version"] == "site-guide-v1"
        assert "راهنمای" in data["answer"]
    finally:
        _cleanup(session_id)


def test_supervisor_stream_gets_technical_guide(monkeypatch):
    async def _must_not_run(*args, **kwargs):
        raise AssertionError("RAG pipeline should not be called for a site-guide question")

    monkeypatch.setattr(rag_service, "answer_events", _must_not_run)

    client = _client()
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"question": "تنظیمات سامانه چه بخش‌هایی دارد؟"},
        headers=SUPERVISOR,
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
        assert done["sources"] == []
        assert done["policy_version"] == "site-guide-v1"
        assert "Agentic V2" in done["answer"]
        assert "پیکربندی فعلی" in done["answer"]
    finally:
        _cleanup(session_id)
