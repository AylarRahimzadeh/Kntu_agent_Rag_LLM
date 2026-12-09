# -*- coding: utf-8 -*-
"""Shared Jalali metadata editor for the dataset manifest and knowledge JSONL.

This is the single write path used by the supervisor API, the CLI and the
tests.  It deliberately does **not** call an LLM or the RAG engine.

Rules
-----
* All dates are Jalali.  Canonical storage is ``YYYY/MM/DD``.
* ``YYYY-MM-DD`` is accepted only as a separator variant of the same Jalali
  date; there is no Jalali ↔ Gregorian conversion anywhere in this module.
* A year ``>= 1700`` is Gregorian and is rejected.
* Missing dates are allowed (stored as ``-``).
* ``valid_until >= effective_date`` is checked only when both are present,
  using ``jdatetime``.
* ``status=superseded`` without ``superseded_by`` is a warning, not an error.
* An unknown ``parent_doc_id`` is a warning; unknown ``amends`` /
  ``supersedes`` / ``superseded_by`` are errors.

Write path
----------
A timestamped backup directory is created first, then every changed file is
staged as ``*.tmp`` and atomically replaced.  A JSONL audit entry records the
before/after values.  ``reindex_pending`` is set after a successful write.
A repeated identical patch is a no-op (idempotent).
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import jdatetime

import config

logger = logging.getLogger(__name__)

CALENDAR = "jalali"
CANONICAL_DATE_FORMAT = "YYYY/MM/DD"
ALLOWED_STATUSES = {"current", "superseded", "archived", "amended", "draft"}
EDITABLE_FIELDS = (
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
DATE_FIELDS = ("approval_date", "amendment_date", "effective_date", "valid_until")
HARD_REFERENCE_FIELDS = ("amends", "supersedes", "superseded_by")
MISSING_VALUES = {"", "-", "—", "none", "null", "nan"}
_DATE_RE = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")
_TO_ASCII_DIGITS = {ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}
_TO_ASCII_DIGITS.update({ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")})


class MetadataValidationError(ValueError):
    """Raised when a metadata patch contains blocking errors."""

    def __init__(self, errors: Sequence[dict], warnings: Sequence[dict] = ()) -> None:
        self.errors = list(errors)
        self.warnings = list(warnings)
        message = "; ".join(
            "{}: {}".format(error.get("field", "?"), error.get("message", error.get("code", "")))
            for error in self.errors
        )
        super().__init__(message or "metadata validation failed")


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _is_missing(value: Any) -> bool:
    return _clean(value).lower() in MISSING_VALUES


def _format_jalali(value: jdatetime.date) -> str:
    return "{:04d}/{:02d}/{:02d}".format(value.year, value.month, value.day)


def parse_jalali_date(value: Any) -> Optional[jdatetime.date]:
    """Parse a Jalali date without converting it to Gregorian.

    Returns ``None`` for an allowed missing value.  Raises ``ValueError`` with a
    Persian message for a malformed date or a Gregorian year.
    """
    text = _clean(value).translate(_TO_ASCII_DIGITS)
    if text.lower() in MISSING_VALUES:
        return None
    match = _DATE_RE.match(text)
    if not match:
        raise ValueError("قالب تاریخ باید YYYY/MM/DD شمسی باشد")
    year, month, day = (int(part) for part in match.groups())
    if year >= 1700:
        raise ValueError("تاریخ میلادی مجاز نیست؛ فقط تاریخ شمسی وارد کنید")
    if not (1 <= month <= 12 and 1 <= day <= 31):
        raise ValueError("تاریخ شمسی معتبر نیست")
    try:
        return jdatetime.date(year, month, day)
    except ValueError as exc:
        raise ValueError("تاریخ شمسی معتبر نیست") from exc


def canonical_jalali_date(value: Any) -> str:
    parsed = parse_jalali_date(value)
    return _format_jalali(parsed) if parsed else "-"


def _reference_target(value: Any) -> str:
    text = _clean(value)
    if _is_missing(text):
        return ""
    return text.split(":", 1)[0].strip()


def _normalise_existing(field: str, value: Any) -> str:
    if field == "status":
        return _clean(value).lower() or "current"
    if field in DATE_FIELDS:
        try:
            return canonical_jalali_date(value)
        except ValueError:
            return _clean(value) or "-"
    return _clean(value) or "-"


def _raw_or_normalised(field: str, value: Any) -> str:
    """Return the value as stored, falling back to the normal form when empty.

    Audit entries use this so a canonicalisation edit (``1393/9/4`` ->
    ``1393/09/04``) records the real before value, not the normalised one.
    """
    text = _clean(value)
    if text:
        return text
    return _normalise_existing(field, value)


def _field_changed(field: str, current_value: Any, value: str) -> bool:
    """Whether ``value`` must be written for ``field``.

    A date/status patch is also a change when the stored text is not canonical,
    even if the semantic value is identical.  Without this, a manifest holding
    ``1393/9/4`` would never be rewritten to the approved ``1393/09/04``.
    """
    if _normalise_existing(field, current_value) != value:
        return True
    if field in DATE_FIELDS or field == "status":
        return _clean(current_value) != value
    return False


def _load_manifest(path: Path) -> Tuple[List[str], List[Dict[str, str]]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    for field in EDITABLE_FIELDS:
        if field not in fieldnames:
            fieldnames.append(field)
    return fieldnames, rows


def _manifest_format(path: Path) -> Dict[str, str]:
    """Detect the manifest's BOM and line ending style.

    The manifest is the dataset's source of truth; an edit must not silently
    reformat the whole file.  ``utf-8-sig`` keeps the BOM when present and the
    detected line terminator keeps CRLF/LF stable.
    """
    raw = Path(path).read_bytes()
    encoding = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    crlf = raw.count(b"\r\n")
    lf = raw.count(b"\n") - crlf
    return {
        "encoding": encoding,
        "lineterminator": "\r\n" if crlf > lf else "\n",
    }


def _manifest_csv_text(
    fieldnames: Sequence[str],
    rows: Sequence[Dict[str, Any]],
    *,
    lineterminator: str = "\n",
) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=list(fieldnames),
        lineterminator=lineterminator,
        extrasaction="ignore",
        restval="-",
    )
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _read_jsonl(path: Path) -> List[dict]:
    records: List[dict] = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            value = json.loads(line)
            if isinstance(value, dict):
                records.append(value)
    return records


def _jsonl_text(records: Sequence[dict]) -> str:
    return "".join(
        json.dumps(record, ensure_ascii=False) + "\n" for record in records
    )


def _parent_payload(row: Dict[str, Any], rows: Sequence[Dict[str, Any]]) -> Optional[dict]:
    parent_id = _clean(row.get("parent_doc_id"))
    if _is_missing(parent_id):
        return None
    for candidate in rows:
        if _clean(candidate.get("doc_id")) == parent_id:
            return {
                "doc_id": parent_id,
                "title": _clean(candidate.get("title")),
                "approval_date": _clean(candidate.get("approval_date")) or "-",
            }
    return {
        "doc_id": parent_id,
        "title": None,
        "approval_date": None,
        "missing": True,
    }


def validate_patch(
    doc_id: str,
    patch: Dict[str, Any],
    manifest_rows: Sequence[Dict[str, Any]],
    *,
    today: Optional[jdatetime.date] = None,
) -> Dict[str, Any]:
    """Validate a patch against the manifest; return errors/warnings/merged row."""
    manifest_ids = {_clean(row.get("doc_id")) for row in manifest_rows}
    errors: List[dict] = []
    warnings: List[dict] = []
    normalized: Dict[str, str] = {}

    if doc_id not in manifest_ids:
        errors.append(
            {
                "field": "doc_id",
                "code": "doc_id_not_in_manifest",
                "message": "سند در manifest وجود ندارد",
            }
        )
        return {
            "valid": False,
            "errors": errors,
            "warnings": warnings,
            "normalized": normalized,
            "merged": {},
        }

    unknown = sorted(set(patch) - set(EDITABLE_FIELDS))
    for field in unknown:
        errors.append(
            {
                "field": field,
                "code": "unsupported_field",
                "message": "این فیلد قابل ویرایش نیست",
            }
        )

    current = next(
        row for row in manifest_rows if _clean(row.get("doc_id")) == doc_id
    )

    for field in EDITABLE_FIELDS:
        if field not in patch:
            continue
        raw = patch[field]
        if field == "status":
            status = _clean(raw).lower()
            if status not in ALLOWED_STATUSES:
                errors.append(
                    {
                        "field": field,
                        "code": "invalid_status",
                        "message": "وضعیت مجاز نیست",
                    }
                )
                continue
            normalized[field] = status
        elif field in DATE_FIELDS:
            try:
                normalized[field] = canonical_jalali_date(raw)
            except ValueError as exc:
                errors.append(
                    {
                        "field": field,
                        "code": "invalid_jalali_date",
                        "message": str(exc),
                    }
                )
        elif field == "parent_doc_id":
            target = _reference_target(raw)
            normalized[field] = target or "-"
            if target and target not in manifest_ids:
                warnings.append(
                    {
                        "field": field,
                        "code": "parent_not_in_manifest",
                        "message": "سند والد در manifest پیدا نشد",
                    }
                )
        else:
            text = _clean(raw)
            target = _reference_target(text)
            normalized[field] = text or "-"
            if target and target not in manifest_ids:
                errors.append(
                    {
                        "field": field,
                        "code": "reference_not_in_manifest",
                        "message": "doc_id ارجاع‌شده در manifest پیدا نشد",
                    }
                )

    merged = dict(current)
    merged.update(normalized)

    effective = None
    valid = None
    for field in ("effective_date", "valid_until"):
        try:
            parsed = parse_jalali_date(merged.get(field))
        except ValueError:
            parsed = None
        if field == "effective_date":
            effective = parsed
        else:
            valid = parsed
    if effective is not None and valid is not None and valid < effective:
        errors.append(
            {
                "field": "valid_until",
                "code": "valid_until_before_effective_date",
                "message": "valid_until نباید قبل از effective_date باشد",
            }
        )
    if valid is not None and valid < (today or jdatetime.date.today()):
        warnings.append(
            {
                "field": "valid_until",
                "code": "valid_until_in_past",
                "message": "valid_until در گذشته است",
            }
        )

    if (
        _clean(merged.get("status")).lower() == "superseded"
        and _is_missing(merged.get("superseded_by"))
    ):
        warnings.append(
            {
                "field": "superseded_by",
                "code": "superseded_without_superseded_by",
                "message": "وضعیت superseded بدون superseded_by ثبت شده است",
            }
        )

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "normalized": normalized,
        "merged": merged,
        "current": current,
    }


def _backup_dataset(
    manifest_path: Path,
    knowledge_dir: Path,
    backup_root: Path,
) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    backup_dir = Path(backup_root) / "metadata_{}".format(stamp)
    backup_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(manifest_path, backup_dir / manifest_path.name)
    knowledge_backup = backup_dir / "knowledge"
    knowledge_backup.mkdir()
    for path in sorted(Path(knowledge_dir).glob("*.jsonl")):
        shutil.copy2(path, knowledge_backup / path.name)
    return backup_dir


def _restore_backup(
    backup_dir: Path,
    manifest_path: Path,
    knowledge_dir: Path,
) -> None:
    shutil.copy2(Path(backup_dir) / manifest_path.name, manifest_path)
    knowledge_backup = Path(backup_dir) / "knowledge"
    for path in sorted(knowledge_backup.glob("*.jsonl")):
        shutil.copy2(path, Path(knowledge_dir) / path.name)


def _append_audit(
    audit_log_path: Path,
    *,
    doc_id: str,
    actor: Optional[str],
    before: Dict[str, Any],
    after: Dict[str, Any],
    backup_dir: Path,
) -> None:
    path = Path(audit_log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "doc_id": doc_id,
        "actor": actor,
        "calendar": CALENDAR,
        "before": before,
        "after": after,
        "backup_dir": str(backup_dir),
        "reindex_pending": True,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _set_reindex_pending() -> None:
    try:
        from services import settings_service

        settings_service.set_reindex_pending(True)
    except Exception:  # pragma: no cover - settings are optional in CLI tests
        logger.warning("could not set reindex_pending", exc_info=True)


def update_document_metadata(
    doc_id: str,
    patch: Dict[str, Any],
    *,
    actor: Optional[str] = None,
    manifest_path: Optional[Path] = None,
    knowledge_dir: Optional[Path] = None,
    backup_root: Optional[Path] = None,
    audit_log_path: Optional[Path] = None,
    write: bool = False,
    set_reindex: bool = True,
    today: Optional[jdatetime.date] = None,
) -> Dict[str, Any]:
    """Validate and optionally write one document's metadata.

    ``write=False`` is a dry-run: validation and a before/after preview only.
    """
    manifest_path = Path(manifest_path or config.DATASET_MANIFEST)
    knowledge_dir = Path(knowledge_dir or (config.DATASET_DIR / "knowledge"))
    backup_root = Path(backup_root or (config.DATASET_DIR / "backups"))
    audit_log_path = Path(
        audit_log_path or (config.DATASET_DIR / "audit" / "metadata_edits.jsonl")
    )

    fieldnames, rows = _load_manifest(manifest_path)
    validation = validate_patch(doc_id, patch, rows, today=today)
    if not validation["valid"]:
        raise MetadataValidationError(
            validation["errors"], validation["warnings"]
        )

    current = validation["current"]
    normalized = validation["normalized"]
    changed_fields = [
        field
        for field, value in normalized.items()
        if _field_changed(field, current.get(field), value)
    ]
    before = {
        field: _raw_or_normalised(field, current.get(field))
        for field in normalized
    }
    after = {field: normalized[field] for field in normalized}
    parent = _parent_payload(validation["merged"], rows)

    base_result = {
        "doc_id": doc_id,
        "calendar": CALENDAR,
        "canonical_date_format": CANONICAL_DATE_FORMAT,
        "changed": bool(changed_fields),
        "changed_fields": changed_fields,
        "before": before,
        "after": after,
        "warnings": validation["warnings"],
        "parent": parent,
        "reindex_pending": False,
    }
    if not changed_fields:
        return base_result
    if not write:
        return base_result

    backup_dir = _backup_dataset(manifest_path, knowledge_dir, backup_root)
    manifest_format = _manifest_format(manifest_path)

    new_rows: List[Dict[str, Any]] = []
    for row in rows:
        if _clean(row.get("doc_id")) == doc_id:
            updated = dict(row)
            updated.update(normalized)
            new_rows.append(updated)
        else:
            new_rows.append(row)

    jsonl_changes: List[Tuple[Path, List[dict]]] = []
    for path in sorted(knowledge_dir.glob("*.jsonl")):
        records = _read_jsonl(path)
        touched = False
        for record in records:
            if _clean(record.get("doc_id")) != doc_id:
                continue
            for field, value in normalized.items():
                record[field] = value
            record["calendar"] = CALENDAR
            touched = True
        if touched:
            jsonl_changes.append((path, records))

    staged: List[Tuple[Path, Path]] = []
    try:
        manifest_tmp = manifest_path.with_name(manifest_path.name + ".tmp")
        manifest_tmp.write_text(
            _manifest_csv_text(
                fieldnames,
                new_rows,
                lineterminator=manifest_format["lineterminator"],
            ),
            encoding=manifest_format["encoding"],
            newline="",
        )
        staged.append((manifest_tmp, manifest_path))
        for path, records in jsonl_changes:
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(_jsonl_text(records), encoding="utf-8", newline="")
            staged.append((tmp, path))
        for tmp, path in staged:
            tmp.replace(path)
    except Exception:
        _restore_backup(backup_dir, manifest_path, knowledge_dir)
        for tmp, _path in staged:
            try:
                tmp.unlink()
            except OSError:
                pass
        raise

    _append_audit(
        audit_log_path,
        doc_id=doc_id,
        actor=actor,
        before=before,
        after=after,
        backup_dir=backup_dir,
    )
    if set_reindex:
        _set_reindex_pending()

    return {
        **base_result,
        "reindex_pending": True,
        "backup_dir": str(backup_dir),
        "audit_log": str(audit_log_path),
        "manifest_path": str(manifest_path),
        "knowledge_dir": str(knowledge_dir),
    }


__all__ = [
    "ALLOWED_STATUSES",
    "CALENDAR",
    "CANONICAL_DATE_FORMAT",
    "DATE_FIELDS",
    "EDITABLE_FIELDS",
    "MetadataValidationError",
    "canonical_jalali_date",
    "parse_jalali_date",
    "update_document_metadata",
    "validate_patch",
]
