"""Audit log (roadmap 4.4) API tests.

The endpoint is a read-only projection over the existing
``document_index_events`` table (no new table, no migration). These tests seed a
small clearly-prefixed data set, exercise every filter/page, and remove it again.
Runs standalone:

    python tests/test_audit_log_phase44.py
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from database import Base, SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from models import Document, DocumentIndexEvent  # noqa: E402

client = TestClient(app)
ADMIN = {"X-Demo-User": "supervisor"}
FACULTY = {"X-Demo-User": "admin"}
STUDENT = {"X-Demo-User": "student"}
PREFIX = "TEST-PHASE44-"
ALICE = "phase44_alice"
BOB = "phase44_bob"


def _cleanup():
    db = SessionLocal()
    try:
        ids = [
            row[0]
            for row in db.query(Document.id)
            .filter(Document.original_name.like(f"{PREFIX}%"))
            .all()
        ]
        if ids:
            db.query(DocumentIndexEvent).filter(
                DocumentIndexEvent.document_id.in_(ids)
            ).delete(synchronize_session=False)
            db.query(Document).filter(Document.id.in_(ids)).delete(
                synchronize_session=False
            )
        db.commit()
    finally:
        db.close()


def _seed():
    Base.metadata.create_all(bind=engine)
    _cleanup()
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        first = Document(
            filename="phase44-first.md",
            original_name=f"{PREFIX}آیین‌نامهٔ آزمون.md",
            file_type="markdown",
            uploaded_at=now - timedelta(hours=2),
            uploaded_by=ALICE,
            status="indexed",
            size_bytes=120,
            is_current=True,
            metadata_confirmed=True,
        )
        second = Document(
            filename="phase44-second.pdf",
            original_name=f"{PREFIX}دستورالعمل.pdf",
            file_type="pdf",
            uploaded_at=now - timedelta(days=10),
            uploaded_by=BOB,
            status="pending",
            size_bytes=240,
            is_current=True,
            metadata_confirmed=False,
        )
        db.add_all([first, second])
        db.flush()

        events = {
            "upload": DocumentIndexEvent(
                document_id=first.id,
                action="upload",
                status="indexed",
                detail="بارگذاری آزمایشی سند",
                actor=ALICE,
                created_at=now - timedelta(hours=1),
            ),
            "metadata": DocumentIndexEvent(
                document_id=first.id,
                action="metadata",
                status="error",
                detail="ویرایش شناسنامهٔ آزمایشی",
                actor=BOB,
                created_at=now - timedelta(hours=2),
            ),
            "status": DocumentIndexEvent(
                document_id=second.id,
                action="status",
                status="pending",
                detail="تغییر وضعیت آزمایشی",
                actor=None,
                created_at=now - timedelta(hours=3),
            ),
            "publish": DocumentIndexEvent(
                document_id=second.id,
                action="publish",
                status="indexed",
                detail="انتشار آزمایشی از ویزارد",
                actor=ALICE,
                created_at=now - timedelta(days=10),
            ),
        }
        db.add_all(list(events.values()))
        db.commit()
        return {
            "document_ids": (first.id, second.id),
            "event_ids": {key: event.id for key, event in events.items()},
        }
    finally:
        db.close()


def _ids(body):
    return [item["id"] for item in body["items"]]


def test_admin_sees_real_sorted_rows_and_facets():
    seeded = _seed()
    try:
        response = client.get("/api/admin/audit?page_size=50", headers=ADMIN)
        assert response.status_code == 200, response.text
        body = response.json()
        seed_ids = set(seeded["event_ids"].values())
        returned = set(_ids(body))
        assert seed_ids <= returned

        # Newest-first, stable.
        times = [item["created_at"] for item in body["items"]]
        assert times == sorted(times, reverse=True)

        by_id = {item["id"]: item for item in body["items"]}
        upload = by_id[seeded["event_ids"]["upload"]]
        assert upload["actor"] == ALICE
        assert upload["action"] == "upload"
        assert upload["action_label"] == "بارگذاری سند"
        assert upload["status"] == "indexed"
        assert upload["detail"] == "بارگذاری آزمایشی سند"
        assert upload["document_id"] == seeded["document_ids"][0]
        assert upload["document_name"] == f"{PREFIX}آیین‌نامهٔ آزمون.md"
        assert upload["document_type"] == "markdown"
        assert upload["created_at"]

        # A missing actor is reported honestly, without inventing a user.
        status_row = by_id[seeded["event_ids"]["status"]]
        assert status_row["actor"] is None
        assert status_row["document_type"] == "pdf"

        assert ALICE in body["facets"]["actors"]
        assert BOB in body["facets"]["actors"]
        action_values = {item["value"] for item in body["facets"]["actions"]}
        assert {"upload", "metadata", "status", "publish"} <= action_values
        assert {"indexed", "error", "pending"} <= set(body["facets"]["statuses"])

        assert body["page"] == 1
        assert body["page_size"] == 50
        assert body["total"] >= len(seed_ids)
        assert body["pages"] >= 1
    finally:
        _cleanup()


def test_filters_actor_action_status_and_time_range():
    seeded = _seed()
    try:
        actor = client.get(f"/api/admin/audit?actor={ALICE}&page_size=50", headers=ADMIN)
        assert actor.status_code == 200
        actor_body = actor.json()
        assert actor_body["total"] == 2
        assert {item["actor"] for item in actor_body["items"]} == {ALICE}

        action = client.get("/api/admin/audit?action=metadata&page_size=50", headers=ADMIN)
        assert action.status_code == 200
        action_body = action.json()
        assert action_body["total"] == 1
        assert action_body["items"][0]["id"] == seeded["event_ids"]["metadata"]

        status = client.get("/api/admin/audit?status=error&page_size=50", headers=ADMIN)
        assert status.status_code == 200
        status_body = status.json()
        assert status_body["total"] == 1
        assert status_body["items"][0]["status"] == "error"

        recent = client.get(
            f"/api/admin/audit?actor={ALICE}&days=3&page_size=50", headers=ADMIN
        )
        assert recent.status_code == 200
        recent_body = recent.json()
        assert recent_body["total"] == 1
        assert recent_body["items"][0]["id"] == seeded["event_ids"]["upload"]

        old = client.get(
            f"/api/admin/audit?actor={ALICE}&days=30&page_size=50", headers=ADMIN
        )
        assert old.status_code == 200
        assert old.json()["total"] == 2

        missing = client.get("/api/admin/audit?actor=phase44_nobody", headers=ADMIN)
        assert missing.status_code == 200
        assert missing.json()["items"] == []
        assert missing.json()["total"] == 0
        assert missing.json()["pages"] == 1
    finally:
        _cleanup()


def test_server_pagination_and_clamps_an_out_of_range_page():
    seeded = _seed()
    try:
        first = client.get(
            f"/api/admin/audit?actor={ALICE}&page=1&page_size=1", headers=ADMIN
        )
        assert first.status_code == 200
        first_body = first.json()
        assert first_body["total"] == 2
        assert first_body["pages"] == 2
        assert len(first_body["items"]) == 1
        assert first_body["items"][0]["id"] == seeded["event_ids"]["upload"]

        second = client.get(
            f"/api/admin/audit?actor={ALICE}&page=2&page_size=1", headers=ADMIN
        )
        assert second.status_code == 200
        assert second.json()["items"][0]["id"] == seeded["event_ids"]["publish"]

        clamped = client.get(
            f"/api/admin/audit?actor={ALICE}&page=99&page_size=1", headers=ADMIN
        )
        assert clamped.status_code == 200
        clamped_body = clamped.json()
        assert clamped_body["page"] == 2
        assert clamped_body["items"][0]["id"] == seeded["event_ids"]["publish"]
    finally:
        _cleanup()


def test_only_admins_can_read_and_validation_is_enforced():
    assert client.get("/api/admin/audit").status_code == 403
    assert client.get("/api/admin/audit", headers=STUDENT).status_code == 403
    assert (
        client.get("/api/admin/audit", headers={"X-Demo-User": "no-such-user"}).status_code
        == 403
    )
    # Both admin tiers (faculty + super) are allowed.
    assert client.get("/api/admin/audit", headers=FACULTY).status_code == 200

    assert client.get("/api/admin/audit?days=0", headers=ADMIN).status_code == 422
    assert client.get("/api/admin/audit?days=3651", headers=ADMIN).status_code == 422
    assert client.get("/api/admin/audit?page=0", headers=ADMIN).status_code == 422
    assert client.get("/api/admin/audit?page_size=0", headers=ADMIN).status_code == 422
    assert client.get("/api/admin/audit?page_size=51", headers=ADMIN).status_code == 422


def test_read_only_endpoint_does_not_change_event_rows():
    seeded = _seed()
    try:
        db = SessionLocal()
        try:
            before_events = db.query(DocumentIndexEvent).count()
            before_docs = db.query(Document).count()
        finally:
            db.close()

        for _ in range(3):
            response = client.get(
                f"/api/admin/audit?actor={ALICE}&page_size=1", headers=ADMIN
            )
            assert response.status_code == 200

        db = SessionLocal()
        try:
            assert db.query(DocumentIndexEvent).count() == before_events
            assert db.query(Document).count() == before_docs
            assert (
                db.query(DocumentIndexEvent)
                .filter(DocumentIndexEvent.id == seeded["event_ids"]["upload"])
                .count()
                == 1
            )
        finally:
            db.close()
    finally:
        _cleanup()


def test_empty_database_returns_an_empty_page():
    _cleanup()
    response = client.get("/api/admin/audit?actor=phase44_nobody", headers=ADMIN)
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["total"] == 0
    assert body["page"] == 1
    assert body["pages"] == 1


def main() -> int:
    import traceback

    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in tests:
        try:
            fn()
            passed += 1
            print(f"PASS {fn.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL {fn.__name__}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {len(tests)} total")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
