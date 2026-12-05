"""Phase-3 admin knowledge-base API tests.

Run from ``backend/``::

    .venv\\Scripts\\python.exe -m pytest tests/test_admin_dataset.py -q
"""

from __future__ import annotations

import config
import main
from fastapi.testclient import TestClient

HEADERS = {"X-Demo-User": "supervisor"}


def _client() -> TestClient:
    return TestClient(main.app)


def test_dataset_list_has_183_documents():
    response = _client().get("/api/admin/dataset?page_size=10", headers=HEADERS)
    assert response.status_code == 200
    data = response.json()
    assert data["facets"]["total"] == 183
    assert len(data["items"]) == 10


def test_dataset_detail_has_article_tree():
    response = _client().get("/api/admin/dataset/all-regulation-001", headers=HEADERS)
    assert response.status_code == 200
    data = response.json()
    assert data["doc_id"] == "all-regulation-001"
    assert len(data["articles"]) == 52
    assert len(data["sections"]) == 2
    assert data["articles"][0]["article_no"] == 1


def test_article_43_text_and_page():
    response = _client().get(
        "/api/admin/dataset/all-regulation-001/articles/43", headers=HEADERS
    )
    assert response.status_code == 200
    data = response.json()
    assert data["article_no"] == 43
    assert data["page"] == 17
    assert "استاد راهنما" in data["text"]
    assert data["cross_refs"][0]["article_no"] == 39


def test_curriculum_without_outline_falls_back_to_chunks_and_markdown():
    client = _client()
    detail = client.get("/api/admin/dataset/master-curriculum-002", headers=HEADERS)
    assert detail.status_code == 200
    data = detail.json()
    assert data["articles"] == []
    assert len(data["outline"]) > 10
    assert data["outline_source"] == "chunks"
    assert any("کنترل مدرن" in item["text"] for item in data["outline"])

    markdown = client.get(
        "/api/admin/dataset/master-curriculum-002/markdown", headers=HEADERS
    )
    assert markdown.status_code == 200
    assert "|" in markdown.json()["markdown"]


def test_doctorate_early_articles_are_exposed():
    response = _client().get("/api/admin/dataset/doctorate-regulation-001", headers=HEADERS)
    assert response.status_code == 200
    data = response.json()
    assert data["sections"][0]["title"] == "مواد آغازین"
    assert data["sections"][0]["from_article"] == 1
    assert data["articles"][0]["article_no"] == 1


def test_assistant_regulation_notes_are_present():
    response = _client().get(
        "/api/admin/dataset/all-regulation-002/articles/4", headers=HEADERS
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data["notes"]) == 2
    assert "تبصره" not in data["text"]


def test_form_titles_are_human_retrievable():
    client = _client()
    detail = client.get("/api/admin/dataset/doctorate-form-008", headers=HEADERS)
    assert detail.status_code == 200
    assert "خروج از کشور" in detail.json()["title"]

    search = client.get(
        "/api/admin/dataset?doc_type=form&q=خروج از کشور", headers=HEADERS
    )
    assert search.status_code == 200
    ids = {item["doc_id"] for item in search.json()["items"]}
    assert "doctorate-form-008" in ids


def test_sentences_and_in_document_search():
    client = _client()
    sentences = client.get(
        "/api/admin/dataset/all-regulation-001/sentences?article_no=43",
        headers=HEADERS,
    )
    assert sentences.status_code == 200
    assert sentences.json()["count"] >= 1

    search = client.get(
        "/api/admin/dataset/all-regulation-001/search?q=استاد راهنما",
        headers=HEADERS,
    )
    assert search.status_code == 200
    assert search.json()["matches"]


def test_original_file_and_image_are_served():
    client = _client()
    pdf = client.get("/api/admin/dataset/all-regulation-001/file", headers=HEADERS)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert len(pdf.content) > 1000

    image = client.get("/static/assets/aLL/payment-guide/page-1.png")
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/png")


def test_patch_writes_sidecar_not_manifest(tmp_path, monkeypatch):
    overrides = tmp_path / "metadata_overrides.json"
    monkeypatch.setattr(config, "DATASET_OVERRIDES", overrides)
    client = _client()

    response = client.patch(
        "/api/admin/dataset/all-regulation-001",
        headers=HEADERS,
        json={"year": "1403", "status": "amended"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["year"] == "1403"
    assert data["status"] == "amended"
    assert data["reindex_pending"] is True
    assert overrides.exists()

    # The frozen manifest is untouched; the sidecar is the only write.
    assert "1403" not in (
        config.DATASET_DIR / "manifest.csv"
    ).read_text(encoding="utf-8-sig").split("all-regulation-001", 1)[1][:400]


def test_duplicate_document_has_no_tree():
    response = _client().get(
        "/api/admin/dataset/bachelor-regulation_amendment-001", headers=HEADERS
    )
    assert response.status_code == 200
    data = response.json()
    assert data["duplicate_of"] == "all-regulation_amendment-001"
    assert data["articles"] == []


def test_non_admin_is_forbidden():
    response = _client().get("/api/admin/dataset")
    assert response.status_code == 403
