"""
Operations snapshot for the admin dashboard (roadmap 1.3).

The dashboard is meant to be the admin's «center of work», not a static report.
This service collects the three things that page needs beyond analytics:

* **today's tasks** — pending/error documents, unconfirmed metadata cards,
  unfinished ingestion jobs and negative feedback inside the selected window;
* **recent activity** — a short, real timeline built from documents, ingestion
  jobs, chat sessions and system events (no invented entries);
* **engine health** — live reachability of the RAG engine, its collection and
  models, the last index/settings sync and the fallback-event counters.

Everything is read-only. The health probe is intentionally a single short
attempt (no retries) so an offline engine cannot block the dashboard for the
full retry window used by the chat path.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from config import SETTINGS_FILE
from models import ChatMessage, ChatSession, Document, IngestionJob
from services import rag_remote, settings_service, system_events

# A job is "unfinished" until it reaches one of these terminal states.
_FINISHED_JOB_STATES = ("INDEXED", "FAILED", "REJECTED", "CANCELLED")

_ACTIVITY_LIMIT = 8


def _as_utc(value: datetime) -> datetime:
    """SQLite may hand back naive datetimes; normalise before comparing."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return _as_utc(value).isoformat() if value else None


def _parse_iso(value: Any) -> datetime:
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    return _as_utc(parsed)


# ---------------------------------------------------------------------------
# Tasks + activity
# ---------------------------------------------------------------------------


def get_operations(db: Session, days: int = 7) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    start = (now - timedelta(days=days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    tasks = {
        "pending_documents": (
            db.query(Document).filter(Document.status == "pending").count()
        ),
        "error_documents": db.query(Document).filter(Document.status == "error").count(),
        "unconfirmed_documents": (
            db.query(Document)
            .filter(Document.metadata_confirmed == False)  # noqa: E712
            .count()
        ),
        "unfinished_jobs": (
            db.query(IngestionJob)
            .filter(IngestionJob.status.notin_(_FINISHED_JOB_STATES))
            .count()
        ),
        "negative_feedback": (
            db.query(ChatMessage)
            .filter(
                ChatMessage.feedback == "down",
                ChatMessage.created_at >= start,
            )
            .count()
        ),
    }

    return {
        "days": days,
        "generated_at": now,
        "tasks": tasks,
        "activity": _recent_activity(db),
    }


def _recent_activity(db: Session) -> List[Dict[str, Any]]:
    """Merge the newest real events into one chronological timeline.

    Each source is capped (not only the merged list) so a burst of ingestion
    jobs cannot push every document/chat event off the short timeline.
    """
    items: List[Dict[str, Any]] = []
    per_kind = max(3, _ACTIVITY_LIMIT // 2)

    documents = (
        db.query(Document)
        .order_by(Document.uploaded_at.desc())
        .limit(per_kind)
        .all()
    )
    for doc in documents:
        items.append(
            {
                "id": f"document-{doc.id}",
                "kind": "document",
                "title": doc.original_name,
                "detail": "بارگذاری سند",
                "actor": doc.uploaded_by,
                "status": doc.status,
                "ts": _iso(doc.uploaded_at),
            }
        )

    jobs = (
        db.query(IngestionJob)
        .order_by(IngestionJob.updated_at.desc())
        .limit(per_kind)
        .all()
    )
    for job in jobs:
        items.append(
            {
                "id": f"job-{job.id}",
                "kind": "job",
                "title": job.original_filename,
                "detail": "فرایند آیین‌نامه",
                "actor": job.created_by,
                "status": job.status,
                "ts": _iso(job.updated_at or job.created_at),
            }
        )

    sessions = (
        db.query(ChatSession)
        .order_by(ChatSession.created_at.desc())
        .limit(per_kind)
        .all()
    )
    for session in sessions:
        items.append(
            {
                "id": f"session-{session.id}",
                "kind": "session",
                "title": session.title or "گفتگوی بدون عنوان",
                "detail": "گفتگوی جدید",
                "actor": session.username,
                "status": None,
                "ts": _iso(session.created_at),
            }
        )

    for event in system_events.list_events(per_kind):
        items.append(
            {
                "id": f"event-{event.get('ts')}-{event.get('code')}",
                "kind": "event",
                "title": event.get("message") or event.get("code"),
                "detail": event.get("code"),
                "actor": None,
                "status": event.get("level"),
                "ts": event.get("ts"),
            }
        )

    items.sort(key=lambda item: _parse_iso(item.get("ts")), reverse=True)
    return items[:_ACTIVITY_LIMIT]


# ---------------------------------------------------------------------------
# Engine health
# ---------------------------------------------------------------------------


def get_engine_health(db: Session) -> Dict[str, Any]:
    configured = rag_remote.is_enabled()
    snapshot: Optional[Dict[str, Any]] = None

    if configured:
        try:
            # Single short attempt: a dead tunnel must not stall the dashboard.
            snapshot = rag_remote.probe_health(timeout=3.0)
        except rag_remote.RemoteUnavailable:
            snapshot = None

    reachable = snapshot is not None
    last_indexed = (
        db.query(func.max(Document.uploaded_at))
        .filter(Document.status == "indexed")
        .scalar()
    )

    settings_updated_at = None
    try:
        if SETTINGS_FILE.exists():
            settings_updated_at = datetime.fromtimestamp(
                SETTINGS_FILE.stat().st_mtime, tz=timezone.utc
            )
    except OSError:
        settings_updated_at = None

    events = system_events.list_events(100)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    recent_events = [event for event in events if _parse_iso(event.get("ts")) >= cutoff]

    return {
        "configured": configured,
        "reachable": reachable,
        "mode": "live" if reachable else "mock",
        "agentic_v2_enabled": bool(
            settings_service.load_settings().get("agentic_v2_enabled", True)
        ),
        "reindex_pending": settings_service.is_reindex_pending(),
        "collection": (snapshot or {}).get("collection"),
        "indexed_chunks": (snapshot or {}).get("indexed_chunks"),
        "embedding_model": (snapshot or {}).get("embedding_model"),
        "reranker_model": (snapshot or {}).get("reranker_model"),
        "boot_id": (snapshot or {}).get("boot_id"),
        "last_indexed_at": _iso(last_indexed),
        "settings_updated_at": _iso(settings_updated_at),
        "fallback_events": {
            "count_24h": len(recent_events),
            "count_total": len(events),
            "last": events[0] if events else None,
        },
    }
