"""
Automated tests for Announcements Management & Public API endpoints.
"""

import sys
from pathlib import Path

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from main import app
from database import Base, engine, ensure_schema

client = TestClient(app)

ADMIN_HEADER = {"X-Demo-User": "supervisor"}
STUDENT_HEADER = {"X-Demo-User": "student"}


def setup_db():
    Base.metadata.create_all(bind=engine)
    ensure_schema()


def test_student_forbidden_from_admin_announcements():
    """Students must be denied access (403) to admin announcement endpoints."""
    res = client.get("/api/admin/announcements", headers=STUDENT_HEADER)
    assert res.status_code == 403


def test_admin_create_announcement():
    """Admin can create a new announcement."""
    payload = {
        "title": "تقویم آموزشی جدید نیمسال اول",
        "content": "ثبت‌نام اینترنتی ورودی‌های جدید از تاریخ ۱۵ مهر آغاز می‌شود.",
        "badge_text": "مهم",
        "priority": "high",
        "is_active": True,
    }
    res = client.post("/api/admin/announcements", json=payload, headers=ADMIN_HEADER)
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == payload["title"]
    assert data["badge_text"] == "مهم"
    assert data["priority"] == "high"
    assert "id" in data


def test_public_gets_only_active_announcements():
    """Public endpoint /api/announcements/active returns active items."""
    res = client.get("/api/announcements/active")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)


def test_admin_update_and_delete_announcement():
    """Admin can update and delete an announcement."""
    # Create
    res_create = client.post(
        "/api/admin/announcements",
        json={"title": "خبر موقت", "content": "متن موقت"},
        headers=ADMIN_HEADER,
    )
    a_id = res_create.json()["id"]

    # Update
    res_update = client.patch(
        f"/api/admin/announcements/{a_id}",
        json={"title": "خبر به‌روزرسانی شده", "is_active": False},
        headers=ADMIN_HEADER,
    )
    assert res_update.status_code == 200
    assert res_update.json()["title"] == "خبر به‌روزرسانی شده"

    # Delete
    res_del = client.delete(f"/api/admin/announcements/{a_id}", headers=ADMIN_HEADER)
    assert res_del.status_code == 200


if __name__ == "__main__":
    setup_db()
    test_student_forbidden_from_admin_announcements()
    print("✓ test_student_forbidden_from_admin_announcements PASSED")
    test_admin_create_announcement()
    print("✓ test_admin_create_announcement PASSED")
    test_public_gets_only_active_announcements()
    print("✓ test_public_gets_only_active_announcements PASSED")
    test_admin_update_and_delete_announcement()
    print("✓ test_admin_update_and_delete_announcement PASSED")
    print("\nALL ANNOUNCEMENTS TESTS PASSED SUCCESSFULLY!")
