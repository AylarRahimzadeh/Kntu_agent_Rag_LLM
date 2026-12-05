"""Documents management (roadmap 2.1) API tests.

Covers stats, URL-filterable list/pagination, detail preview + chunks + index
history, CSV export and bulk re-index. Runs standalone (no pytest needed):

    python tests/test_documents_phase21.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unittest.mock import patch  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from config import UPLOAD_DIR  # noqa: E402
from database import Base, SessionLocal, engine, ensure_schema  # noqa: E402
from main import app  # noqa: E402
from models import Document, DocumentIndexEvent  # noqa: E402
from services import document_service  # noqa: E402

client = TestClient(app)
ADMIN = {"X-Demo-User": "admin"}
STUDENT = {"X-Demo-User": "student"}
PREFIX = "TEST-PHASE21-"

MARKDOWN = """---
regulation_title: آیین‌نامهٔ آزمون تست
regulation_year: 1402
approval_date: 1402/05/10
issued_by: شورای آموزشی
is_current: true
---
# فصل اول: کلیات
متن آزمایشی برای پیش‌نمایش جزئیات سند.

## ماده ۱
دانشجو باید شرایط را رعایت کند.
"""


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
            for doc in db.query(Document).filter(Document.id.in_(ids)).all():
                try:
                    (UPLOAD_DIR / doc.filename).unlink(missing_ok=True)
                except OSError:
                    pass
            db.query(Document).filter(Document.id.in_(ids)).delete(
                synchronize_session=False
            )
        db.commit()
    finally:
        db.close()


def _seed():
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup()
    db = SessionLocal()
    try:
        md_name = f"{PREFIX}regulation.md"
        pdf_name = f"{PREFIX}handbook.pdf"
        md_file = "test-phase21-regulation.md"
        pdf_file = "test-phase21-handbook.pdf"
        (UPLOAD_DIR / md_file).write_text(MARKDOWN, encoding="utf-8")
        (UPLOAD_DIR / pdf_file).write_bytes(b"%PDF-1.4 test")

        md_doc = Document(
            filename=md_file,
            original_name=md_name,
            file_type="markdown",
            uploaded_by="admin",
            status="indexed",
            size_bytes=len(MARKDOWN.encode("utf-8")),
            remote_doc_id="remote-test-1",
            regulation_title="آیین‌نامهٔ آزمون تست",
            regulation_year=1402,
            approval_date="1402/05/10",
            issued_by="شورای آموزشی",
            is_current=True,
            metadata_confirmed=True,
        )
        pdf_doc = Document(
            filename=pdf_file,
            original_name=pdf_name,
            file_type="pdf",
            uploaded_by="admin",
            status="error",
            size_bytes=12,
            regulation_year=1401,
            is_current=False,
            metadata_confirmed=False,
        )
        db.add_all([md_doc, pdf_doc])
        db.commit()
        db.refresh(md_doc)
        db.refresh(pdf_doc)
        return md_doc.id, pdf_doc.id
    finally:
        db.close()


def test_documents_requires_admin():
    _seed()
    assert client.get("/api/documents/", headers=STUDENT).status_code == 403
    assert client.get("/api/documents/stats", headers=STUDENT).status_code == 403


def test_stats_and_filtered_pagination():
    _seed()
    stats = client.get("/api/documents/stats", headers=ADMIN)
    assert stats.status_code == 200
    body = stats.json()
    assert body["total"] >= 2
    assert 1402 in body["years"]
    assert body["metadata_complete"] >= 1

    query = client.get(
        "/api/documents/",
        params={"search": PREFIX, "page_size": 1, "page": 1},
        headers=ADMIN,
    )
    assert query.status_code == 200
    page = query.json()
    assert page["total"] == 2
    assert page["pages"] == 2
    assert len(page["items"]) == 1

    filtered = client.get(
        "/api/documents/",
        params={"search": PREFIX, "status": "indexed"},
        headers=ADMIN,
    ).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["file_type"] == "markdown"
    assert filtered["items"][0]["metadata_complete"] is True

    typed = client.get(
        "/api/documents/",
        params={"search": PREFIX, "type": "pdf"},
        headers=ADMIN,
    ).json()
    assert typed["total"] == 1
    assert typed["items"][0]["file_type"] == "pdf"


def test_detail_chunks_and_history():
    md_id, pdf_id = _seed()
    response = client.get(f"/api/documents/{md_id}/detail", headers=ADMIN)
    assert response.status_code == 200
    detail = response.json()
    assert detail["preview_kind"] == "markdown"
    assert "فصل اول" in detail["preview"]
    assert detail["content_chunks"] >= 2
    assert detail["chunks"][0]["heading"]
    assert detail["index_history"]

    pdf_detail = client.get(f"/api/documents/{pdf_id}/detail", headers=ADMIN).json()
    assert pdf_detail["preview_kind"] == "unavailable"
    assert pdf_detail["notes"]


def test_csv_export_has_bom_and_headers():
    _seed()
    response = client.get(
        "/api/documents/export.csv", params={"search": PREFIX}, headers=ADMIN
    )
    assert response.status_code == 200
    assert response.content.startswith("\ufeff".encode("utf-8"))
    text = response.content.decode("utf-8-sig")
    assert "نام فایل" in text
    assert PREFIX in text


def test_bulk_reindex_selected():
    md_id, pdf_id = _seed()
    # Keep the test independent from the optional remote engine.
    with patch.object(document_service.rag_remote, "is_enabled", return_value=False):
        response = client.post(
            "/api/documents/bulk-reindex",
            json={"ids": [md_id, pdf_id]},
            headers=ADMIN,
        )
    assert response.status_code == 200
    result = response.json()
    assert result["requested"] == 2
    assert result["indexed"] == 2
    detail = client.get(f"/api/documents/{md_id}/detail", headers=ADMIN).json()
    actions = [event["action"] for event in detail["index_history"]]
    assert "reprocess" in actions


def test_delete_all_ids_endpoint():
    md_id, pdf_id = _seed()
    response = client.get(
        "/api/documents/ids", params={"search": PREFIX}, headers=ADMIN
    )
    assert response.status_code == 200
    assert set(response.json()) == {md_id, pdf_id}
    assert client.get("/api/documents/ids", headers=STUDENT).status_code == 403


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"{name}: ok")
    _cleanup()
