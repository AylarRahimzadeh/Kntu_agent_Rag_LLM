# -*- coding: utf-8 -*-
"""Supervisor-only dataset metadata endpoint tests (no real writes)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import config
import main
from fastapi.testclient import TestClient
from routers import dataset as dataset_router
from services import dataset_service, metadata_edit_service, settings_service

SUPERVISOR = {"X-Demo-User": "supervisor"}
FACULTY = {"X-Demo-User": "admin"}


def _clear_dataset_caches():
    dataset_service._manifest_cache.update({"mtime": None, "rows": []})
    dataset_service._articles_cache.update({"mtime": None, "rows": {}})
    dataset_service._outline_cache.update({"mtime": None, "rows": {}})
    dataset_service._chunks_cache.update({"mtime": None, "rows": {}})


def _temp_dataset(tmp_path: Path):
    dataset = tmp_path / "dataset-audit"
    knowledge = dataset / "knowledge"
    knowledge.mkdir(parents=True)
    manifest = dataset / "manifest.csv"
    fields = [
        "doc_id", "title", "doc_type", "degree", "status", "approval_date",
        "effective_date", "valid_until", "amends", "supersedes", "superseded_by",
        "source_path", "md_path", "topic", "approving_body", "year",
    ]
    with manifest.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow({
            "doc_id": "doc-1",
            "title": "سند تست",
            "doc_type": "regulation",
            "degree": "all",
            "status": "current",
            "approval_date": "1402/01/01",
            "effective_date": "-",
            "valid_until": "-",
            "amends": "-",
            "supersedes": "-",
            "superseded_by": "-",
            "source_path": "",
            "md_path": "",
            "topic": "آموزشی",
            "approving_body": "شورای آموزشی",
            "year": "1402",
        })
    (knowledge / "chunks.jsonl").write_text(
        json.dumps({"chunk_id": "c1", "doc_id": "doc-1", "text": "متن"},
                   ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (knowledge / "articles.jsonl").write_text(
        json.dumps({"doc_id": "doc-1", "title": "سند تست", "articles": []},
                   ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (knowledge / "outline.jsonl").write_text("", encoding="utf-8")
    (tmp_path / "index_state.json").write_text("{}\n", encoding="utf-8")

    monkeypatch_values = {
        "DATASET_DIR": dataset,
        "DATASET_MANIFEST": manifest,
        "DATASET_ARTICLES": knowledge / "articles.jsonl",
        "DATASET_OUTLINE": knowledge / "outline.jsonl",
        "DATASET_CHUNKS": knowledge / "chunks.jsonl",
        "DATASET_OVERRIDES": knowledge / "metadata_overrides.json",
        "INDEX_STATE_FILE": tmp_path / "index_state.json",
        "FINAL_DATABASE_DIR": tmp_path / "final_database",
        "DATASET_MD_DIR": tmp_path / "final_database_md",
    }
    return monkeypatch_values


def _client() -> TestClient:
    return TestClient(main.app)


def test_supervisor_can_patch_metadata(monkeypatch):
    calls = {}

    def fake_update(doc_id, patch, *, actor=None, write=False, **kwargs):
        calls["doc_id"] = doc_id
        calls["write"] = write
        calls["patch"] = patch
        calls["actor"] = actor
        return {
            "changed": True,
            "changed_fields": list(patch),
            "warnings": [],
            "parent": {"doc_id": "doc-2", "approval_date": "1402/01/01"},
            "reindex_pending": True,
        }

    def fake_get(doc_id):
        return {"doc_id": doc_id, "title": "سند", "status": "current"}

    monkeypatch.setattr(
        dataset_router.metadata_edit_service,
        "update_document_metadata",
        fake_update,
    )
    monkeypatch.setattr(dataset_router.dataset_service, "get_document", fake_get)

    response = _client().patch(
        "/api/admin/dataset/doc-1/metadata",
        headers=SUPERVISOR,
        json={"approval_date": "1402/07/01", "amendment_date": "-"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["reindex_pending"] is True
    assert data["parent"]["doc_id"] == "doc-2"
    assert data["metadata_update"]["changed"] is True
    assert calls["doc_id"] == "doc-1"
    assert calls["patch"]["approval_date"] == "1402/07/01"
    assert calls["actor"] == "supervisor"
    assert calls["write"] is True


def test_faculty_cannot_patch_metadata(monkeypatch):
    called = []

    def fake_update(*args, **kwargs):
        called.append(True)
        return {"changed": False}

    monkeypatch.setattr(
        dataset_router.metadata_edit_service,
        "update_document_metadata",
        fake_update,
    )
    response = _client().patch(
        "/api/admin/dataset/doc-1/metadata",
        headers=FACULTY,
        json={"approval_date": "1402/07/01"},
    )
    assert response.status_code == 403
    assert called == []


def test_validation_error_returns_422(monkeypatch):
    def fake_update(*args, **kwargs):
        raise metadata_edit_service.MetadataValidationError(
            [{"field": "approval_date", "code": "invalid_jalali_date",
              "message": "تاریخ شمسی معتبر نیست"}],
            [{"field": "parent_doc_id", "code": "parent_not_in_manifest",
              "message": "سند والد در manifest پیدا نشد"}],
        )

    monkeypatch.setattr(
        dataset_router.metadata_edit_service,
        "update_document_metadata",
        fake_update,
    )
    response = _client().patch(
        "/api/admin/dataset/doc-1/metadata",
        headers=SUPERVISOR,
        json={"approval_date": "2024-03-20"},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["errors"][0]["code"] == "invalid_jalali_date"
    assert detail["warnings"][0]["code"] == "parent_not_in_manifest"


def test_unknown_doc_returns_404(monkeypatch):
    def fake_update(*args, **kwargs):
        raise metadata_edit_service.MetadataValidationError(
            [{"field": "doc_id", "code": "doc_id_not_in_manifest",
              "message": "سند در manifest وجود ندارد"}]
        )

    monkeypatch.setattr(
        dataset_router.metadata_edit_service,
        "update_document_metadata",
        fake_update,
    )
    response = _client().patch(
        "/api/admin/dataset/no-such-doc/metadata",
        headers=SUPERVISOR,
        json={"approval_date": "1402/07/01"},
    )
    assert response.status_code == 404


def test_faculty_cannot_use_legacy_sidecar_route():
    response = _client().patch(
        "/api/admin/dataset/all-regulation-001",
        headers=FACULTY,
        json={"year": "1403"},
    )
    assert response.status_code == 403


def test_supervisor_patch_end_to_end_on_temp_copy(tmp_path, monkeypatch):
    values = _temp_dataset(tmp_path)
    for key, value in values.items():
        monkeypatch.setattr(config, key, value)
    monkeypatch.setattr(
        settings_service, "INDEX_STATE_FILE", values["INDEX_STATE_FILE"]
    )
    _clear_dataset_caches()

    response = _client().patch(
        "/api/admin/dataset/doc-1/metadata",
        headers=SUPERVISOR,
        json={
            "approval_date": "1402-07-01",
            "amendment_date": "1403/02/01",
            "effective_date": "1402/07/01",
            "valid_until": "1403/12/29",
            "parent_doc_id": "missing-parent",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["reindex_pending"] is True
    assert data["metadata_update"]["changed"] is True
    assert any(
        warning["code"] == "parent_not_in_manifest"
        for warning in data["metadata_update"]["warnings"]
    )

    with (values["DATASET_MANIFEST"]).open(
        "r", encoding="utf-8-sig", newline=""
    ) as handle:
        row = list(csv.DictReader(handle))[0]
    assert row["approval_date"] == "1402/07/01"
    assert row["amendment_date"] == "1403/02/01"
    assert row["effective_date"] == "1402/07/01"
    assert row["valid_until"] == "1403/12/29"
    assert row["parent_doc_id"] == "missing-parent"

    chunk = json.loads(
        (values["DATASET_CHUNKS"]).read_text(encoding="utf-8").splitlines()[0]
    )
    assert chunk["approval_date"] == "1402/07/01"
    assert chunk["calendar"] == "jalali"
    assert (values["DATASET_DIR"] / "audit" / "metadata_edits.jsonl").exists()
    assert config.INDEX_STATE_FILE.exists()
    _clear_dataset_caches()
