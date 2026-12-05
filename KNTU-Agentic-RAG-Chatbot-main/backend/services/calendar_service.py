"""Management calendar service.

Two independent concerns live here:

1. **Shared events** — university-level dates such as the add/drop window for
   bachelor / master / PhD students.  Created by education officers, visible to
   every admin.  Dates are stored as ISO ``YYYY-MM-DD`` strings (Gregorian) so
   they sort and compare lexicographically; the UI renders them in Jalali.
2. **Personal daily notes** — private to each officer (``username`` + date is
   unique), so an officer's own reminders never leak to colleagues.
"""
from __future__ import annotations

import calendar
import re
from datetime import date
from typing import List, Optional, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from models import CalendarEvent, DailyNote
from schemas import CalendarEventCreate, CalendarEventUpdate

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")

EVENT_TYPES = {"add_drop", "exam", "other", "holiday"}
AUDIENCES = {"bachelor", "master", "phd", "all"}


class CalendarValidationError(ValueError):
    """Raised for malformed input; the router maps it to HTTP 422."""


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------

def _parse_date(value: str, field: str) -> date:
    if not value or not _DATE_RE.match(value):
        raise CalendarValidationError(f"{field} باید به شکل YYYY-MM-DD باشد")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise CalendarValidationError(f"{field} تاریخ معتبری نیست") from exc


def month_bounds(month: str) -> Tuple[date, date]:
    """Return the first and last day of ``YYYY-MM``."""
    if not month or not _MONTH_RE.match(month):
        raise CalendarValidationError("month باید به شکل YYYY-MM باشد")
    year, mon = (int(part) for part in month.split("-"))
    if not 1 <= mon <= 12:
        raise CalendarValidationError("month نامعتبر است")
    last = calendar.monthrange(year, mon)[1]
    return date(year, mon, 1), date(year, mon, last)


def _validate_event(payload: CalendarEventCreate) -> None:
    if not (payload.title or "").strip():
        raise CalendarValidationError("عنوان رویداد الزامی است")
    if payload.event_type not in EVENT_TYPES:
        raise CalendarValidationError("نوع رویداد نامعتبر است")
    if payload.audience not in AUDIENCES:
        raise CalendarValidationError("مقطع نامعتبر است")
    start = _parse_date(payload.start_date, "start_date")
    if payload.end_date:
        end = _parse_date(payload.end_date, "end_date")
        if end < start:
            raise CalendarValidationError("تاریخ پایان نمی‌تواند قبل از شروع باشد")


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

def list_events_for_month(db: Session, month: str) -> List[CalendarEvent]:
    """All events overlapping the given month (inclusive on both ends)."""
    first, last = month_bounds(month)
    return list_events_for_range(db, first.isoformat(), last.isoformat())


def list_events_for_range(db: Session, start: str, end: str) -> List[CalendarEvent]:
    """All events overlapping ``[start, end]`` (inclusive, ISO dates).

    The UI shows a **Jalali** month, which straddles two Gregorian months, so
    the calendar asks for an explicit range rather than a calendar month.
    """
    start_d = _parse_date(start, "start")
    end_d = _parse_date(end, "end")
    if end_d < start_d:
        raise CalendarValidationError("بازه تاریخ نامعتبر است")
    end_expr = func.coalesce(CalendarEvent.end_date, CalendarEvent.start_date)
    return (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.start_date <= end_d.isoformat(),
            end_expr >= start_d.isoformat(),
        )
        .order_by(CalendarEvent.start_date, CalendarEvent.title)
        .all()
    )


def get_event(db: Session, event_id: int) -> Optional[CalendarEvent]:
    return db.get(CalendarEvent, event_id)


def create_event(db: Session, actor: str, payload: CalendarEventCreate) -> CalendarEvent:
    _validate_event(payload)
    event = CalendarEvent(
        title=payload.title.strip(),
        description=(payload.description or "").strip() or None,
        event_type=payload.event_type,
        audience=payload.audience,
        start_date=payload.start_date,
        end_date=payload.end_date or None,
        created_by=actor,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def update_event(
    db: Session, event: CalendarEvent, payload: CalendarEventUpdate
) -> CalendarEvent:
    data = payload.model_dump(exclude_unset=True)
    merged = CalendarEventCreate(
        title=data.get("title", event.title),
        description=data.get("description", event.description),
        event_type=data.get("event_type", event.event_type),
        audience=data.get("audience", event.audience),
        start_date=data.get("start_date", event.start_date),
        end_date=data.get("end_date", event.end_date),
    )
    _validate_event(merged)

    event.title = merged.title.strip()
    event.description = (merged.description or "").strip() or None
    event.event_type = merged.event_type
    event.audience = merged.audience
    event.start_date = merged.start_date
    event.end_date = merged.end_date or None
    db.commit()
    db.refresh(event)
    return event


def delete_event(db: Session, event: CalendarEvent) -> None:
    db.delete(event)
    db.commit()


# ---------------------------------------------------------------------------
# Personal daily notes
# ---------------------------------------------------------------------------

def list_notes_for_month(db: Session, username: str, month: str) -> List[DailyNote]:
    first, last = month_bounds(month)
    return list_notes_for_range(db, username, first.isoformat(), last.isoformat())


def list_notes_for_range(
    db: Session, username: str, start: str, end: str
) -> List[DailyNote]:
    start_d = _parse_date(start, "start")
    end_d = _parse_date(end, "end")
    return (
        db.query(DailyNote)
        .filter(
            DailyNote.username == username,
            DailyNote.note_date >= start_d.isoformat(),
            DailyNote.note_date <= end_d.isoformat(),
        )
        .order_by(DailyNote.note_date)
        .all()
    )


def get_note(db: Session, username: str, note_date: str) -> Optional[DailyNote]:
    _parse_date(note_date, "date")
    return (
        db.query(DailyNote)
        .filter(DailyNote.username == username, DailyNote.note_date == note_date)
        .first()
    )


def set_note(db: Session, username: str, note_date: str, content: str) -> DailyNote:
    _parse_date(note_date, "date")
    note = (
        db.query(DailyNote)
        .filter(DailyNote.username == username, DailyNote.note_date == note_date)
        .first()
    )
    if note:
        note.content = content or ""
    else:
        note = DailyNote(username=username, note_date=note_date, content=content or "")
        db.add(note)
    db.commit()
    db.refresh(note)
    return note
