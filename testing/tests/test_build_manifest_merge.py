"""Tests for build_manifest.py metadata merge (no real dataset writes)."""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "dataset-audit" / "build_manifest.py"
SPEC = importlib.util.spec_from_file_location("build_manifest_merge", SCRIPT)
build_manifest = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_manifest)

OLD_ROW = {
    "doc_id": "all-regulation-001",
    "source_path": "aLL/آیین‌نامه تست.pdf",
    "status": "archived",
    "approving_body": "شورای دانشگاه",
    "approval_date": "1402/07/01",
    "amendment_date": "1393/09/04",
    "parent_doc_id": "-",
}


def test_merged_fields_keeps_known_columns_only():
    old_fields = list(build_manifest.BASE_FIELDS) + [
        "approval_date", "amendment_date", "parent_doc_id", "unknown_column",
    ]
    fields = build_manifest.merged_fields(old_fields)
    assert fields[: len(build_manifest.BASE_FIELDS)] == build_manifest.BASE_FIELDS
    assert "approval_date" in fields
    assert "amendment_date" in fields
    assert "parent_doc_id" in fields
    assert "unknown_column" not in fields


def test_merge_metadata_copies_values_by_source_path():
    new = [{
        "doc_id": "all-regulation-001",
        "source_path": OLD_ROW["source_path"],
        "sha256": "x",
        "status": "current",
        "approving_body": "-",
    }]
    old_fields = list(build_manifest.BASE_FIELDS) + [
        "approval_date", "amendment_date", "parent_doc_id",
    ]
    warnings = build_manifest.merge_metadata(new, [OLD_ROW], old_fields)
    assert warnings == []
    assert new[0]["status"] == "archived"
    assert new[0]["approving_body"] == "شورای دانشگاه"
    assert new[0]["approval_date"] == "1402/07/01"
    assert new[0]["amendment_date"] == "1393/09/04"
    assert new[0]["parent_doc_id"] == "-"


def test_merge_metadata_sha_fallback_and_doc_id_warning():
    new = [{
        "doc_id": "all-regulation-999",
        "source_path": "moved/renamed.pdf",
        "sha256": "same-sha",
        "status": "current",
        "approving_body": "-",
    }]
    old = dict(OLD_ROW, sha256="same-sha")
    old_fields = list(build_manifest.BASE_FIELDS) + ["approval_date"]
    warnings = build_manifest.merge_metadata(new, [old], old_fields)
    assert new[0]["approval_date"] == "1402/07/01"
    assert warnings == [{
        "source_path": "moved/renamed.pdf",
        "old_doc_id": "all-regulation-001",
        "new_doc_id": "all-regulation-999",
    }]


def test_merge_metadata_ignores_ambiguous_sha():
    new = [{
        "doc_id": "all-regulation-999",
        "source_path": "moved/renamed.pdf",
        "sha256": "duplicate-sha",
        "approving_body": "-",
    }]
    old = [
        dict(OLD_ROW, source_path="a.pdf", sha256="duplicate-sha"),
        dict(OLD_ROW, doc_id="all-regulation-002", source_path="b.pdf", sha256="duplicate-sha"),
    ]
    old_fields = list(build_manifest.BASE_FIELDS) + ["approval_date"]
    build_manifest.merge_metadata(new, old, old_fields)
    assert "approval_date" not in new[0]


def _write_csv(path: Path, fields, rows) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _read_csv(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), [dict(row) for row in reader]


def _fixture(tmp_path: Path):
    final_db = tmp_path / "final_database"
    md_root = tmp_path / "final_database_md"
    audit = tmp_path / "audit"
    for path in (final_db / "aLL", md_root / "aLL", audit):
        path.mkdir(parents=True)
    (final_db / "aLL" / "آیین‌نامه تست.pdf").write_bytes(b"pdf-bytes")
    (md_root / "aLL" / "آیین‌نامه تست.md").write_text(
        "---\n"
        'source_path: "aLL/آیین‌نامه تست.pdf"\n'
        'title: "آیین‌نامه تست"\n'
        "---\n"
        "# آیین‌نامه تست\n\n"
        "ماده ۱. متن تست.\n",
        encoding="utf-8",
    )
    old_fields = list(build_manifest.BASE_FIELDS) + [
        "approval_date", "amendment_date", "parent_doc_id",
    ]
    old_row = {name: "" for name in old_fields}
    old_row.update(OLD_ROW)
    _write_csv(audit / "manifest.csv", old_fields, [old_row])
    return final_db, md_root, audit, old_fields


def test_main_merge_preserves_metadata(tmp_path, monkeypatch):
    final_db, md_root, audit, old_fields = _fixture(tmp_path)
    monkeypatch.setattr(build_manifest, "ROOT", final_db)
    monkeypatch.setattr(build_manifest, "MD_ROOT", md_root)
    monkeypatch.setattr(build_manifest, "AUDIT", audit)
    monkeypatch.setattr(sys, "argv", ["build_manifest.py", "--merge-approved-metadata"])

    build_manifest.main()

    fields, rows = _read_csv(audit / "manifest.csv")
    assert fields == old_fields
    assert len(rows) == 1
    row = rows[0]
    assert row["doc_id"] == "all-regulation-001"
    assert row["status"] == "archived"
    assert row["approving_body"] == "شورای دانشگاه"
    assert row["approval_date"] == "1402/07/01"
    assert row["amendment_date"] == "1393/09/04"
    assert row["parent_doc_id"] == "-"
    assert (audit / "manifest_stats.json").exists()


def test_main_without_merge_refuses_to_drop_metadata(tmp_path, monkeypatch):
    final_db, md_root, audit, _old_fields = _fixture(tmp_path)
    monkeypatch.setattr(build_manifest, "ROOT", final_db)
    monkeypatch.setattr(build_manifest, "MD_ROOT", md_root)
    monkeypatch.setattr(build_manifest, "AUDIT", audit)
    monkeypatch.setattr(sys, "argv", ["build_manifest.py"])

    with pytest.raises(SystemExit) as excinfo:
        build_manifest.main()
    assert "REFUSING" in str(excinfo.value)
