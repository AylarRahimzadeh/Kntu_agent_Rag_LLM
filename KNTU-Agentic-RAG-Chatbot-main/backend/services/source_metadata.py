# -*- coding: utf-8 -*-
"""Source status/validity helpers for the live prompts (PE-T22).

The retrieval engine carries regulation metadata such as ``status``,
``effective_date``, ``valid_until`` and ``superseded_by``. This module turns
that metadata into compact prompt-header lines and a human warning when a
source is not current or has expired.

Dates may be Gregorian (``YYYY-MM-DD``) or Jalali (``YYYY/MM/DD``); both are
normalised for comparison against today. Parsing is best-effort: an unknown
format never breaks a chat turn.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

STATUS_LABELS = {
    "current": "جاری",
    "superseded": "منسوخ",
    "archived": "بایگانی‌شده",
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


def _jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    """Convert a Jalali date to Gregorian using the standard 33-year cycle."""
    jy += 1595
    days = -355668 + (365 * jy) + ((jy // 33) * 8) + (((jy % 33) + 3) // 4) + jd
    if jm < 7:
        days += (jm - 1) * 31
    else:
        days += ((jm - 7) * 30) + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = gy % 4 == 0 and (gy % 100 != 0 or gy % 400 == 0)
    month_days = [
        0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31,
    ]
    gm = 1
    while gm <= 12 and gd > month_days[gm]:
        gd -= month_days[gm]
        gm += 1
    return date(gy, gm, gd)


def parse_date(value: Any) -> Optional[date]:
    """Parse Gregorian/Jalali ``YYYY-MM-DD`` or ``YYYY/MM/DD``; else ``None``."""
    text = _clean(value).translate(_DIGIT_MAP)
    match = _DATE_RE.match(text)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    try:
        if year < 1700:
            return _jalali_to_gregorian(year, month, day)
        return date(year, month, day)
    except (TypeError, ValueError):
        return None


def is_expired(valid_until: Any, today: Optional[date] = None) -> Optional[bool]:
    """``True``/``False`` when a date is parseable, ``None`` when unknown."""
    parsed = parse_date(valid_until)
    if parsed is None:
        return None
    return parsed < (today or date.today())


def validity_state(source: Dict[str, Any], today: Optional[date] = None) -> str:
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


def warning_note(source: Dict[str, Any], today: Optional[date] = None) -> str:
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
    effective_date = _clean(source.get("effective_date"))
    if effective_date:
        lines.append("تاریخ اجرا: {}".format(fmt(effective_date)))
    valid_until = _clean(source.get("valid_until"))
    if valid_until:
        lines.append("اعتبار تا: {}".format(fmt(valid_until)))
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
