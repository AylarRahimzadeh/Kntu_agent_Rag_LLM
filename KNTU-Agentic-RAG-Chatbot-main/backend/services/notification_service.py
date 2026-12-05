"""Role-aware notification feed for the top bar (roadmap 4.3).

Everything here is *derived* from records the system already stores: documents,
ingestion jobs, chat feedback/answers, the in-memory system-event ring buffer
and announcements. There is no notification table and nothing is invented; an
empty database yields an empty feed.

Read/unread state intentionally stays client-side (localStorage), so this
service is read-only and no migration is required.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from sqlalchemy import or_
from sqlalchemy.orm import Session

from models import Announcement, ChatMessage, ChatSession, Document, IngestionJob
from services import system_events

# A job is terminal once it reaches one of these states.
_FINISHED_JOB_STATES = ("INDEXED", "FAILED", "REJECTED", "CANCELLED")

_PER_SOURCE_LIMIT = 5
_ANNOUNCEMENT_LIMIT = 3
_ANSWER_LIMIT = 3
_SYSTEM_EVENT_LIMIT = 10

_JOB_LABELS = {
    "INDEXED": "با موفقیت پردازش شد",
    "FAILED": "ناموفق بود",
    "REJECTED": "رد شد",
    "CANCELLED": "لغو شد",
}

_DOCUMENT_LABELS = {
    "indexed": "با موفقیت ایندکس شد",
    "error": "با خطا مواجه شد",
    "pending": "در انتظار پردازش است",
}

_SEVERITY_BY_JOB = {
    "INDEXED": "success",
    "FAILED": "error",
    "REJECTED": "error",
    "CANCELLED": "info",
}

_SEVERITY_BY_DOCUMENT = {
    "indexed": "success",
    "error": "error",
    "pending": "warning",
}


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _parse_iso(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return _as_utc(parsed)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return _as_utc(value).isoformat() if value else None


def _item(
    *,
    item_id: str,
    kind: str,
    severity: str,
    title: str,
    ts: Optional[datetime],
    detail: Optional[str] = None,
    href: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "id": item_id,
        "kind": kind,
        "severity": severity,
        "title": title,
        "detail": detail,
        "ts": _iso(ts),
        "href": href,
    }


def _active_announcements(
    db: Session, audiences: tuple[str, ...], now: datetime
) -> List[Announcement]:
    return (
        db.query(Announcement)
        .filter(
            Announcement.is_active.is_(True),
            Announcement.is_archived.is_(False),
            Announcement.audience.in_(audiences),
            or_(Announcement.starts_at.is_(None), Announcement.starts_at <= now),
            or_(Announcement.ends_at.is_(None), Announcement.ends_at >= now),
        )
        .order_by(Announcement.display_order.asc(), Announcement.created_at.desc())
        .limit(_ANNOUNCEMENT_LIMIT)
        .all()
    )


def _announcement_items(
    db: Session, user: dict, now: datetime
) -> List[Dict[str, Any]]:
    is_admin = user.get("role") == "admin"
    audiences = ("all", "admins") if is_admin else ("all", "students")
    href = "/admin/announcements" if is_admin else "/dashboard"

    items = []
    for announcement in _active_announcements(db, audiences, now):
        severity = "warning" if announcement.priority == "high" else "info"
        content = (announcement.content or "").strip()
        detail = content[:90] + ("…" if len(content) > 90 else "")
        items.append(
            _item(
                item_id=f"announcement-{announcement.id}",
                kind="announcement",
                severity=severity,
                title=announcement.title,
                detail=announcement.badge_text or detail or "اطلاعیه",
                ts=announcement.created_at,
                href=href,
            )
        )
    return items


def _system_items(start: datetime) -> List[Dict[str, Any]]:
    items = []
    for event in system_events.list_events(_SYSTEM_EVENT_LIMIT):
        ts = _parse_iso(event.get("ts"))
        if not ts or ts < start:
            continue
        level = event.get("level")
        items.append(
            _item(
                item_id=f"system-{event.get('code')}-{event.get('ts')}",
                kind="system",
                severity="error" if level == "error" else "warning",
                title=event.get("message") or event.get("code") or "رخداد سامانه",
                detail=event.get("code"),
                ts=ts,
                href="/admin/settings?section=health",
            )
        )
    return items


def _document_items(db: Session, start: datetime) -> List[Dict[str, Any]]:
    documents = (
        db.query(Document)
        .filter(Document.uploaded_at >= start)
        .order_by(Document.uploaded_at.desc())
        .limit(_PER_SOURCE_LIMIT)
        .all()
    )
    items = []
    for document in documents:
        label = _DOCUMENT_LABELS.get(document.status, "به‌روزرسانی شد")
        items.append(
            _item(
                item_id=f"document-{document.id}",
                kind="document",
                severity=_SEVERITY_BY_DOCUMENT.get(document.status, "info"),
                title=f"سند «{document.original_name}» {label}",
                detail="بارگذاری سند",
                ts=document.uploaded_at,
                href=f"/admin/documents?search={quote(document.original_name or '')}",
            )
        )
    return items


def _job_items(db: Session, start: datetime) -> List[Dict[str, Any]]:
    jobs = (
        db.query(IngestionJob)
        .filter(
            IngestionJob.status.in_(_FINISHED_JOB_STATES),
            IngestionJob.updated_at >= start,
        )
        .order_by(IngestionJob.updated_at.desc())
        .limit(_PER_SOURCE_LIMIT)
        .all()
    )
    items = []
    for job in jobs:
        label = _JOB_LABELS.get(job.status, "به‌روزرسانی شد")
        items.append(
            _item(
                item_id=f"job-{job.id}",
                kind="job",
                severity=_SEVERITY_BY_JOB.get(job.status, "info"),
                title=f"پردازش «{job.original_filename}» {label}",
                detail=job.status,
                ts=job.updated_at or job.created_at,
                href=f"/officer/ingest/wizard/{job.id}",
            )
        )
    return items


def _feedback_items(db: Session, start: datetime) -> List[Dict[str, Any]]:
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.feedback == "down", ChatMessage.created_at >= start)
        .order_by(ChatMessage.created_at.desc())
        .limit(_PER_SOURCE_LIMIT)
        .all()
    )
    return [
        _item(
            item_id=f"feedback-{message.id}",
            kind="feedback",
            severity="warning",
            title="بازخورد منفی جدید به یک پاسخ",
            detail="ثبت بازخورد منفی در بخش گفتگو",
            ts=message.created_at,
            href="/admin#feedback-heading",
        )
        for message in messages
    ]


def _answer_items(
    db: Session, username: str, start: datetime
) -> List[Dict[str, Any]]:
    messages = (
        db.query(ChatMessage)
        .join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .filter(
            ChatSession.username == username,
            ChatSession.is_deleted.is_(False),
            ChatMessage.role == "assistant",
            ChatMessage.created_at >= start,
        )
        .order_by(ChatMessage.created_at.desc())
        .limit(_ANSWER_LIMIT * 3)
        .all()
    )

    items = []
    seen_sessions = set()
    for message in messages:
        if message.session_id in seen_sessions:
            continue
        seen_sessions.add(message.session_id)
        session_title = (message.session.title or "").strip() or "گفتگو"
        items.append(
            _item(
                item_id=f"answer-{message.id}",
                kind="answer",
                severity="info",
                title=f"پاسخ جدید در «{session_title}»",
                detail="پاسخ سامانه آماده است",
                ts=message.created_at,
                href=f"/chat/{message.session_id}",
            )
        )
        if len(items) >= _ANSWER_LIMIT:
            break
    return items


def get_notifications(
    db: Session, user: dict, *, limit: int = 12, days: int = 7
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    items: List[Dict[str, Any]] = []

    if user.get("role") == "admin":
        items.extend(_system_items(start))
        items.extend(_job_items(db, start))
        items.extend(_document_items(db, start))
        items.extend(_feedback_items(db, start))
    else:
        items.extend(_answer_items(db, user.get("username", ""), start))

    items.extend(_announcement_items(db, user, now))

    items.sort(
        key=lambda item: _parse_iso(item.get("ts"))
        or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return {"items": items[:limit], "generated_at": now}
