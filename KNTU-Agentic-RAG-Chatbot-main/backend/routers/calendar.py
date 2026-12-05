"""Management calendar API.

Prefix: ``/api/admin/calendar`` (officers only)

    GET    /                  month payload: events + the caller's own notes
    POST   /events            create an event (shared with every admin)
    PATCH  /events/{id}       edit an event
    DELETE /events/{id}       delete an event
    GET    /notes?date=...    the caller's private note for one day
    PUT    /notes?date=...    upsert that note

Read-only look-ahead for signed-in users (student dashboard):

Prefix: ``/api/calendar``

    GET    /upcoming?days=30  shared events between today and ``days`` ahead

Admin endpoints are scoped by the ``X-Demo-User`` header (demo auth shim) and
require the ``admin`` role. ``/calendar/upcoming`` only exposes shared events
(never an officer's private notes), so students see their deadlines without
gaining any management capability.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from schemas import (
    CalendarEventCreate,
    CalendarEventOut,
    CalendarEventUpdate,
    DailyNoteIn,
    DailyNoteOut,
)
from services import auth_service, calendar_service

router = APIRouter(prefix="/admin/calendar", tags=["calendar"])
public_router = APIRouter(prefix="/calendar", tags=["calendar"])


def _require_admin(x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User")):
    user = auth_service.get_user_from_header(x_demo_user)
    if not user or user["role"] != "admin":
        raise HTTPException(status_code=403, detail="دسترسی فقط برای مسئول آموزش")
    return user


def _require_user(x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User")):
    user = auth_service.get_user_from_header(x_demo_user)
    if not user:
        raise HTTPException(status_code=401, detail="ورود لازم است")
    return user


def _bad_request(exc: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


@public_router.get("/upcoming")
def upcoming_events(
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=6, ge=1, le=50),
    _: dict = Depends(_require_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Read-only deadlines for every signed-in user (student dashboard).

    Only the shared institutional events are returned — never an officer's
    private notes — and the response starts at today so past dates never
    surface. Any authenticated role may call it.
    """
    today = date.today()
    end = today + timedelta(days=days)
    events = calendar_service.list_events_for_range(
        db, today.isoformat(), end.isoformat()
    )
    return {
        "start": today.isoformat(),
        "end": end.isoformat(),
        "events": [CalendarEventOut.model_validate(e).model_dump() for e in events[:limit]],
    }


@router.get("")
def get_month(
    month: Optional[str] = Query(default=None, description="YYYY-MM (Gregorian)"),
    start: Optional[str] = Query(default=None, description="YYYY-MM-DD (inclusive)"),
    end: Optional[str] = Query(default=None, description="YYYY-MM-DD (inclusive)"),
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Month payload for the calendar page.

    Pass either ``month`` (Gregorian month) or an explicit ``start``/``end``
    range. The UI sends a range because a Jalali month spans two Gregorian
    months; ``month`` is kept for scripts and older clients.
    """
    try:
        if start and end:
            events = calendar_service.list_events_for_range(db, start, end)
            notes = calendar_service.list_notes_for_range(db, user["username"], start, end)
            label = f"{start}..{end}"
        elif month:
            events = calendar_service.list_events_for_month(db, month)
            notes = calendar_service.list_notes_for_month(db, user["username"], month)
            label = month
        else:
            raise calendar_service.CalendarValidationError(
                "month یا بازه start/end الزامی است"
            )
    except calendar_service.CalendarValidationError as exc:
        raise _bad_request(exc)

    return {
        "month": label,
        "events": [CalendarEventOut.model_validate(e).model_dump() for e in events],
        "notes": [DailyNoteOut.model_validate(n).model_dump() for n in notes],
    }


@router.post("/events", response_model=CalendarEventOut, status_code=201)
def create_event(
    body: CalendarEventCreate,
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    try:
        return calendar_service.create_event(db, user["username"], body)
    except calendar_service.CalendarValidationError as exc:
        raise _bad_request(exc)


@router.patch("/events/{event_id}", response_model=CalendarEventOut)
def update_event(
    event_id: int,
    body: CalendarEventUpdate,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    event = calendar_service.get_event(db, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="رویداد یافت نشد")
    try:
        return calendar_service.update_event(db, event, body)
    except calendar_service.CalendarValidationError as exc:
        raise _bad_request(exc)


@router.delete("/events/{event_id}", status_code=204)
def delete_event(
    event_id: int,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    event = calendar_service.get_event(db, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="رویداد یافت نشد")
    calendar_service.delete_event(db, event)
    return None


@router.get("/notes", response_model=Optional[DailyNoteOut])
def get_note(
    date: str = Query(..., description="YYYY-MM-DD"),
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    try:
        return calendar_service.get_note(db, user["username"], date)
    except calendar_service.CalendarValidationError as exc:
        raise _bad_request(exc)


@router.put("/notes", response_model=DailyNoteOut)
def put_note(
    body: DailyNoteIn,
    date: str = Query(..., description="YYYY-MM-DD"),
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    try:
        return calendar_service.set_note(db, user["username"], date, body.content)
    except calendar_service.CalendarValidationError as exc:
        raise _bad_request(exc)
