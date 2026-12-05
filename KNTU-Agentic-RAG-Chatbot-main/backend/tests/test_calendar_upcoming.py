"""Student calendar look-ahead tests (roadmap 1.2).

The endpoint is a rolling window that starts at *today*, so fixtures are
created relative to the current date (not a fixed 2030 month) and removed in a
``finally`` block.

Run standalone (no pytest needed):

    python tests/test_calendar_upcoming.py
"""
from __future__ import annotations

import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import CalendarEvent  # noqa: E402

client = TestClient(app)
ADMIN = {"X-Demo-User": "admin"}
STUDENT = {"X-Demo-User": "student"}

PREFIX = "TEST-UPCOMING-"
TODAY = date.today()


def _iso(days: int) -> str:
    return (TODAY + timedelta(days=days)).isoformat()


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
        db.commit()
    finally:
        db.close()


def _create(title: str, start: str, end: str | None = None, **overrides):
    payload = {
        "title": f"{PREFIX}{title}",
        "event_type": "other",
        "audience": "all",
        "start_date": start,
        "end_date": end,
    }
    payload.update(overrides)
    return client.post("/api/admin/calendar/events", json=payload, headers=ADMIN)


def test_upcoming_requires_auth():
    _setup()
    assert client.get("/api/calendar/upcoming").status_code == 401


def test_upcoming_window_and_payload():
    _setup()
    try:
        near = _create("near", _iso(7), _iso(9)).json()
        ongoing = _create("ongoing", _iso(-1), _iso(2)).json()
        far = _create("far", _iso(60), _iso(61)).json()
        past = _create("past", _iso(-30), _iso(-25)).json()

        response = client.get("/api/calendar/upcoming?days=30", headers=STUDENT)
        assert response.status_code == 200, response.text
        body = response.json()

        assert body["start"] == TODAY.isoformat()
        assert body["end"] == _iso(30)
        assert "notes" not in body  # private notes never leak to students

        ids = [event["id"] for event in body["events"]]
        assert near["id"] in ids
        assert ongoing["id"] in ids  # started yesterday, still relevant
        assert far["id"] not in ids
        assert past["id"] not in ids
    finally:
        _cleanup()


def test_upcoming_limit_and_ordering():
    _setup()
    try:
        first = _create("a", _iso(5)).json()
        second = _create("b", _iso(6)).json()
        third = _create("c", _iso(7)).json()

        response = client.get("/api/calendar/upcoming?days=30&limit=2", headers=STUDENT)
        assert response.status_code == 200, response.text
        events = response.json()["events"]
        assert len(events) == 2
        # The demo DB can already contain events inside this window, so assert
        # the global contract (cap + ascending order) instead of assuming the
        # fixture events are the only rows in the table.
        assert [event["start_date"] for event in events] == sorted(
            event["start_date"] for event in events
        )
        assert third["id"] not in [event["id"] for event in events]
    finally:
        _cleanup()


def test_upcoming_rejects_bad_window():
    _setup()
    assert client.get("/api/calendar/upcoming?days=0", headers=STUDENT).status_code == 422
    assert client.get("/api/calendar/upcoming?days=999", headers=STUDENT).status_code == 422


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
