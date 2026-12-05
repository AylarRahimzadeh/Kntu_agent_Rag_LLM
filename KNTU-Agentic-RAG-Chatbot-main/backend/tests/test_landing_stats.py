"""Public landing statistics (roadmap 1.4).

The landing page is public, so this endpoint must work without any auth header
and must never expose document names, questions or user data — only counts.
The numbers are compared against direct SQLAlchemy queries so a future filter
change cannot silently drift from what the page promises.

Run standalone (no pytest needed):

    python tests/test_landing_stats.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import Document, FrequentPrompt  # noqa: E402

client = TestClient(app)


def _current_counts():
    db = SessionLocal()
    try:
        regulations = db.scalar(
            select(func.count(func.distinct(Document.regulation_title))).where(
                Document.is_current == True,  # noqa: E712
                Document.regulation_title.is_not(None),
                Document.regulation_title != "",
            )
        )
        documents = db.scalar(
            select(func.count(Document.id)).where(Document.is_current == True)  # noqa: E712
        )
        faqs = db.scalar(
            select(func.count(FrequentPrompt.id)).where(
                FrequentPrompt.is_active == True  # noqa: E712
            )
        )
        return int(regulations or 0), int(documents or 0), int(faqs or 0)
    finally:
        db.close()


def test_landing_stats_is_public():
    Base.metadata.create_all(bind=engine)
    ensure_schema()

    response = client.get("/api/public/landing-stats")  # no X-Demo-User on purpose
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"regulations", "documents", "faqs", "generated_at"}


def test_landing_stats_matches_database():
    Base.metadata.create_all(bind=engine)
    ensure_schema()

    response = client.get("/api/public/landing-stats")
    assert response.status_code == 200, response.text
    body = response.json()

    regulations, documents, faqs = _current_counts()
    assert body["regulations"] == regulations
    assert body["documents"] == documents
    assert body["faqs"] == faqs
    assert body["regulations"] >= 0
    assert body["documents"] >= 0
    assert body["faqs"] >= 0


def test_landing_stats_does_not_expose_content():
    response = client.get("/api/public/landing-stats")
    assert response.status_code == 200, response.text
    raw = response.text
    # Aggregate counts only: no regulation titles, prompt wording or usernames.
    assert "آیین" not in raw
    assert "prompt_text" not in raw
    assert "regulation_title" not in raw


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
