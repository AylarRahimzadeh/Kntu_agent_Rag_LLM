# -*- coding: utf-8 -*-
"""Shared Jalali metadata edit service tests (all writes stay in tmp_path)."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services import metadata_edit_service  # noqa: E402

FIELDS = [
    "doc_id", "title", "doc_type", "degree", "status", "approval_date",
    "effective_date", "valid_until", "amends", "supersedes", "superseded_by",
]
ROWS = [
    {
        "doc_id": "doc-1",
        "title": "سند یک",
        "doc_type": "regulation",
        "degree": "all",
        "status": "current",
        "approval_date": "1403/01/01",
        "effective_date": "1403/01/01",
        "valid_until": "-",
        "amends": "-",
        "supersedes": "-",
        "superseded_by": "-",
    },
    {
        "doc_id": "doc-2",
        "title": "سند دو",
        "doc_type": "regulation",
        "degree": "all",
        "status": "current",
        "approval_date": "1402/01/01",
        "effective_date": "1402/01/01",
        "valid_until": "-",
        "amends": "-",
        "supersedes": "-",
        "superseded_by": "-",
    },
    {
        "doc_id": "doc-3",
        "title": "سند سه",
        "doc_type": "regulation_amendment",
        "degree": "all",
        "status": "current",
        "approval_date": "1394/02/01",
        "effective_date": "-",
        "valid_until": "-",
        "amends": "-",
        "supersedes": "-",
        "superseded_by": "-",
    },
]


def _write_manifest(path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(ROWS)


def _write_jsonl(path: Path, records) -> None:
    path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )


def _fixture(tmp_path: Path):
    manifest = tmp_path / "manifest.csv"
    knowledge = tmp_path / "knowledge"
    knowledge.mkdir()
    _write_manifest(manifest)
    _write_jsonl(
        knowledge / "chunks.jsonl",
        [
            {"chunk_id": "c1", "doc_id": "doc-1", "text": "متن", "status": "current"},
            {"chunk_id": "c2", "doc_id": "doc-2", "text": "متن", "status": "current"},
        ],
    )
    _write_jsonl(
        knowledge / "articles.jsonl",
        [{"doc_id": "doc-1", "title": "سند یک"}],
    )
    _write_jsonl(
        knowledge / "outline.jsonl",
        [{"doc_id": "doc-1", "sections": []}],
    )
    _write_jsonl(
        knowledge / "cross_refs.jsonl",
        [{"source_doc_id": "doc-1", "target_doc_id": "doc-2"}],
    )
    return manifest, knowledge


def _read_manifest(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _read_jsonl(path: Path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _call(manifest, knowledge, patch, *, write=False, set_reindex=False):
    return metadata_edit_service.update_document_metadata(
        "doc-1",
        patch,
        actor="tester",
        manifest_path=manifest,
        knowledge_dir=knowledge,
        backup_root=manifest.parent / "backups",
        audit_log_path=manifest.parent / "audit.jsonl",
        write=write,
        set_reindex=set_reindex,
    )


def test_dry_run_does_not_write(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    before = manifest.read_bytes()
    result = _call(
        manifest,
        knowledge,
        {"approval_date": "1402/07/01"},
        write=False,
    )
    assert result["changed"] is True
    assert result["after"]["approval_date"] == "1402/07/01"
    assert manifest.read_bytes() == before
    assert not (tmp_path / "backups").exists()


def test_write_updates_manifest_jsonl_and_audit(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    result = _call(
        manifest,
        knowledge,
        {
            "approval_date": "1402-07-01",
            "amendment_date": "1402/08/01",
            "effective_date": "1402/07/01",
            "valid_until": "1403/12/29",
            "status": "current",
        },
        write=True,
    )
    assert result["changed"] is True
    assert result["reindex_pending"] is True
    assert result["audit_log"].endswith("audit.jsonl")
    assert Path(result["backup_dir"]).exists()
    assert (Path(result["backup_dir"]) / "manifest.csv").exists()
    assert (Path(result["backup_dir"]) / "knowledge" / "chunks.jsonl").exists()

    row = {r["doc_id"]: r for r in _read_manifest(manifest)}["doc-1"]
    assert row["approval_date"] == "1402/07/01"
    assert row["amendment_date"] == "1402/08/01"
    assert row["effective_date"] == "1402/07/01"
    assert row["valid_until"] == "1403/12/29"

    chunk = _read_jsonl(knowledge / "chunks.jsonl")[0]
    assert chunk["approval_date"] == "1402/07/01"
    assert chunk["amendment_date"] == "1402/08/01"
    assert chunk["calendar"] == "jalali"

    article = _read_jsonl(knowledge / "articles.jsonl")[0]
    assert article["approval_date"] == "1402/07/01"
    outline = _read_jsonl(knowledge / "outline.jsonl")[0]
    assert outline["approval_date"] == "1402/07/01"

    # A file without doc-1 records must not be rewritten.
    cross_refs = _read_jsonl(knowledge / "cross_refs.jsonl")[0]
    assert "approval_date" not in cross_refs

    audit = _read_jsonl(tmp_path / "audit.jsonl")[0]
    assert audit["doc_id"] == "doc-1"
    assert audit["actor"] == "tester"
    assert audit["calendar"] == "jalali"
    assert audit["after"]["approval_date"] == "1402/07/01"


def test_write_is_idempotent(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    patch = {"approval_date": "1402/07/01"}
    first = _call(manifest, knowledge, patch, write=True)
    assert first["changed"] is True
    backups = list((tmp_path / "backups").glob("metadata_*"))
    assert len(backups) == 1

    second = _call(manifest, knowledge, patch, write=True)
    assert second["changed"] is False
    assert second["changed_fields"] == []
    assert len(list((tmp_path / "backups").glob("metadata_*"))) == 1


def test_rejects_gregorian_date(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    with pytest.raises(metadata_edit_service.MetadataValidationError) as excinfo:
        _call(manifest, knowledge, {"approval_date": "2024-03-20"})
    assert any(
        error["code"] == "invalid_jalali_date"
        for error in excinfo.value.errors
    )


def test_missing_dates_are_allowed(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    result = _call(
        manifest,
        knowledge,
        {"effective_date": "-", "valid_until": None},
        write=True,
    )
    assert result["changed"] is True
    row = {r["doc_id"]: r for r in _read_manifest(manifest)}["doc-1"]
    assert row["effective_date"] == "-"
    assert row["valid_until"] == "-"


def test_valid_until_is_compared_with_jdatetime(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    with pytest.raises(metadata_edit_service.MetadataValidationError) as excinfo:
        _call(
            manifest,
            knowledge,
            {"effective_date": "1403/01/01", "valid_until": "1402/12/29"},
        )
    assert any(
        error["code"] == "valid_until_before_effective_date"
        for error in excinfo.value.errors
    )


def test_parent_not_in_manifest_is_warning_only(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    result = _call(
        manifest,
        knowledge,
        {"parent_doc_id": "missing-parent"},
        write=True,
    )
    assert result["changed"] is True
    assert any(
        warning["code"] == "parent_not_in_manifest"
        for warning in result["warnings"]
    )


def test_superseded_without_superseded_by_is_warning_only(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    result = _call(
        manifest,
        knowledge,
        {"status": "superseded"},
        write=True,
    )
    assert result["changed"] is True
    assert any(
        warning["code"] == "superseded_without_superseded_by"
        for warning in result["warnings"]
    )


def test_unknown_legal_reference_is_error(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    with pytest.raises(metadata_edit_service.MetadataValidationError) as excinfo:
        _call(manifest, knowledge, {"superseded_by": "missing-doc"})
    assert any(
        error["code"] == "reference_not_in_manifest"
        for error in excinfo.value.errors
    )


def test_reindex_flag_is_set_after_write(tmp_path, monkeypatch):
    manifest, knowledge = _fixture(tmp_path)
    calls = []
    monkeypatch.setattr(
        metadata_edit_service, "_set_reindex_pending", lambda: calls.append(True)
    )
    result = _call(
        manifest,
        knowledge,
        {"approval_date": "1402/07/01"},
        write=True,
        set_reindex=True,
    )
    assert result["reindex_pending"] is True
    assert calls == [True]


def test_failure_restores_manifest_from_backup(tmp_path, monkeypatch):
    manifest, knowledge = _fixture(tmp_path)
    original = manifest.read_bytes()

    def boom(_records):
        raise RuntimeError("boom")

    monkeypatch.setattr(metadata_edit_service, "_jsonl_text", boom)
    with pytest.raises(RuntimeError):
        _call(
            manifest,
            knowledge,
            {"approval_date": "1402/07/01"},
            write=True,
        )
    assert manifest.read_bytes() == original
    assert not list(knowledge.glob("*.tmp"))


def _rewrite_manifest(manifest: Path, rows) -> None:
    """Rewrite the fixture manifest with a BOM and CRLF line endings."""
    with manifest.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def test_write_canonicalizes_unpadded_date_and_preserves_format(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    rows = _read_manifest(manifest)
    for row in rows:
        if row["doc_id"] == "doc-1":
            row["approval_date"] = "1403/1/1"
    _rewrite_manifest(manifest, rows)

    result = _call(manifest, knowledge, {"approval_date": "1403/01/01"}, write=True)

    assert result["changed"] is True
    assert "approval_date" in result["changed_fields"]
    assert result["before"]["approval_date"] == "1403/1/1"

    raw = manifest.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in raw

    row = {r["doc_id"]: r for r in _read_manifest(manifest)}["doc-1"]
    assert row["approval_date"] == "1403/01/01"

    audit = _read_jsonl(tmp_path / "audit.jsonl")[-1]
    assert audit["before"]["approval_date"] == "1403/1/1"
    assert audit["after"]["approval_date"] == "1403/01/01"

    second = _call(manifest, knowledge, {"approval_date": "1403/01/01"}, write=True)
    assert second["changed"] is False


def test_new_optional_columns_default_to_dash(tmp_path):
    manifest, knowledge = _fixture(tmp_path)
    _call(manifest, knowledge, {"approval_date": "1402/07/01"}, write=True)

    rows = {r["doc_id"]: r for r in _read_manifest(manifest)}
    assert rows["doc-1"]["amendment_date"] == "-"
    assert rows["doc-2"]["amendment_date"] == "-"
    assert rows["doc-2"]["parent_doc_id"] == "-"
