"""Admin audit log (roadmap 4.4).

Read-only projection over the existing ``document_index_events`` table and the
owning ``documents`` row. No new table, no migration and no schema change: the
events are already written by ``document_service.log_index_event`` (upload,
publish, reindex, metadata, status) and by the ingestion wizard's publish step.

The join is an outer join on purpose: an audit row must not disappear merely
because its document was removed. Such a row is shown without a link.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import Document, DocumentIndexEvent
from services import document_service


def _filtered(
    query,
    *,
    actor: Optional[str] = None,
    action: Optional[str] = None,
    status: Optional[str] = None,
    days: Optional[int] = None,
):
    if actor:
        query = query.filter(DocumentIndexEvent.actor.ilike(f"%{actor.strip()}%"))
    if action:
        query = query.filter(DocumentIndexEvent.action == action)
    if status:
        query = query.filter(DocumentIndexEvent.status == status)
    if days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        query = query.filter(DocumentIndexEvent.created_at >= cutoff)
    return query


def _facets(db: Session) -> dict:
    """Filter choices derived from real rows (never a hard-coded fake list)."""
    actors = [
        row[0]
        for row in db.query(DocumentIndexEvent.actor)
        .filter(DocumentIndexEvent.actor.isnot(None))
        .distinct()
        .order_by(DocumentIndexEvent.actor.asc())
        .all()
        if row[0]
    ]
    actions = [
        row[0]
        for row in db.query(DocumentIndexEvent.action)
        .distinct()
        .order_by(DocumentIndexEvent.action.asc())
        .all()
        if row[0]
    ]
    statuses = [
        row[0]
        for row in db.query(DocumentIndexEvent.status)
        .distinct()
        .order_by(DocumentIndexEvent.status.asc())
        .all()
        if row[0]
    ]
    return {
        "actors": actors,
        "actions": [
            {
                "value": value,
                "label": document_service.ACTION_LABELS.get(value, value),
            }
            for value in actions
        ],
        "statuses": statuses,
    }


def get_audit_log(
    db: Session,
    *,
    actor: Optional[str] = None,
    action: Optional[str] = None,
    status: Optional[str] = None,
    days: Optional[int] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """Newest-first page of real administrative events + filter facets."""
    base = db.query(DocumentIndexEvent, Document.original_name, Document.file_type).outerjoin(
        Document, Document.id == DocumentIndexEvent.document_id
    )
    base = _filtered(base, actor=actor, action=action, status=status, days=days)

    total = (
        _filtered(
            db.query(func.count(DocumentIndexEvent.id)),
            actor=actor,
            action=action,
            status=status,
            days=days,
        ).scalar()
        or 0
    )
    pages = max(1, math.ceil(total / page_size)) if total else 1
    current_page = min(max(1, page), pages)

    rows = (
        base.order_by(
            DocumentIndexEvent.created_at.desc(), DocumentIndexEvent.id.desc()
        )
        .offset((current_page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for event, document_name, document_type in rows:
        items.append(
            {
                "id": event.id,
                "document_id": event.document_id,
                "document_name": document_name,
                "document_type": document_type,
                "action": event.action,
                "action_label": document_service.ACTION_LABELS.get(
                    event.action, event.action
                ),
                "status": event.status,
                "detail": event.detail
                or document_service.ACTION_LABELS.get(event.action, event.action),
                "actor": event.actor,
                "created_at": event.created_at,
            }
        )

    return {
        "items": items,
        "total": int(total),
        "page": current_page,
        "page_size": page_size,
        "pages": pages,
        "facets": _facets(db),
    }
