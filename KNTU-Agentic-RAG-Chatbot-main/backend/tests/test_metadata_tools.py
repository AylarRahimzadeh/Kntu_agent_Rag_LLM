# -*- coding: utf-8 -*-
"""Metadata audit/validator tests (Jalali-only; no dataset writes)."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import jdatetime

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing import metadata_tools  # noqa: E402
from testing import metadata_validate  # noqa: E402

MANIFEST = [
    {
        "doc_id": "doc-1",
        "title": "سند ۱",
        "doc_type": "regulation",
        "status": "current",
        "approval_date": "-",
        "amendment_date": "-",
        "effective_date": "-",
        "valid_until": "-",
        "parent_doc_id": "-",
        "amends": "-",
        "supersedes": "-",
        "superseded_by": "-",
    },
    {
        "doc_id": "doc-2",
        "title": "سند ۲",
        "doc_type": "regulation",
        "status": "superseded",
        "approval_date": "1403/01/01",
        "amendment_date": "-",
        "effective_date": "1403/01/01",
        "valid_until": "1403/12/29",
        "parent_doc_id": "-",
        "amends": "-",
        "supersedes": "doc-1",
        "superseded_by": "doc-3",
    },
    {
        "doc_id": "doc-3",
        "title": "سند ۳",
        "doc_type": "regulation",
        "status": "current",
        "approval_date": "1404/01/01",
        "amendment_date": "-",
        "effective_date": "1404/01/01",
        "valid_until": "1405/12/29",
        "parent_doc_id": "-",
        "amends": "doc-1",
        "supersedes": "-",
        "superseded_by": "-",
    },
]


def _filled(**overrides):
    row = {
        "doc_id": "doc-1",
        "status": "current",
        "approval_date": "-",
        "amendment_date": "-",
        "effective_date": "-",
        "valid_until": "-",
        "parent_doc_id": "-",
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
    assert audit["calendar"] == "jalali"
    assert audit["document_count"] == 3
    assert audit["status_not_current"] == 1
    assert audit["missing_approval_date"] == 1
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
    assert "Jalali" in text
    assert "1700" in text
    assert "superseded_by" in text
    with csv_path.open("r", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2
    assert {row["doc_id"] for row in rows} == {"doc-1", "doc-2"}
    with template_path.open("r", encoding="utf-8") as handle:
        template_rows = list(csv.DictReader(handle))
    assert len(template_rows) == 3
    assert set(template_rows[0]) == {
        "doc_id", "status", "approval_date", "amendment_date",
        "effective_date", "valid_until", "parent_doc_id",
        "amends", "supersedes", "superseded_by",
    }
    by_id = {row["doc_id"]: row for row in template_rows}
    assert by_id["doc-2"]["superseded_by"] == "doc-3"


def test_parse_date_value_is_jalali_only():
    assert metadata_tools.parse_date_value("1403/01/01") == (
        jdatetime.date(1403, 1, 1), "jalali"
    )
    assert metadata_tools.parse_date_value("1403-01-01") == (
        jdatetime.date(1403, 1, 1), "jalali"
    )
    assert metadata_tools.parse_date_value("۱۴۰۳/۰۱/۰۱") == (
        jdatetime.date(1403, 1, 1), "jalali"
    )
    assert metadata_tools.parse_date_value("-") == (None, "empty")
    assert metadata_tools.parse_date_value("") == (None, "empty")


def test_parse_date_value_rejects_gregorian_years():
    for value in ("2024-03-20", "2024/03/20", "1700/01/01"):
        try:
            metadata_tools.parse_date_value(value)
        except metadata_tools.DateParseError as exc:
            assert exc.code == "gregorian_date_not_allowed"
        else:
            raise AssertionError("Gregorian date must be rejected: {}".format(value))


def test_parse_date_value_rejects_invalid_jalali_date():
    try:
        metadata_tools.parse_date_value("1403/13/01")
    except metadata_tools.DateParseError as exc:
        assert exc.code == "invalid_date"
    else:
        raise AssertionError("invalid Jalali month must be rejected")


def test_normalize_rows_canonicalizes_jalali_only():
    rows = [{
        "doc_id": "d",
        "status": "CURRENT",
        "approval_date": "1403-1-1",
        "amendment_date": "",
        "effective_date": "1403/01/01",
        "valid_until": "1403/12/29",
        "parent_doc_id": "",
        "amends": "",
        "supersedes": "",
        "superseded_by": "",
    }]
    normalized = metadata_tools.normalize_rows(rows)
    assert normalized[0]["approval_date"] == "1403/01/01"
    assert normalized[0]["effective_date"] == "1403/01/01"
    assert normalized[0]["valid_until"] == "1403/12/29"
    assert normalized[0]["amendment_date"] == "-"
    assert normalized[0]["parent_doc_id"] == "-"
    assert normalized[0]["status"] == "current"


def test_missing_dates_are_allowed():
    rows = [_filled(
        approval_date="-",
        amendment_date="",
        effective_date="-",
        valid_until="",
    )]
    result = metadata_tools.validate_rows_detailed(rows, ["doc-1"])
    assert result["errors"] == []
    assert result["warnings"] == []


def test_validator_rejects_gregorian_date():
    rows = [_filled(approval_date="2024-03-20")]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(
        error["error"] == "gregorian_date_not_allowed" for error in errors
    )


def test_validator_accepts_mixed_separators_but_keeps_jalali():
    rows = [
        _filled(approval_date="1403-01-01", effective_date="1403/01/01"),
        _filled(
            doc_id="doc-2",
            status="superseded",
            approval_date="1403/01/01",
            effective_date="1403/01/01",
            valid_until="1403/12/29",
            superseded_by="doc-3",
        ),
    ]
    result = metadata_tools.validate_rows_detailed(
        rows, ["doc-1", "doc-2", "doc-3"]
    )
    assert result["errors"] == []


def test_validator_compares_valid_until_with_jdatetime():
    rows = [_filled(
        effective_date="1403/01/01",
        valid_until="1402/12/29",
    )]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(
        error["error"] == "valid_until_before_effective_date"
        for error in errors
    )


def test_validator_skips_comparison_when_one_date_missing():
    rows = [_filled(effective_date="1403/01/01", valid_until="-")]
    assert metadata_tools.validate_rows(rows, ["doc-1"]) == []


def test_validator_warns_but_does_not_block_superseded_without_superseded_by():
    rows = [_filled(status="superseded")]
    result = metadata_tools.validate_rows_detailed(rows, ["doc-1"])
    assert result["errors"] == []
    assert any(
        warning["warning"] == "superseded_without_superseded_by"
        for warning in result["warnings"]
    )


def test_validator_warns_when_parent_is_not_in_manifest():
    rows = [_filled(parent_doc_id="missing-parent")]
    result = metadata_tools.validate_rows_detailed(rows, ["doc-1"])
    assert result["errors"] == []
    assert any(
        warning["warning"] == "parent_not_in_manifest"
        for warning in result["warnings"]
    )


def test_validator_accepts_parent_in_manifest():
    rows = [_filled(parent_doc_id="doc-2")]
    result = metadata_tools.validate_rows_detailed(rows, ["doc-1", "doc-2"])
    assert result["errors"] == []
    assert result["warnings"] == []


def test_validator_rejects_unknown_legal_references():
    rows = [_filled(
        amends="missing-a",
        supersedes="missing-b",
        superseded_by="missing-c",
    )]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    fields = {
        error["field"]
        for error in errors
        if error["error"] == "reference_not_in_manifest"
    }
    assert fields == {"amends", "supersedes", "superseded_by"}


def test_validator_rejects_invalid_status():
    rows = [_filled(status="live")]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(error["error"] == "invalid_status" for error in errors)


def test_validator_rejects_unknown_doc_id():
    rows = [_filled(doc_id="missing")]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    assert any(error["error"] == "doc_id_not_in_manifest" for error in errors)


def test_validator_rejects_missing_required_columns():
    rows = [{
        "doc_id": "doc-1",
        "status": "current",
    }]
    errors = metadata_tools.validate_rows(rows, ["doc-1"])
    missing = {
        error["field"] for error in errors if error["error"] == "missing_column"
    }
    assert missing == {
        "approval_date", "amendment_date", "effective_date", "valid_until",
        "parent_doc_id", "amends", "supersedes", "superseded_by",
    }


def test_validator_warns_for_expired_valid_until():
    rows = [_filled(valid_until="1402/12/29")]
    result = metadata_tools.validate_rows_detailed(
        rows, ["doc-1"], today=jdatetime.date(1404, 1, 1)
    )
    assert result["errors"] == []
    assert any(
        warning["warning"] == "valid_until_in_past"
        for warning in result["warnings"]
    )


def test_validator_dry_run_does_not_modify_input(tmp_path):
    manifest = tmp_path / "manifest.csv"
    source = tmp_path / "filled.csv"
    _write_csv(manifest, [{"doc_id": "doc-1"}])
    _write_csv(source, [_filled(effective_date="1403/01/01", valid_until="1403/12/29")])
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
    _write_csv(source, [_filled(effective_date="1403/01/01")])
    before = source.read_bytes()
    rc = metadata_validate.main(
        ["--input", str(source), "--manifest", str(manifest), "--write"]
    )
    assert rc == 2
    assert source.read_bytes() == before
    assert not list(tmp_path.glob("filled.csv.bak.*"))
