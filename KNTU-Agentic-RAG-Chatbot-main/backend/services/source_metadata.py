# -*- coding: utf-8 -*-
"""Source status/validity helpers for the live prompts (PE-T22).

The retrieval engine carries regulation metadata such as ``status``,
``approval_date``, ``amendment_date``, ``effective_date``, ``valid_until``,
``parent_doc_id`` and ``superseded_by``.  This module turns that metadata into
compact prompt-header lines and a human warning when a source is not current
or has expired.

All dates are **Jalali**.  ``YYYY-MM-DD`` is accepted only as a separator
variant of the same Jalali date.  There is no Jalali ↔ Gregorian conversion;
comparisons use ``jdatetime`` and ``jdatetime.date.today()``.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import jdatetime

STATUS_LABELS = {
    "current": "جاری",
    "superseded": "منسوخ",
    "archived": "بایگانی‌شده",
    "amended": "اصلاح‌شده",
    "expired": "منقضی",
}
_EMPTY_VALUES = {"", "-", "none", "null", "nan"}
_DIGIT_MAP = {ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}
_DIGIT_MAP.update({ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")})
_TO_PERSIAN_DIGITS = {ord(str(i)): "۰۱۲۳۴۵۶۷۸۹"[i] for i in range(10)}
_DATE_RE = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")


def _clean(value: Any) -> str:
    text = "" if value is None else str(value).strip()
    return "" if text.lower() in _EMPTY_VALUES else text


def status_label(value: Any) -> str:
    text = _clean(value).lower()
    if not text:
        return ""
    return STATUS_LABELS.get(text, _clean(value))


def _status(source: Dict[str, Any]) -> str:
    status = _clean(source.get("status")).lower()
    if not status and source.get("is_current") is False:
        return "superseded"
    return status


def parse_date(value: Any) -> Optional[jdatetime.date]:
    """Parse a Jalali ``YYYY/MM/DD`` (or ``YYYY-MM-DD``) date.

    Gregorian years (``year >= 1700``) and malformed values return ``None``;
    no conversion is attempted.
    """
    text = _clean(value).translate(_DIGIT_MAP)
    match = _DATE_RE.match(text)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    if year >= 1700:
        return None
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    try:
        return jdatetime.date(year, month, day)
    except (TypeError, ValueError):
        return None


def is_expired(
    valid_until: Any,
    today: Optional[jdatetime.date] = None,
) -> Optional[bool]:
    """``True``/``False`` when a date is parseable, ``None`` when unknown."""
    parsed = parse_date(valid_until)
    if parsed is None:
        return None
    return parsed < (today or jdatetime.date.today())


def validity_state(
    source: Dict[str, Any],
    today: Optional[jdatetime.date] = None,
) -> str:
    """Return ``current``, ``stale``, ``expired`` or ``unknown``."""
    status = _status(source)
    expired = is_expired(source.get("valid_until"), today=today)
    if status and status != "current":
        return "stale"
    if expired is True:
        return "expired"
    if status == "current" or expired is False:
        return "current"
    return "unknown"


def warning_note(
    source: Dict[str, Any],
    today: Optional[jdatetime.date] = None,
) -> str:
    """Persian warning for a stale/expired source; empty when fine/unknown."""
    parts: List[str] = []
    status = _status(source)
    if status and status != "current":
        parts.append(
            "این منبع نسخه جاری نیست (وضعیت: {}).".format(status_label(status))
        )
    if is_expired(source.get("valid_until"), today=today) is True:
        parts.append(
            "اعتبار این منبع تا {} بوده و منقضی شده است.".format(
                _clean(source.get("valid_until"))
            )
        )
    return " ".join(parts)


def validity_fields(
    source: Dict[str, Any], *, to_persian_digits: bool = False
) -> List[str]:
    """Status/date lines for a source header (warning is returned separately)."""
    def fmt(value: Any) -> str:
        text = _clean(value)
        return text.translate(_TO_PERSIAN_DIGITS) if to_persian_digits else text

    lines: List[str] = []
    status = _status(source)
    if status:
        lines.append("وضعیت: {}".format(status_label(status)))
    amendment_date = _clean(source.get("amendment_date"))
    if amendment_date:
        lines.append("تاریخ اصلاحیه: {}".format(fmt(amendment_date)))
    effective_date = _clean(source.get("effective_date"))
    if effective_date:
        lines.append("تاریخ اجرا: {}".format(fmt(effective_date)))
    valid_until = _clean(source.get("valid_until"))
    if valid_until:
        lines.append("اعتبار تا: {}".format(fmt(valid_until)))
    parent_doc_id = _clean(source.get("parent_doc_id"))
    if parent_doc_id:
        lines.append("سند والد: {}".format(parent_doc_id))
    superseded_by = _clean(source.get("superseded_by"))
    if superseded_by:
        lines.append("جایگزین‌شده با: {}".format(fmt(superseded_by)))
    return lines


__all__ = [
    "STATUS_LABELS",
    "is_expired",
    "parse_date",
    "status_label",
    "validity_fields",
    "validity_state",
    "warning_note",
]
