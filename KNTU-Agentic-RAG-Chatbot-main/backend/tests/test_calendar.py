"""Management calendar API tests (events + private daily notes).

Uses the real app with the demo auth shim.  All fixtures live in 2030 so they
never collide with real data, and are removed in ``finally`` blocks.

Run standalone (no pytest needed):

    python tests/test_calendar.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import DailyNote  # noqa: E402

client = TestClient(app)
ADMIN = {"X-Demo-User": "admin"}
SUPER = {"X-Demo-User": "supervisor"}
STUDENT = {"X-Demo-User": "student"}

MONTH = "2030-05"
DATE = "2030-05-12"


def _setup():
    Base.metadata.create_all(bind=engine)
    ensure_schema()


def _cleanup():
    db = SessionLocal()
    try:
        db.query(DailyNote).filter(DailyNote.note_date.like("2030-%")).delete(
            synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


def _create(**overrides):
    payload = {
        "title": "حذف و اضافه کارشناسی",
        "description": "پنجره حذف و اضافه",
        "event_type": "add_drop",
        "audience": "bachelor",
        "start_date": DATE,
        "end_date": "2030-05-16",
    }
    payload.update(overrides)
    return client.post("/api/admin/calendar/events", json=payload, headers=ADMIN)


# ---------------------------------------------------------------------------
# Access control
# ---------------------------------------------------------------------------

def test_students_cannot_read_the_calendar():
    r = client.get(f"/api/admin/calendar?month={MONTH}", headers=STUDENT)
    assert r.status_code == 403
    assert client.post("/api/admin/calendar/events", json={}, headers=STUDENT).status_code == 403


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

def test_event_crud_and_month_filtering():
    _setup()
    created = None
    try:
        r = _create()
        assert r.status_code == 201, r.text
        created = r.json()
        assert created["audience"] == "bachelor"
        assert created["created_by"] == "admin"

        month = client.get(f"/api/admin/calendar?month={MONTH}", headers=ADMIN).json()
        ids = [e["id"] for e in month["events"]]
        assert created["id"] in ids

        # An event that starts in April but ends in May must show up in May.
        april = _create(
            title="بازه طولانی",
            start_date="2030-04-28",
            end_date="2030-05-03",
        ).json()
        month = client.get(f"/api/admin/calendar?month={MONTH}", headers=ADMIN).json()
        assert april["id"] in [e["id"] for e in month["events"]]

        # Update
        upd = client.patch(
            f"/api/admin/calendar/events/{created['id']}",
            json={"title": "حذف و اضافه (تمدید شد)", "end_date": "2030-05-18"},
            headers=ADMIN,
        )
        assert upd.status_code == 200
        assert upd.json()["title"] == "حذف و اضافه (تمدید شد)"
        assert upd.json()["end_date"] == "2030-05-18"

        # Delete both
        assert client.delete(
            f"/api/admin/calendar/events/{created['id']}", headers=ADMIN
        ).status_code == 204
        assert client.delete(
            f"/api/admin/calendar/events/{april['id']}", headers=ADMIN
        ).status_code == 204
        assert client.delete(
            f"/api/admin/calendar/events/{created['id']}", headers=ADMIN
        ).status_code == 404
        created = None
    finally:
        if created:
            client.delete(f"/api/admin/calendar/events/{created['id']}", headers=ADMIN)


def test_event_validation():
    _setup()
    bad_range = _create(start_date="2030-05-20", end_date="2030-05-10")
    assert bad_range.status_code == 422

    bad_date = _create(start_date="12/05/2030")
    assert bad_date.status_code == 422

    bad_type = _create(event_type="party")
    assert bad_type.status_code == 422

    empty_title = _create(title="   ")
    assert empty_title.status_code == 422

    bad_month = client.get("/api/admin/calendar?month=2030-13", headers=ADMIN)
    assert bad_month.status_code == 422


def test_multi_audience_events_coexist():
    _setup()
    ids = []
    try:
        for audience in ("bachelor", "master", "phd", "all"):
            r = _create(audience=audience, title=f"بازه {audience}")
            assert r.status_code == 201, r.text
            ids.append(r.json()["id"])
        month = client.get(f"/api/admin/calendar?month={MONTH}", headers=ADMIN).json()
        assert {e["audience"] for e in month["events"]} >= {"bachelor", "master", "phd", "all"}
    finally:
        for event_id in ids:
            client.delete(f"/api/admin/calendar/events/{event_id}", headers=ADMIN)


# ---------------------------------------------------------------------------
# Personal notes
# ---------------------------------------------------------------------------

def test_notes_are_private_per_officer_and_upserted():
    _setup()
    try:
        r = client.put(
            "/api/admin/calendar/notes",
            params={"date": DATE},
            json={"content": "پیگیری پرونده دانشجوی مشروط"},
            headers=ADMIN,
        )
        assert r.status_code == 200, r.text
        assert r.json()["content"] == "پیگیری پرونده دانشجوی مشروط"

        # Upsert, not duplicate
        client.put(
            "/api/admin/calendar/notes",
            params={"date": DATE},
            json={"content": "به‌روزشده"},
            headers=ADMIN,
        )
        got = client.get(
            "/api/admin/calendar/notes", params={"date": DATE}, headers=ADMIN
        ).json()
        assert got["content"] == "به‌روزشده"

        # Another officer must not see it
        other = client.get(
            "/api/admin/calendar/notes", params={"date": DATE}, headers=SUPER
        )
        assert other.status_code == 200
        assert other.json() is None

        month = client.get(f"/api/admin/calendar?month={MONTH}", headers=ADMIN).json()
        assert DATE in [n["note_date"] for n in month["notes"]]
        assert month["notes"][0]["content"] == "به‌روزشده"

        month_other = client.get(
            f"/api/admin/calendar?month={MONTH}", headers=SUPER
        ).json()
        assert month_other["notes"] == []
    finally:
        _cleanup()


def test_note_date_validation():
    _setup()
    r = client.get("/api/admin/calendar/notes", params={"date": "2030/05/12"}, headers=ADMIN)
    assert r.status_code == 422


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
