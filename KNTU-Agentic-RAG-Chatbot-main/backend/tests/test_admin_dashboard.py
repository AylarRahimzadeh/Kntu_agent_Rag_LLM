"""Admin dashboard contract tests (roadmap 1.3).

Covers the three read-only endpoints the dashboard uses:
``/api/admin/analytics`` (range windows + trends), ``/api/admin/operations``
(tasks + activity) and ``/api/admin/engine-health`` (live/mock snapshot).

Run standalone (no pytest needed):

    python tests/test_admin_dashboard.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import ChatMessage, ChatSession, Document  # noqa: E402
from services import rag_remote  # noqa: E402

client = TestClient(app)
ADMIN = {"X-Demo-User": "admin"}
STUDENT = {"X-Demo-User": "student"}

PREFIX = "TEST-DASHBOARD-"
BUCKETS = {7: 7, 30: 10, 90: 13}


def _setup():
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    _cleanup()


def _cleanup():
    db = SessionLocal()
    try:
        db.query(Document).filter(Document.original_name.like(f"{PREFIX}%")).delete(
            synchronize_session=False
        )
        ids = [
            row[0]
            for row in db.query(ChatSession.id)
            .filter(ChatSession.title.like(f"{PREFIX}%"))
            .all()
        ]
        if ids:
            db.query(ChatMessage).filter(ChatMessage.session_id.in_(ids)).delete(
                synchronize_session=False
            )
            db.query(ChatSession).filter(ChatSession.id.in_(ids)).delete(
                synchronize_session=False
            )
        db.commit()
    finally:
        db.close()


def _force_engine_offline():
    """Keep tests deterministic: never hit the real configured ngrok tunnel."""

    def _raise(timeout=3.0):
        raise rag_remote.RemoteUnavailable("test: engine offline")

    return _raise


def test_endpoints_require_admin():
    r = client.get("/api/admin/analytics", headers=STUDENT)
    assert r.status_code == 403, r.text
    r = client.get("/api/admin/operations", headers=STUDENT)
    assert r.status_code == 403, r.text
    r = client.get("/api/admin/engine-health", headers=STUDENT)
    assert r.status_code == 403, r.text
    assert client.get("/api/admin/analytics").status_code == 403


def test_analytics_windows_and_shape():
    _setup()
    for days, buckets in BUCKETS.items():
        r = client.get(f"/api/admin/analytics?days={days}", headers=ADMIN)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["range_days"] == days
        assert len(body["questions_over_time"]) == buckets
        assert set(body["range_counts"]) == {
            "questions",
            "sessions",
            "documents",
            "active_users",
            "negative_feedback",
        }
        assert set(body["trends"]) == {"questions", "sessions", "documents", "active_users"}
        for trend in body["trends"].values():
            assert {"current", "previous", "change_pct"} <= set(trend)
        for key in ("questions", "sessions", "documents", "active_users"):
            assert len(body["sparklines"][key]) == buckets
        # Every bucket point carries an ISO date for the Jalali axis.
        assert all(point["date"] for point in body["questions_over_time"])
        assert isinstance(body["sample_fields"], list)
        assert body["top_questions"] and "previous_count" in body["top_questions"][0]


def test_analytics_rejects_other_windows():
    for days in (0, 5, 14, 60, 365):
        r = client.get(f"/api/admin/analytics?days={days}", headers=ADMIN)
        assert r.status_code == 422, (days, r.text)
    r = client.get("/api/admin/operations?days=14", headers=ADMIN)
    assert r.status_code == 422, r.text


def test_empty_database_marks_sample_fields():
    """A brand-new DB must label demo fallbacks instead of faking real data."""
    _setup()
    r = client.get("/api/admin/analytics?days=7", headers=ADMIN)
    assert r.status_code == 200, r.text
    body = r.json()
    if body["total_questions"] == 0:
        assert "questions_over_time" in body["sample_fields"]
        assert "top_questions" in body["sample_fields"]
        assert all(item["previous_count"] is None for item in body["top_questions"])


def test_operations_includes_real_document():
    _setup()
    db = SessionLocal()
    try:
        doc = Document(
            filename="test-dashboard.md",
            original_name=f"{PREFIX}pending.pdf",
            file_type="pdf",
            uploaded_by="admin",
            status="pending",
            size_bytes=12,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        doc_id = doc.id
    finally:
        db.close()

    try:
        r = client.get("/api/admin/operations?days=7", headers=ADMIN)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["days"] == 7
        assert body["tasks"]["pending_documents"] >= 1
        assert set(body["tasks"]) == {
            "pending_documents",
            "error_documents",
            "unconfirmed_documents",
            "unfinished_jobs",
            "negative_feedback",
        }
        assert 0 < len(body["activity"]) <= 8
        for item in body["activity"]:
            assert {"id", "kind", "title", "ts"} <= set(item)
        times = [item["ts"] for item in body["activity"]]
        assert times == sorted(times, reverse=True)
        assert any(item["id"] == f"document-{doc_id}" for item in body["activity"])
    finally:
        _cleanup()


def test_engine_health_offline_snapshot():
    _setup()
    original = rag_remote.probe_health
    rag_remote.probe_health = _force_engine_offline()
    try:
        r = client.get("/api/admin/engine-health", headers=ADMIN)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["mode"] == "mock"
        assert body["reachable"] is False
        assert isinstance(body["configured"], bool)
        assert isinstance(body["agentic_v2_enabled"], bool)
        assert isinstance(body["reindex_pending"], bool)
        assert set(body["fallback_events"]) == {"count_24h", "count_total", "last"}
    finally:
        rag_remote.probe_health = original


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
