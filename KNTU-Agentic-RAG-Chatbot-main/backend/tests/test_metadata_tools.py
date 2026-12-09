# -*- coding: utf-8 -*-
"""Metadata audit/validator tests (read-only; no dataset writes)."""
from __future__ import annotations

import csv
import sys
from datetime import date as date_cls
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing import metadata_tools  # noqa: E402
from testing import metadata_validate  # noqa: E402

MANIFEST = [
    {
        "doc_id": "doc-1",
        "title": "سند ۱",
        "status": "current",
        "effective_date": "-",
        "valid_until": "-",
        "amends": "-",
        "supersedes": "-",
        "superseded_by": "-",
    },
    {
        "doc_id": "doc-2",
        "title": "سند ۲",
        "status": "superseded",
        "effective_date": "2024-01-01",
        "valid_until": "2024-12-31",
        "amends": "-",
        "supersedes": "doc-1",
        "superseded_by": "doc-3",
    },
    {
        "doc_id": "doc-3",
        "title": "سند ۳",
        "status": "current",
        "effective_date": "2025-01-01",
        "valid_until": "2099-01-01",
        "amends": "doc-1",
        "supersedes": "-",
        "superseded_by": "-",
    },
]


def _filled(**overrides):
    row = {
        "doc_id": "doc-1",
        "status": "current",
        "effective_date": "-",
        "valid_until": "-",
        "amends": "-",
        "supersedes": "-",
        "superseded_by": "-",
    }
    row.update(overrides)
    return row


def _write_csv(path: Path, rows, fieldnames=None):
    fieldnames = fieldnames or list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_audit_counts_required_gaps():
    audit = metadata_tools.audit_metadata(MANIFEST, [{"doc_id": "doc-1"}])
    assert audit["document_count"] == 3
    assert audit["status_not_current"] == 1
    assert audit["missing_effective_date"] == 1
    assert audit["missing_valid_until"] == 1
    assert audit["missing_amends_or_supersedes"] == 1
    assert audit["documents_needing_review"] == 2
    assert {row["doc_id"] for row in audit["gaps"]} == {"doc-1", "doc-2"}
    assert audit["missing_from_chunks"] == ["doc-2", "doc-3"]


