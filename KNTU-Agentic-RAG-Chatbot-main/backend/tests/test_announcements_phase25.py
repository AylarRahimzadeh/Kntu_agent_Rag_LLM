"""
Phase 2.5 backend tests — announcement scheduling, audience and archive.

Run directly:
    cd backend
    .\\.venv\\Scripts\\python.exe tests/test_announcements_phase25.py
"""

import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from main import app
from database import Base, engine, ensure_schema

client = TestClient(app)
ADMIN_HEADER = {"X-Demo-User": "supervisor"}


def setup_db():
    Base.metadata.create_all(bind=engine)
    ensure_schema()


def _title(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _iso(delta_minutes: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=delta_minutes)).isoformat()


def _create(payload):
    res = client.post("/api/admin/announcements", json=payload, headers=ADMIN_HEADER)
    assert res.status_code == 200, res.text
    return res.json()


def _delete(announcement_id):
    client.delete(f"/api/admin/announcements/{announcement_id}", headers=ADMIN_HEADER)


def test_create_scheduling_audience_and_defaults():
    """New fields persist and old-shaped payloads receive compatible defaults."""
    created = []
    try:
        full = _create(
            {
                "title": _title("زمان‌بندی"),
                "content": "متن آزمایشی برای بازهٔ انتشار.",
                "starts_at": _iso(-30),
                "ends_at": _iso(120),
                "audience": "students",
                "priority": "high",
                "is_active": True,
            }
        )
        created.append(full["id"])
        assert full["audience"] == "students"
        assert full["is_archived"] is False
        assert full["starts_at"] is not None
        assert full["ends_at"] is not None

        legacy = _create(
            {
                "title": _title("قدیمی"),
                "content": "payload فقط با فیلدهای قدیمی ساخته می‌شود.",
            }
        )
        created.append(legacy["id"])
        assert legacy["audience"] == "all"
        assert legacy["is_archived"] is False
        assert legacy["starts_at"] is None
        assert legacy["ends_at"] is None
        assert legacy["priority"] == "medium"
        assert legacy["is_active"] is True
    finally:
        for item_id in created:
            _delete(item_id)


def test_update_schedule_audience_and_archive():
    """PATCH can change the window/audience, archive and clear a bound."""
    item = _create({"title": _title("ویرایش"), "content": "متن ویرایش."})
    try:
        res = client.patch(
            f"/api/admin/announcements/{item['id']}",
            json={
                "starts_at": _iso(-10),
                "ends_at": _iso(60),
                "audience": "admins",
                "is_archived": True,
            },
            headers=ADMIN_HEADER,
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["audience"] == "admins"
        assert data["is_archived"] is True
        assert data["starts_at"] is not None

        cleared = client.patch(
            f"/api/admin/announcements/{item['id']}",
            json={"starts_at": None, "ends_at": None, "is_archived": False},
            headers=ADMIN_HEADER,
        )
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["starts_at"] is None
        assert cleared.json()["ends_at"] is None
        assert cleared.json()["is_archived"] is False
    finally:
        _delete(item["id"])


def test_invalid_time_window_rejected():
    """`ends_at` before `starts_at` is rejected on create and update."""
    res = client.post(
        "/api/admin/announcements",
        json={
            "title": _title("بازهٔ نامعتبر"),
            "content": "متن.",
            "starts_at": _iso(120),
            "ends_at": _iso(60),
        },
        headers=ADMIN_HEADER,
    )
    assert res.status_code == 400
    assert "بعد از زمان شروع" in res.json()["detail"]

    item = _create({"title": _title("ویرایش بازه"), "content": "متن."})
    try:
        bad = client.patch(
            f"/api/admin/announcements/{item['id']}",
            json={"starts_at": _iso(180), "ends_at": _iso(120)},
            headers=ADMIN_HEADER,
        )
        assert bad.status_code == 400
    finally:
        _delete(item["id"])


def test_public_active_filters_schedule_archive_and_inactive():
    """Only active, non-archived rows inside the window reach the public API."""
    ids = {}
    try:
        ids["current"] = _create(
            {
                "title": _title("فعال اکنون"),
                "content": "این اطلاعیه باید در پاسخ عمومی باشد.",
                "starts_at": _iso(-10),
                "ends_at": _iso(30),
            }
        )["id"]
        ids["future"] = _create(
            {
                "title": _title("زمان‌بندی‌شده"),
                "content": "هنوز منتشر نشده است.",
                "starts_at": _iso(60),
                "ends_at": _iso(120),
            }
        )["id"]
        ids["expired"] = _create(
            {
                "title": _title("منقضی"),
                "content": "بازهٔ انتشار گذشته است.",
                "starts_at": _iso(-120),
                "ends_at": _iso(-60),
            }
        )["id"]
        ids["archived"] = _create(
            {
                "title": _title("آرشیو"),
                "content": "آرشیو شده است.",
                "is_archived": True,
            }
        )["id"]
        ids["inactive"] = _create(
            {
                "title": _title("غیرفعال"),
                "content": "غیرفعال است.",
                "is_active": False,
            }
        )["id"]

        res = client.get("/api/announcements/active")
        assert res.status_code == 200
        public_ids = {item["id"] for item in res.json()}
        assert ids["current"] in public_ids
        for key in ("future", "expired", "archived", "inactive"):
            assert ids[key] not in public_ids, key

        # New fields are additive and present in the public payload.
        current = next(item for item in res.json() if item["id"] == ids["current"])
        assert current["audience"] == "all"
        assert current["is_archived"] is False
        assert "starts_at" in current and "ends_at" in current
    finally:
        for item_id in ids.values():
            _delete(item_id)


if __name__ == "__main__":
    setup_db()
    tests = [
        test_create_scheduling_audience_and_defaults,
        test_update_schedule_audience_and_archive,
        test_invalid_time_window_rejected,
        test_public_active_filters_schedule_archive_and_inactive,
    ]
    for test in tests:
        test()
        print(f"PASSED {test.__name__}")
    print("\nALL ANNOUNCEMENTS PHASE 2.5 TESTS PASSED SUCCESSFULLY!")
