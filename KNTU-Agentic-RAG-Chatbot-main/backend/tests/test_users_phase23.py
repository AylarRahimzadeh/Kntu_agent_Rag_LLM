"""Admin users (roadmap 2.3) API tests.

Covers the additive ``last_login_at`` field, the minimal per-user activity
endpoint and the existing authorization rules that the new drawer/bulk UI
relies on. Runs standalone:

    python tests/test_users_phase23.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import ChatMessage, ChatSession  # noqa: E402
from services import users_service  # noqa: E402

client = TestClient(app)
SUPER = {"X-Demo-User": "supervisor"}
FACULTY = {"X-Demo-User": "admin"}
STUDENT = {"X-Demo-User": "student"}
USERNAME = "TEST-PHASE23-USER"
PREFIX = "TEST-PHASE23-"


def _setup():
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    _cleanup()


def _cleanup():
    users_service.delete_user(USERNAME)
    db = SessionLocal()
    try:
        sessions = (
            db.query(ChatSession)
            .filter(ChatSession.username == USERNAME)
            .all()
        )
        for session in sessions:
            db.query(ChatMessage).filter(ChatMessage.session_id == session.id).delete(
                synchronize_session=False
            )
            db.delete(session)
        db.commit()
    finally:
        db.close()


def _create_user():
    response = client.post(
        "/api/admin/users",
        json={
            "username": USERNAME,
            "password": "test1234",
            "role": "student",
            "name": "کاربر آزمایشی فاز ۲.۳",
            "email": "test.phase23@example.com",
            "id_code": "99900023",
            "faculty": "مهندسی کامپیوتر",
        },
        headers=SUPER,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_list_users_exposes_last_login_and_question_count():
    _setup()
    try:
        response = client.get("/api/admin/users", headers=FACULTY)
        assert response.status_code == 200
        users = response.json()
        assert users
        for user in users:
            assert "last_login_at" in user
            assert "question_count" in user
    finally:
        _cleanup()


def test_activity_endpoint_returns_recent_questions():
    _setup()
    try:
        created = _create_user()
        db = SessionLocal()
        try:
            session = ChatSession(username=USERNAME, title=f"{PREFIX}گفتگو")
            db.add(session)
            db.flush()
            db.add(
                ChatMessage(
                    session_id=session.id,
                    role="user",
                    content="حداقل واحد فارغ‌التحصیلی چند است؟",
                )
            )
            db.add(
                ChatMessage(
                    session_id=session.id,
                    role="assistant",
                    content="پاسخ آزمایشی",
                )
            )
            db.commit()
        finally:
            db.close()

        response = client.get(f"/api/admin/users/{USERNAME}/activity", headers=FACULTY)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["username"] == USERNAME
        assert body["question_count"] >= 1
        assert "last_login_at" in body
        assert body["events"]
        assert body["events"][0]["type"] == "question"
        assert "فارغ‌التحصیلی" in body["events"][0]["title"]
        assert created["username"] == USERNAME
    finally:
        _cleanup()


def test_activity_unknown_user_is_404():
    response = client.get("/api/admin/users/does-not-exist/activity", headers=FACULTY)
    assert response.status_code == 404


def test_user_management_permissions_are_unchanged():
    _setup()
    try:
        assert client.get("/api/admin/users", headers=STUDENT).status_code == 403

        create_admin = client.post(
            "/api/admin/users",
            json={
                "username": f"{USERNAME}-ADMIN",
                "password": "test1234",
                "role": "admin",
                "name": "مسئول آزمایشی",
            },
            headers=FACULTY,
        )
        assert create_admin.status_code == 403
        users_service.delete_user(f"{USERNAME}-ADMIN")

        assert client.delete("/api/admin/users/supervisor", headers=SUPER).status_code == 400
    finally:
        _cleanup()


def main() -> int:
    import traceback

    tests = [value for key, value in sorted(globals().items()) if key.startswith("test_")]
    passed = failed = 0
    for test in tests:
        try:
            test()
            passed += 1
        except Exception:
            failed += 1
            print(f"FAIL {test.__name__}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {len(tests)} total")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
