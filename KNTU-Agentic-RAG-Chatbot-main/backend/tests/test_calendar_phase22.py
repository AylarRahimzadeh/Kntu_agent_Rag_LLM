"""Management calendar (roadmap 2.2) API tests.

Covers range overlap, multi-day events, the holiday type, private per-officer
notes and the read-only student look-ahead. Runs standalone:

    python tests/test_calendar_phase22.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import CalendarEvent, DailyNote  # noqa: E402

client = TestClient(app)
ADMIN = {"X-Demo-User": "admin"}
STUDENT = {"X-Demo-User": "student"}
PREFIX = "TEST-PHASE22-"
NOTE_START = "2031-03-01"
NOTE_END = "2031-03-10"


def _setup():
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    _cleanup()


def _cleanup():
    db = SessionLocal()
    try:
        db.query(CalendarEvent).filter(CalendarEvent.title.like(f"{PREFIX}%")).delete(
            synchronize_session=False
        )
        db.query(DailyNote).filter(
            DailyNote.username == "admin",
            DailyNote.note_date >= NOTE_START,
            DailyNote.note_date <= NOTE_END,
        ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _create(title: str, start: str, end: str | None = None, **overrides):
    payload = {
        "title": f"{PREFIX}{title}",
        "description": "توضیح آزمایشی",
        "event_type": "other",
        "audience": "all",
        "start_date": start,
        "end_date": end,
    }
    payload.update(overrides)
    return client.post("/api/admin/calendar/events", json=payload, headers=ADMIN)


def _range(start: str, end: str, headers=ADMIN):
    return client.get(
        "/api/admin/calendar", params={"start": start, "end": end}, headers=headers
    )


def test_admin_calendar_requires_officer_role():
    _setup()
    assert _range("2031-03-01", "2031-03-31", headers=STUDENT).status_code == 403
    assert _range("2031-03-01", "2031-03-31").status_code == 200


def test_multi_day_event_overlaps_range_and_is_not_repeated():
    _setup()
    try:
        created = _create("multi", "2031-03-02", "2031-03-05", event_type="exam")
        assert created.status_code == 201, created.text
        event_id = created.json()["id"]

        inside = _range("2031-03-04", "2031-03-04").json()["events"]
        assert [event["id"] for event in inside] == [event_id]

        covering = _range("2031-03-01", "2031-03-10").json()["events"]
        # One row per event, not one row per day.
        assert [event["id"] for event in covering].count(event_id) == 1

        outside = _range("2031-03-06", "2031-03-10").json()["events"]
        assert event_id not in [event["id"] for event in outside]
    finally:
        _cleanup()


def test_holiday_type_is_accepted_and_invalid_types_are_rejected():
    _setup()
    try:
        holiday = _create("holiday", "2031-03-08", event_type="holiday", audience="all")
        assert holiday.status_code == 201, holiday.text
        assert holiday.json()["event_type"] == "holiday"

        invalid = _create("bad", "2031-03-09", event_type="not-a-type")
        assert invalid.status_code == 422

        reversed_range = _create("reversed", "2031-03-09", "2031-03-01")
        assert reversed_range.status_code == 422
    finally:
        _cleanup()


def test_notes_are_private_and_upsert_once_per_day():
    _setup()
    try:
        first = client.put(
            "/api/admin/calendar/notes",
            params={"date": NOTE_START},
            json={"content": "یادداشت اول"},
            headers=ADMIN,
        )
        assert first.status_code == 200, first.text

        second = client.put(
            "/api/admin/calendar/notes",
            params={"date": NOTE_START},
            json={"content": "یادداشت ویرایش‌شده"},
            headers=ADMIN,
        )
        assert second.status_code == 200, second.text

        payload = _range(NOTE_START, NOTE_END).json()
        notes = [note for note in payload["notes"] if note["note_date"] == NOTE_START]
        assert len(notes) == 1
        assert notes[0]["content"] == "یادداشت ویرایش‌شده"

        # Notes never leak through the student look-ahead or the officer-only
        # note endpoint being called with a student header.
        assert client.get(
            "/api/calendar/upcoming", headers=STUDENT
        ).status_code == 200
        assert client.get(
            "/api/admin/calendar/notes", params={"date": NOTE_START}, headers=STUDENT
        ).status_code == 403
    finally:
        _cleanup()


def test_update_and_delete_event():
    _setup()
    try:
        created = _create("edit", "2031-03-02").json()
        updated = client.patch(
            f"/api/admin/calendar/events/{created['id']}",
            json={"title": f"{PREFIX}edited", "end_date": "2031-03-04"},
            headers=ADMIN,
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["title"] == f"{PREFIX}edited"
        assert updated.json()["end_date"] == "2031-03-04"

        deleted = client.delete(
            f"/api/admin/calendar/events/{created['id']}", headers=ADMIN
        )
        assert deleted.status_code == 204
        remaining = _range("2031-03-01", "2031-03-10").json()["events"]
        assert created["id"] not in [event["id"] for event in remaining]
    finally:
        _cleanup()


def test_upcoming_includes_holiday_without_notes():
    _setup()
    try:
        from datetime import date, timedelta

        target = date.today() + timedelta(days=3)
        created = _create(
            "upcoming-holiday",
            target.isoformat(),
            event_type="holiday",
        ).json()
        response = client.get("/api/calendar/upcoming?days=10", headers=STUDENT)
        assert response.status_code == 200, response.text
        body = response.json()
        assert "notes" not in body
        assert created["id"] in [event["id"] for event in body["events"]]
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
