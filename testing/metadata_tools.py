# -*- coding: utf-8 -*-
"""Read-only metadata audit + CSV validation for the KNTU dataset (PE pre-work).

Important: this module never writes inside ``dataset-audit/`` or
``final_database/``. The audit writes reports under ``testing/reports/`` only;
the validator is dry-run by default and requires both ``--write`` and ``--yes``
before it touches its input CSV.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

ALLOWED_STATUSES = {"current", "superseded", "archived", "amended", "draft"}
DATE_COLUMNS = ("effective_date", "valid_until")
LINK_COLUMNS = ("amends", "supersedes")
REQUIRED_VALIDATION_COLUMNS = ("doc_id", "status", "effective_date", "valid_until")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_EMPTY_VALUES = {"", "-", "—", "none", "null"}


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _is_missing(value: Any) -> bool:
    return _clean(value).lower() in _EMPTY_VALUES


def load_csv_rows(path: Path) -> List[Dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def load_chunk_rows(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                rows.append(value)
    return rows


def audit_metadata(
    manifest_rows: Sequence[Dict[str, Any]],
    chunk_rows: Sequence[Dict[str, Any]] = (),
) -> Dict[str, Any]:
    """Return audit counts and one gap row per document needing review."""
    docs = [dict(row) for row in manifest_rows]
    non_current = [
        row for row in docs
        if _clean(row.get("status")).lower() != "current"
    ]
    missing_effective = [
        row for row in docs if _is_missing(row.get("effective_date"))
    ]
    missing_valid = [
        row for row in docs if _is_missing(row.get("valid_until"))
    ]
    missing_links = [
        row for row in docs
        if all(_is_missing(row.get(column)) for column in LINK_COLUMNS)
    ]

    gap_rows: List[Dict[str, str]] = []
    for row in docs:
        issues: List[str] = []
        status = _clean(row.get("status")).lower()
        if status != "current":
            issues.append("status_not_current")
        if _is_missing(row.get("effective_date")):
            issues.append("missing_effective_date")
        if _is_missing(row.get("valid_until")):
            issues.append("missing_valid_until")
        if all(_is_missing(row.get(column)) for column in LINK_COLUMNS):
            issues.append("missing_amends_or_supersedes")
        if not issues:
            continue
        gap_rows.append(
            {
                "doc_id": _clean(row.get("doc_id")),
                "title": _clean(row.get("title")),
                "status": _clean(row.get("status")),
                "effective_date": _clean(row.get("effective_date")),
                "valid_until": _clean(row.get("valid_until")),
                "amends": _clean(row.get("amends")),
                "supersedes": _clean(row.get("supersedes")),
                "superseded_by": _clean(row.get("superseded_by")),
                "issues": ";".join(issues),
            }
        )

    manifest_ids = {_clean(row.get("doc_id")) for row in docs}
    chunk_ids = {_clean(row.get("doc_id")) for row in chunk_rows}
    missing_from_chunks = sorted(manifest_ids - chunk_ids)
    chunks_without_manifest = sorted(chunk_ids - manifest_ids)

    return {
        "document_count": len(docs),
        "chunk_count": len(chunk_rows),
        "chunk_document_count": len(chunk_ids),
        "status_not_current": len(non_current),
        "missing_effective_date": len(missing_effective),
        "missing_valid_until": len(missing_valid),
        "missing_amends_or_supersedes": len(missing_links),
        "documents_needing_review": len(gap_rows),
        "missing_from_chunks": missing_from_chunks,
        "chunks_without_manifest": chunks_without_manifest,
        "gaps": gap_rows,
    }


def write_audit_report(
    audit: Dict[str, Any],
    output_dir: Path,
    *,
    manifest_path: Path,
    chunks_path: Path,
) -> Tuple[Path, Path]:
    """Write README.md + metadata_gaps.csv under output_dir (never in dataset)."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "metadata_gaps.csv"
    fieldnames = [
        "doc_id", "title", "status", "effective_date", "valid_until",
        "amends", "supersedes", "superseded_by", "issues",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in audit["gaps"]:
            writer.writerow({key: row.get(key, "") for key in fieldnames})

    readme_path = output_dir / "README.md"
    lines = [
        "# Metadata gaps audit",
        "",
        "این گزارش read-only است و هیچ فایلی در `dataset-audit/` یا "
        "`final_database/` تغییر نکرده است.",
        "",
        "## ورودی‌ها",
        f"- manifest: `{manifest_path}`",
        f"- chunks: `{chunks_path}`",
        "",
        "## خلاصه",
        "| متریک | مقدار |",
        "|---|---:|",
        f"| اسناد manifest | {audit['document_count']} |",
        f"| اسناد دارای chunk | {audit['chunk_document_count']} |",
        f"| status != current | {audit['status_not_current']} |",
        f"| بدون effective_date | {audit['missing_effective_date']} |",
        f"| بدون valid_until | {audit['missing_valid_until']} |",
        f"| بدون supersedes/amends | {audit['missing_amends_or_supersedes']} |",
        f"| اسناد نیازمند بررسی | {audit['documents_needing_review']} |",
        "",
        "## نکات",
        "- `-` در manifest به‌معنای مقدار ثبت‌نشده در نظر گرفته شده است.",
        "- تاریخ‌های Jalali موجود در manifest در این گزارش validate نشده‌اند؛ "
        "ابزار validator ورودی دستی با فرمت `YYYY-MM-DD` را بررسی می‌کند.",
        "- فهرست کامل doc_idها در `metadata_gaps.csv` است.",
    ]
    if audit["missing_from_chunks"]:
        lines.append(
            "- doc_idهای manifest بدون chunk: "
            + ", ".join(audit["missing_from_chunks"][:20])
            + (" ..." if len(audit["missing_from_chunks"]) > 20 else "")
        )
    if audit["chunks_without_manifest"]:
        lines.append(
            "- doc_idهای chunk بدون manifest: "
            + ", ".join(audit["chunks_without_manifest"][:20])
            + (" ..." if len(audit["chunks_without_manifest"]) > 20 else "")
        )
    lines.append("")
    readme_path.write_text("\n".join(lines), encoding="utf-8", newline="")
    return readme_path, csv_path


def _parse_iso_date(value: str) -> date:
    return date.fromisoformat(value)


def validate_rows(
    rows: Sequence[Dict[str, Any]],
    manifest_ids: Iterable[str],
) -> List[Dict[str, Any]]:
    """Validate manually filled rows; returns one error dict per violation."""
    manifest_set = {str(item).strip() for item in manifest_ids}
    errors: List[Dict[str, Any]] = []
    for index, row in enumerate(rows, start=2):  # header is line 1
        for column in REQUIRED_VALIDATION_COLUMNS:
            if column not in row:
                errors.append(
                    {"row": index, "field": column, "error": "missing_column"}
                )

        doc_id = _clean(row.get("doc_id"))
        if not doc_id or doc_id not in manifest_set:
            errors.append(
                {
                    "row": index,
                    "field": "doc_id",
                    "value": doc_id,
                    "error": "doc_id_not_in_manifest",
                }
            )

        status = _clean(row.get("status")).lower()
        if status not in ALLOWED_STATUSES:
            errors.append(
                {
                    "row": index,
                    "field": "status",
                    "value": status,
                    "error": "invalid_status",
                }
            )

        parsed_dates: Dict[str, date] = {}
        for column in DATE_COLUMNS:
            value = _clean(row.get(column))
            if value == "-":
                continue
            if not _DATE_RE.match(value):
                errors.append(
                    {
                        "row": index,
                        "field": column,
                        "value": value,
                        "error": "invalid_date_format",
                    }
                )
                continue
            try:
                parsed_dates[column] = _parse_iso_date(value)
            except ValueError:
                errors.append(
                    {
                        "row": index,
                        "field": column,
                        "value": value,
                        "error": "invalid_date",
                    }
                )

        if (
            "effective_date" in parsed_dates
            and "valid_until" in parsed_dates
            and parsed_dates["valid_until"] < parsed_dates["effective_date"]
        ):
            errors.append(
                {
                    "row": index,
                    "field": "valid_until",
                    "value": _clean(row.get("valid_until")),
                    "error": "valid_until_before_effective_date",
                }
            )
    return errors


def normalize_rows(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, str]]:
    normalized: List[Dict[str, str]] = []
    for row in rows:
        out = {key: _clean(value) for key, value in row.items()}
        out["status"] = out.get("status", "").lower()
        for column in DATE_COLUMNS:
            out[column] = out.get(column) or "-"
        normalized.append(out)
    return normalized


def write_validated_csv(
    input_path: Path,
    rows: Sequence[Dict[str, Any]],
) -> Path:
    """Backup the input, then write normalized rows back to it."""
    input_path = Path(input_path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup = input_path.with_name(
        "{}.bak.{}".format(input_path.name, stamp)
    )
    shutil.copy2(input_path, backup)
    fieldnames = list(rows[0].keys()) if rows else []
    with input_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return backup


__all__ = [
    "ALLOWED_STATUSES",
    "DATE_COLUMNS",
    "LINK_COLUMNS",
    "REQUIRED_VALIDATION_COLUMNS",
    "audit_metadata",
    "load_chunk_rows",
    "load_csv_rows",
    "normalize_rows",
    "validate_rows",
    "write_audit_report",
    "write_validated_csv",
]
