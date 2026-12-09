# -*- coding: utf-8 -*-
"""Read-only metadata audit + CSV validation for the KNTU dataset (PE pre-work).

All dates are **Jalali**. Canonical storage is ``YYYY/MM/DD`` (zero-padded,
Persian calendar).  This module never converts Jalali ↔ Gregorian.  A
``YYYY-MM-DD`` value is accepted only as a separator variant of the same
Jalali date; a year ``>= 1700`` is rejected as a Gregorian date.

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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

import jdatetime

ALLOWED_STATUSES = {"current", "superseded", "archived", "amended", "draft"}
DATE_COLUMNS = ("approval_date", "amendment_date", "effective_date", "valid_until")
LINK_COLUMNS = ("amends", "supersedes")
REFERENCE_COLUMNS = ("parent_doc_id", "amends", "supersedes", "superseded_by")
HARD_REFERENCE_COLUMNS = ("amends", "supersedes", "superseded_by")
REQUIRED_VALIDATION_COLUMNS = (
    "doc_id",
    "status",
    "approval_date",
    "amendment_date",
    "effective_date",
    "valid_until",
    "parent_doc_id",
    "amends",
    "supersedes",
    "superseded_by",
)
TEMPLATE_COLUMNS = REQUIRED_VALIDATION_COLUMNS
CALENDAR = "jalali"
CANONICAL_DATE_FORMAT = "YYYY/MM/DD"
_DATE_RE = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")
_EMPTY_VALUES = {"", "-", "—", "none", "null", "nan"}
_TO_ASCII_DIGITS = {ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}
_TO_ASCII_DIGITS.update({ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")})


class DateParseError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _is_missing(value: Any) -> bool:
    return _clean(value).lower() in _EMPTY_VALUES


def _reference_target(value: Any) -> str:
    """Return the doc_id part of a document/node reference.

    ``METADATA_SCHEMA.md`` allows references such as ``doc-1`` and
    ``doc-1:a12``; both are accepted, but the base doc_id must exist.
    """
    text = _clean(value)
    if _is_missing(text):
        return ""
    return text.split(":", 1)[0].strip()


def _format_jalali(value: jdatetime.date) -> str:
    return "{:04d}/{:02d}/{:02d}".format(value.year, value.month, value.day)


def parse_date_value(value: Any) -> Tuple[Any, str]:
    """Parse a Jalali date; return ``(jdatetime.date|None, calendar)``.

    Accepted:
      * Jalali ``YYYY/MM/DD``;
      * Jalali ``YYYY-MM-DD`` (same date, different separator only);
      * Persian/Arabic digits and single-digit month/day.

    Rejected:
      * Gregorian years (``year >= 1700``) → ``gregorian_date_not_allowed``;
      * malformed/invalid dates.

    Missing values (``-``, empty, ``none``, ``null``) return ``(None, "empty")``.
    """
    text = _clean(value).translate(_TO_ASCII_DIGITS)
    if text.lower() in _EMPTY_VALUES:
        return None, "empty"
    match = _DATE_RE.match(text)
    if not match:
        raise DateParseError("invalid_date_format")
    year, month, day = (int(part) for part in match.groups())
    if year >= 1700:
        raise DateParseError("gregorian_date_not_allowed")
    if not (1 <= month <= 12 and 1 <= day <= 31):
        raise DateParseError("invalid_date")
    try:
        return jdatetime.date(year, month, day), "jalali"
    except ValueError as exc:
        raise DateParseError("invalid_date") from exc


def normalize_date_value(value: Any) -> str:
    """Return canonical Jalali ``YYYY/MM/DD`` or ``-`` for an empty value."""
    parsed, _calendar = parse_date_value(value)
    return _format_jalali(parsed) if parsed else "-"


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
    missing_approval = [
        row for row in docs if _is_missing(row.get("approval_date"))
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
    documents: List[Dict[str, str]] = []
    for row in docs:
        issues: List[str] = []
        status = _clean(row.get("status")).lower()
        if status != "current":
            issues.append("status_not_current")
        if _is_missing(row.get("approval_date")):
            issues.append("missing_approval_date")
        if _is_missing(row.get("effective_date")):
            issues.append("missing_effective_date")
        if _is_missing(row.get("valid_until")):
            issues.append("missing_valid_until")
        if all(_is_missing(row.get(column)) for column in LINK_COLUMNS):
            issues.append("missing_amends_or_supersedes")
        entry = {
            "doc_id": _clean(row.get("doc_id")),
            "title": _clean(row.get("title")),
            "doc_type": _clean(row.get("doc_type")),
            "status": _clean(row.get("status")),
            "approval_date": _clean(row.get("approval_date")),
            "amendment_date": _clean(row.get("amendment_date")),
            "effective_date": _clean(row.get("effective_date")),
            "valid_until": _clean(row.get("valid_until")),
            "parent_doc_id": _clean(row.get("parent_doc_id")),
            "amends": _clean(row.get("amends")),
            "supersedes": _clean(row.get("supersedes")),
            "superseded_by": _clean(row.get("superseded_by")),
            "issues": ";".join(issues),
        }
        documents.append(entry)
        if issues:
            gap_rows.append(entry)

    manifest_ids = {_clean(row.get("doc_id")) for row in docs}
    chunk_ids = {_clean(row.get("doc_id")) for row in chunk_rows}
    missing_from_chunks = sorted(manifest_ids - chunk_ids)
    chunks_without_manifest = sorted(chunk_ids - manifest_ids)
    priority_missing_chunks = [
        entry for entry in documents if entry["doc_id"] in missing_from_chunks
    ]
    priority_regulation_docs = [
        entry["doc_id"]
        for entry in documents
        if entry["doc_type"] in ("regulation", "regulation_amendment")
        and entry["issues"]
    ]

    return {
        "calendar": CALENDAR,
        "canonical_date_format": CANONICAL_DATE_FORMAT,
        "document_count": len(docs),
        "chunk_count": len(chunk_rows),
        "chunk_document_count": len(chunk_ids),
        "status_not_current": len(non_current),
        "missing_approval_date": len(missing_approval),
        "missing_effective_date": len(missing_effective),
        "missing_valid_until": len(missing_valid),
        "missing_amends_or_supersedes": len(missing_links),
        "documents_needing_review": len(gap_rows),
        "missing_from_chunks": missing_from_chunks,
        "chunks_without_manifest": chunks_without_manifest,
        "priority_missing_chunks": priority_missing_chunks,
        "priority_regulation_docs": priority_regulation_docs,
        "documents": documents,
        "gaps": gap_rows,
    }


def write_audit_report(
    audit: Dict[str, Any],
    output_dir: Path,
    *,
    manifest_path: Path,
    chunks_path: Path,
) -> Tuple[Path, Path, Path]:
    """Write README.md + gaps CSV + fill template under output_dir."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "metadata_gaps.csv"
    fieldnames = [
        "doc_id", "title", "status", "approval_date", "amendment_date",
        "effective_date", "valid_until", "parent_doc_id", "amends",
        "supersedes", "superseded_by", "issues",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in audit["gaps"]:
            writer.writerow({key: row.get(key, "") for key in fieldnames})

    def template_date(value: Any) -> str:
        # An unparseable manifest date is unsafe to pre-fill; leave it for the
        # reviewer to replace. The raw value remains in metadata_gaps.csv.
        try:
            return normalize_date_value(value)
        except DateParseError:
            return "-"

    template_path = output_dir / "metadata_fill_template.csv"
    template_fields = list(TEMPLATE_COLUMNS)
    with template_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=template_fields)
        writer.writeheader()
        for row in audit.get("documents", []):
            writer.writerow(
                {
                    "doc_id": row.get("doc_id", ""),
                    "status": row.get("status", "current") or "current",
                    "approval_date": template_date(row.get("approval_date")),
                    "amendment_date": template_date(row.get("amendment_date")),
                    "effective_date": template_date(row.get("effective_date")),
                    "valid_until": template_date(row.get("valid_until")),
                    "parent_doc_id": row.get("parent_doc_id", "-") or "-",
                    "amends": row.get("amends", "-") or "-",
                    "supersedes": row.get("supersedes", "-") or "-",
                    "superseded_by": row.get("superseded_by", "-") or "-",
                }
            )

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
        f"| بدون approval_date | {audit['missing_approval_date']} |",
        f"| بدون effective_date | {audit['missing_effective_date']} |",
        f"| بدون valid_until | {audit['missing_valid_until']} |",
        f"| بدون supersedes/amends | {audit['missing_amends_or_supersedes']} |",
        f"| اسناد نیازمند بررسی | {audit['documents_needing_review']} |",
        "",
        "## تقویم و فرمت تاریخ (canonical)",
        f"- تقویم ثابت: **{CALENDAR}**.",
        f"- ذخیره‌سازی نهایی: **Jalali `{CANONICAL_DATE_FORMAT}`**.",
        "- ورودی `YYYY-MM-DD` فقط از نظر جداکننده پذیرفته می‌شود؛ همان تاریخ "
        "شمسی است و هرگز به میلادی تبدیل نمی‌شود.",
        "- سال `>= 1700` میلادی است و رد می‌شود.",
        "- نبود تاریخ مجاز است (`-` یا خالی).",
        "",
        "## فایل پر کردن",
        f"- `metadata_fill_template.csv` با {audit['document_count']} ردیف.",
        "- ستون‌ها: `{}`.".format(",".join(TEMPLATE_COLUMNS)),
        "- `-` به‌معنای مقدار نامشخص/بدون ارتباط است.",
        "",
        "## قواعد اعتبارسنجی",
        "- `status` فقط یکی از `current`, `superseded`, `archived`, `amended`, `draft`.",
        "- تاریخ‌ها Jalali و به شکل `YYYY/MM/DD` هستند؛ هیچ تبدیل میلادی انجام نمی‌شود.",
        "- `valid_until` فقط وقتی هم `effective_date` و هم `valid_until` موجود باشند "
        "نباید قبل از آن باشد (مقایسه با `jdatetime`).",
        "- `amends`, `supersedes`, `superseded_by` اگر موجود باشند باید `doc_id` "
        "معتبر در manifest باشند.",
        "- `parent_doc_id` اگر موجود باشد باید `doc_id` معتبر باشد؛ در غیر این صورت "
        "فقط warning ثبت می‌شود.",
        "- `status=superseded` بدون `superseded_by` فقط warning است، نه error.",
        "",
        "## اولویت بررسی",
    ]
    if audit.get("priority_missing_chunks"):
        ids = [item["doc_id"] for item in audit["priority_missing_chunks"]]
        lines.append(
            "- **P0 — بدون chunk:** " + ", ".join(ids)
        )
    if audit.get("priority_regulation_docs"):
        lines.append(
            "- **P1 — regulation/regulation_amendment:** "
            + ", ".join(audit["priority_regulation_docs"])
        )
    lines.extend(
        [
            "- **P2 — سایر اسناد:** ابتدا `approval_date`، `effective_date` و "
            "`valid_until` ثبت شود، سپس `parent_doc_id`/`amends`/`supersedes`.",
            "",
            "## نکات",
            "- `-` در manifest به‌معنای مقدار ثبت‌نشده در نظر گرفته شده است.",
            "- فهرست کامل doc_idها در `metadata_gaps.csv` است.",
        ]
    )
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
    return readme_path, csv_path, template_path