def test_audit_writes_only_to_output_dir(tmp_path):
    audit = metadata_tools.audit_metadata(MANIFEST, [])
    readme, csv_path, template_path = metadata_tools.write_audit_report(
        audit,
        tmp_path / "report",
        manifest_path=tmp_path / "manifest.csv",
        chunks_path=tmp_path / "chunks.jsonl",
    )
    assert readme.exists() and csv_path.exists() and template_path.exists()
    text = readme.read_text(encoding="utf-8")
    assert "Metadata gaps audit" in text
    assert "بدون effective_date" in text
    assert "Gregorian" in text
    assert "superseded_by" in text
    with csv_path.open("r", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2
    assert {row["doc_id"] for row in rows} == {"doc-1", "doc-2"}
    with template_path.open("r", encoding="utf-8") as handle:
        template_rows = list(csv.DictReader(handle))
    assert len(template_rows) == 3
    assert set(template_rows[0]) == {
        "doc_id", "status", "effective_date", "valid_until",
        "amends", "supersedes", "superseded_by",
    }
    by_id = {row["doc_id"]: row for row in template_rows}
    assert by_id["doc-2"]["superseded_by"] == "doc-3"


def test_parse_date_value_supports_gregorian_and_jalali():
    assert metadata_tools.parse_date_value("2024-03-20") == (
        date_cls(2024, 3, 20), "gregorian"
    )
    assert metadata_tools.parse_date_value("2024/03/20") == (
        date_cls(2024, 3, 20), "gregorian"
    )
    assert metadata_tools.parse_date_value("1403/01/01") == (
        date_cls(2024, 3, 20), "jalali"
    )
    assert metadata_tools.parse_date_value("1403-01-01") == (
        date_cls(2024, 3, 20), "jalali"
    )
    assert metadata_tools.parse_date_value("۱۴۰۳/۰۱/۰۱") == (
        date_cls(2024, 3, 20), "jalali"
    )
    assert metadata_tools.parse_date_value("-") == (None, "empty")


def test_validator_accepts_mixed_jalali_and_gregorian():
    rows = [
        _filled(effective_date="1403/01/01", valid_until="2024-12-31"),
        _filled(
            doc_id="doc-2",
            effective_date="2024-01-01",
            valid_until="1403/12/29",
        ),
    ]
    assert metadata_tools.validate_rows(rows, ["doc-1", "doc-2"]) == []


def test_validator_rejects_invalid_jalali_date():
    rows = [_filled(effective_date="1403/13/01")]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(error["error"] == "invalid_date" for error in errors)


def test_normalize_rows_converts_jalali_to_gregorian():
    rows = [_filled(effective_date="1403/01/01", valid_until="1403/12/29")]
    rows[0]["status"] = "CURRENT"
    normalized = metadata_tools.normalize_rows(rows)
    assert normalized[0]["effective_date"] == "2024-03-20"
    assert normalized[0]["valid_until"] == "2025-03-19"
    assert normalized[0]["status"] == "current"


def test_validator_accepts_valid_rows():
    rows = [
        _filled(),
        _filled(
            doc_id="doc-2",
            status="draft",
            effective_date="2025-01-01",
        ),
    ]
    assert metadata_tools.validate_rows(rows, ["doc-1", "doc-2"]) == []


def test_validator_rejects_invalid_status():
    rows = [_filled(status="live")]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(error["error"] == "invalid_status" for error in errors)


def test_validator_rejects_invalid_date_format():
    rows = [_filled(effective_date="2024.01.01")]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(error["error"] == "invalid_date_format" for error in errors)


def test_validator_rejects_valid_until_before_effective():
    rows = [_filled(effective_date="2024-12-31", valid_until="2024-01-01")]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(
        error["error"] == "valid_until_before_effective_date"
        for error in errors
    )


def test_validator_rejects_unknown_doc_id():
    rows = [_filled(doc_id="missing")]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(error["error"] == "doc_id_not_in_manifest" for error in errors)


def test_validator_rejects_missing_required_columns():
    rows = [{
        "doc_id": "doc-1",
        "status": "current",
        "effective_date": "-",
        "valid_until": "-",
    }]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    missing = {error["field"] for error in errors if error["error"] == "missing_column"}
    assert missing == {"amends", "supersedes", "superseded_by"}


def test_validator_accepts_valid_references():
    rows = [
        _filled(
            status="superseded",
            amends="doc-1",
            supersedes="doc-3",
            superseded_by="doc-2",
        )
    ]
    assert metadata_tools.validate_rows(rows, ["doc-1", "doc-2", "doc-3"]) == []


def test_validator_accepts_node_level_reference():
    rows = [_filled(status="superseded", superseded_by="doc-2:a12")]
    assert metadata_tools.validate_rows(rows, ["doc-1", "doc-2"]) == []


def test_validator_rejects_unknown_references():
    rows = [
        _filled(
            status="superseded",
            amends="missing-a",
            supersedes="missing-b",
            superseded_by="missing-c",
        )
    ]
    errors = metadata_tools.validate_rows(rows, ["doc-1", "doc-2"])
    fields = {
        error["field"]
        for error in errors
        if error["error"] == "reference_not_in_manifest"
    }
    assert fields == {"amends", "supersedes", "superseded_by"}


def test_validator_requires_superseded_by_for_superseded_status():
    rows = [_filled(status="superseded")]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(
        error["error"] == "superseded_requires_superseded_by"
        for error in errors
    )


def test_validator_accepts_superseded_with_superseded_by():
    rows = [_filled(status="superseded", superseded_by="doc-2")]
    assert metadata_tools.validate_rows(rows, ["doc-1", "doc-2"]) == []


def test_validator_dry_run_does_not_modify_input(tmp_path):
    manifest = tmp_path / "manifest.csv"
    source = tmp_path / "filled.csv"
    _write_csv(manifest, [{"doc_id": "doc-1"}])
    _write_csv(
        source,
        [_filled(effective_date="2024-01-01", valid_until="2024-12-31")],
    )
    before = source.read_bytes()
    rc = metadata_validate.main(
        ["--input", str(source), "--manifest", str(manifest)]
    )
    assert rc == 0
    assert source.read_bytes() == before
    assert not list(tmp_path.glob("filled.csv.bak.*"))


def test_validator_write_requires_yes(tmp_path):
    manifest = tmp_path / "manifest.csv"
    source = tmp_path / "filled.csv"
    _write_csv(manifest, [{"doc_id": "doc-1"}])
    _write_csv(
        source,
        [_filled(effective_date="2024-01-01", valid_until="2024-12-31")],
    )
    before = source.read_bytes()
    rc = metadata_validate.main(
        ["--input", str(source), "--manifest", str(manifest), "--write"]
    )
    assert rc == 2
    assert source.read_bytes() == before
    assert not list(tmp_path.glob("filled.csv.bak.*"))


def test_normalize_rows_lowercases_status_and_fills_dates():
    rows = [_filled(status="CURRENT", effective_date="", valid_until="")]
    normalized = metadata_tools.normalize_rows(rows)
    assert normalized[0]["status"] == "current"
    assert normalized[0]["effective_date"] == "-"
    assert normalized[0]["valid_until"] == "-"
