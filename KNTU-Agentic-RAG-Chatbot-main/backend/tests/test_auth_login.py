"""Auth login contract tests for roadmap 1.5 (terms + remember-me)."""

import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient

from main import app
from services import users_service

client = TestClient(app)


def _credentials():
    record = users_service.get("student")
    assert record is not None
    return record["password"]


def test_login_without_terms_is_rejected():
    response = client.post(
        "/api/auth/login",
        json={"username": "student", "password": _credentials()},
    )
    assert response.status_code == 400
    assert "شرایط استفاده" in response.json()["detail"]


def test_login_with_wrong_password_returns_401_after_terms():
    response = client.post(
        "/api/auth/login",
        json={
            "username": "student",
            "password": "definitely-wrong",
            "accept_terms": True,
        },
    )
    assert response.status_code == 401


def test_login_records_terms_and_remember_window():
    response = client.post(
        "/api/auth/login",
        json={
            "username": "student",
            "password": _credentials(),
            "accept_terms": True,
            "remember_me": True,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "student"
    assert body["terms_accepted_at"]
    assert body["last_login_at"]
    assert body["remember_until"]

    record = users_service.get("student")
    assert record["terms_accepted_at"] == body["terms_accepted_at"]
    assert record["last_login_at"] == body["last_login_at"]
    assert record["remember_me"] is True


def test_login_without_remember_clears_previous_window():
    response = client.post(
        "/api/auth/login",
        json={
            "username": "student",
            "password": _credentials(),
            "accept_terms": True,
            "remember_me": False,
        },
    )
    assert response.status_code == 200
    assert response.json()["remember_until"] is None
    assert users_service.get("student")["remember_me"] is False