def validate_rows_detailed(
    rows: Sequence[Dict[str, Any]],
    manifest_ids: Iterable[str],
    *,
    today: Any = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Validate rows; return ``{"errors": [...], "warnings": [...]}``.

    Errors block a write. Warnings are advisory (e.g. a missing parent row or
    ``status=superseded`` without ``superseded_by``).
    """
    manifest_set = {str(item).strip() for item in manifest_ids}
    today = today or jdatetime.date.today()
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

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

        parsed_dates: Dict[str, Any] = {}
        for column in DATE_COLUMNS:
            value = _clean(row.get(column))
            if _is_missing(value):
                continue
            try:
                parsed, _calendar = parse_date_value(value)
            except DateParseError as exc:
                errors.append(
                    {
                        "row": index,
                        "field": column,
                        "value": value,
                        "error": exc.code,
                    }
                )
                continue
            if parsed is not None:
                parsed_dates[column] = parsed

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
        if (
            "valid_until" in parsed_dates
            and parsed_dates["valid_until"] < today
        ):
            warnings.append(
                {
                    "row": index,
                    "field": "valid_until",
                    "value": _clean(row.get("valid_until")),
                    "warning": "valid_until_in_past",
                }
            )

        for column in HARD_REFERENCE_COLUMNS:
            value = _clean(row.get(column))
            if _is_missing(value):
                continue
            target = _reference_target(value)
            if target not in manifest_set:
                errors.append(
                    {
                        "row": index,
                        "field": column,
                        "value": value,
                        "error": "reference_not_in_manifest",
                    }
                )

        parent = _clean(row.get("parent_doc_id"))
        if not _is_missing(parent):
            target = _reference_target(parent)
            if target not in manifest_set:
                warnings.append(
                    {
                        "row": index,
                        "field": "parent_doc_id",
                        "value": parent,
                        "warning": "parent_not_in_manifest",
                    }
                )

        if status == "superseded" and _is_missing(row.get("superseded_by")):
            warnings.append(
                {
                    "row": index,
                    "field": "superseded_by",
                    "value": _clean(row.get("superseded_by")),
                    "warning": "superseded_without_superseded_by",
                }
            )

    return {"errors": errors, "warnings": warnings}


def validate_rows(
    rows: Sequence[Dict[str, Any]],
    manifest_ids: Iterable[str],
    *,
    today: Any = None,
) -> List[Dict[str, Any]]:
    """Backward-compatible validator: return only blocking errors."""
    return validate_rows_detailed(
        rows, manifest_ids, today=today
    )["errors"]


def normalize_rows(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, str]]:
    normalized: List[Dict[str, str]] = []
    for row in rows:
        out = {key: _clean(value) for key, value in row.items()}
        for column in TEMPLATE_COLUMNS:
            out.setdefault(column, "-")
        out["status"] = out.get("status", "").lower()
        for column in DATE_COLUMNS:
            try:
                out[column] = normalize_date_value(out.get(column))
            except DateParseError:
                out[column] = out.get(column) or "-"
        for column in REFERENCE_COLUMNS:
            if _is_missing(out.get(column)):
                out[column] = "-"
        normalized.append(out)
    return normalized


def _csv_fieldnames(path: Path) -> List[str]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        return next(reader, [])


def write_validated_csv(
    input_path: Path,
    rows: Sequence[Dict[str, Any]],
) -> Path:
    """Backup the input, then atomically write normalized rows back to it."""
    input_path = Path(input_path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    backup = input_path.with_name(
        "{}.bak.{}".format(input_path.name, stamp)
    )
    shutil.copy2(input_path, backup)
    fieldnames = list(rows[0].keys()) if rows else _csv_fieldnames(input_path)
    temp_path = input_path.with_name(input_path.name + ".tmp")
    with temp_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    temp_path.replace(input_path)
    return backup


__all__ = [
    "ALLOWED_STATUSES",
    "CALENDAR",
    "CANONICAL_DATE_FORMAT",
    "DATE_COLUMNS",
    "DateParseError",
    "HARD_REFERENCE_COLUMNS",
    "LINK_COLUMNS",
    "REFERENCE_COLUMNS",
    "REQUIRED_VALIDATION_COLUMNS",
    "TEMPLATE_COLUMNS",
    "audit_metadata",
    "load_chunk_rows",
    "load_csv_rows",
    "normalize_date_value",
    "normalize_rows",
    "parse_date_value",
    "validate_rows",
    "validate_rows_detailed",
    "write_audit_report",
    "write_validated_csv",
]
