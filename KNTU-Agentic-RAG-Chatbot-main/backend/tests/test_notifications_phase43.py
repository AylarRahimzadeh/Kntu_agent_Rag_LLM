"""Notifications center (roadmap 4.3) API tests.

The feed is derived from existing records, so these tests create a small,
clearly-prefixed data set and then remove it. No notification table exists.
Runs standalone:

    python tests/test_notifications_phase43.py
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import (  # noqa: E402
    Announcement,
    ChatMessage,
    ChatSession,
    Document,
    IngestionJob,
)
from services import notification_service, system_events  # noqa: E402

client = TestClient(app)
ADMIN = {"X-Demo-User": "supervisor"}
STUDENT = {"X-Demo-User": "student"}

PREFIX = "TEST-PHASE43-"
SYSTEM_CODE = "test_phase43_event"


def _setup():
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    _cleanup()
    system_events.clear()


def _cleanup():
    db = SessionLocal()
    try:
        sessions = (
            db.query(ChatSession)
            .filter(ChatSession.username.in_(("student", "other-phase43")))
            .all()
        )
        for session in sessions:
            messages = (
                db.query(ChatMessage)
                .filter(ChatMessage.session_id == session.id)
                .all()
            )
            if any((message.content or "").startswith(PREFIX) for message in messages):
                db.query(ChatMessage).filter(
                    ChatMessage.session_id == session.id
                ).delete(synchronize_session=False)
                db.delete(session)
        db.query(Document).filter(
            Document.original_name.like(f"{PREFIX}%")
        ).delete(synchronize_session=False)
        db.query(IngestionJob).filter(
            IngestionJob.original_filename.like(f"{PREFIX}%")
        ).delete(synchronize_session=False)
        db.query(Announcement).filter(
            Announcement.title.like(f"{PREFIX}%")
        ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _seed():
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        document = Document(
            filename="phase43.md",
            original_name=f"{PREFIX}سند اعلان",
            file_type="markdown",
            uploaded_at=now - timedelta(minutes=4),
            uploaded_by="supervisor",
            status="indexed",
            size_bytes=100,
            is_current=True,
            metadata_confirmed=True,
        )
        job = IngestionJob(
            created_by="supervisor",
            original_filename=f"{PREFIX}job.pdf",
            status="FAILED",
            pdf_path="phase43.pdf",
            updated_at=now - timedelta(minutes=3),
        )
        feedback_session = ChatSession(
            username="student", title=f"{PREFIX}گفتگو بازخورد"
        )
        answer_session = ChatSession(
            username="student", title=f"{PREFIX}گفتگو پاسخ"
        )
        other_session = ChatSession(
            username="other-phase43", title=f"{PREFIX}گفتگوی کاربر دیگر"
        )
        db.add_all([document, job, feedback_session, answer_session, other_session])
        db.flush()

        feedback = ChatMessage(
            session_id=feedback_session.id,
            role="assistant",
            content=f"{PREFIX}پاسخ با بازخورد منفی",
            feedback="down",
            created_at=now - timedelta(minutes=2),
        )
        answer = ChatMessage(
            session_id=answer_session.id,
            role="assistant",
            content=f"{PREFIX}پاسخ تازه",
            created_at=now - timedelta(minutes=1),
        )
        other_answer = ChatMessage(
            session_id=other_session.id,
            role="assistant",
            content=f"{PREFIX}پاسخ کاربر دیگر",
            created_at=now,
        )
        db.add_all([feedback, answer, other_answer])

        admin_announcement = Announcement(
            title=f"{PREFIX}اطلاعیه مدیران",
            content="متن آزمایشی اطلاعیه مدیران",
            badge_text="آزمون",
            priority="high",
            display_order=-1000,
            is_active=True,
            audience="admins",
            is_archived=False,
            created_at=now - timedelta(minutes=5),
        )
        student_announcement = Announcement(
            title=f"{PREFIX}اطلاعیه دانشجویان",
            content="متن آزمایشی اطلاعیه دانشجویان",
            badge_text="آزمون",
            priority="low",
            display_order=-999,
            is_active=True,
            audience="students",
            is_archived=False,
            created_at=now - timedelta(minutes=6),
        )
        db.add_all([admin_announcement, student_announcement])
        db.commit()

        system_events.record(
            SYSTEM_CODE,
            f"{PREFIX}رخداد آزمایشی سامانه",
            level="warning",
        )

        return {
            "document_id": document.id,
            "job_id": job.id,
            "feedback_id": feedback.id,
            "answer_id": answer.id,
            "other_answer_id": other_answer.id,
            "admin_announcement_id": admin_announcement.id,
            "student_announcement_id": student_announcement.id,
        }
    finally:
        db.close()


def _ids(body):
    return {item["id"] for item in body["items"]}


def test_admin_feed_uses_real_records_and_is_sorted():
    _setup()
    ids = _seed()
    try:
        response = client.get("/api/notifications?limit=20", headers=ADMIN)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["items"]
        item_ids = _ids(body)

        assert f"document-{ids['document_id']}" in item_ids
        assert f"job-{ids['job_id']}" in item_ids
        assert f"feedback-{ids['feedback_id']}" in item_ids
        assert f"announcement-{ids['admin_announcement_id']}" in item_ids
        assert any(item_id.startswith(f"system-{SYSTEM_CODE}-") for item_id in item_ids)

        kinds = {item["kind"] for item in body["items"]}
        assert {"system", "job", "document", "feedback", "announcement"} <= kinds
        assert "answer" not in kinds

        for item in body["items"]:
            assert item["ts"]
            assert item["title"]
            assert item["severity"] in {"info", "success", "warning", "error"}
            assert item["kind"] in {
                "system",
                "document",
                "job",
                "feedback",
                "announcement",
                "answer",
            }

        times = [item["ts"] for item in body["items"]]
        assert times == sorted(times, reverse=True)
    finally:
        _cleanup()
        system_events.clear()


def test_student_feed_is_scoped_to_self_and_audience():
    _setup()
    ids = _seed()
    try:
        response = client.get("/api/notifications?limit=20", headers=STUDENT)
        assert response.status_code == 200, response.text
        body = response.json()
        item_ids = _ids(body)
        kinds = {item["kind"] for item in body["items"]}

        assert kinds <= {"announcement", "answer"}
        assert f"answer-{ids['answer_id']}" in item_ids
        assert f"answer-{ids['other_answer_id']}" not in item_ids
        assert f"announcement-{ids['student_announcement_id']}" in item_ids
        assert f"announcement-{ids['admin_announcement_id']}" not in item_ids
        assert not any(
            item_id.startswith(("job-", "document-", "feedback-", "system-"))
            for item_id in item_ids
        )
    finally:
        _cleanup()
        system_events.clear()


def test_limit_and_validation():
    _setup()
    _seed()
    try:
        limited = client.get("/api/notifications?limit=2", headers=ADMIN)
        assert limited.status_code == 200
        assert len(limited.json()["items"]) == 2

        assert client.get("/api/notifications?limit=0", headers=ADMIN).status_code == 422
        assert client.get("/api/notifications?days=0", headers=ADMIN).status_code == 422
        assert client.get("/api/notifications?days=31", headers=ADMIN).status_code == 422
    finally:
        _cleanup()
        system_events.clear()


def test_empty_database_returns_an_empty_feed():
    system_events.clear()
    memory_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=memory_engine)
    session = sessionmaker(bind=memory_engine)()
    try:
        body = notification_service.get_notifications(
            session, {"username": "nobody", "role": "student"}
        )
        assert body["items"] == []
        assert body["generated_at"]
    finally:
        session.close()
        memory_engine.dispose()


def test_authentication_is_required():
    response = client.get("/api/notifications")
    assert response.status_code == 401
    assert client.get("/api/notifications", headers={"X-Demo-User": "no-such-user"}).status_code == 401


def main() -> int:
    import traceback

    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in tests:
        try:
            fn()
            passed += 1
        except Exception:
            failed += 1
            print(f"FAIL {fn.__name__}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {len(tests)} total")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
