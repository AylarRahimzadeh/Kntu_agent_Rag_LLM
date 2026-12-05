"""
Analytics Service — computes admin dashboard metrics from the live DB,
falling back to plausible demo series when the database is still sparse
(so the charts look populated during a defense demo before real traffic).

Roadmap 1.3: the dashboard can now be viewed over 7/30/90 days. Each metric
reports its value in the selected window, the same-length window before it
(for the ↑/↓ trend chips) and a per-bucket series (for sparklines). Buckets are
daily for a week, 3-day for a month and weekly for a quarter, so a chart never
turns into a wall of unreadable labels.

Fallback series are still used when the database has *no* activity at all, but
they are marked in ``sample_fields`` so the UI can label them «نمونه» instead
of presenting invented numbers as real (roadmap §4).
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import ChatMessage, ChatSession, ChatTurn, Document
from services import users_service

# Accepted dashboard windows (days). Anything else is rejected by the router.
RANGE_CHOICES = (7, 30, 90)

_PERSIAN_WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یک‌شنبه"]

# Demo fallbacks used only when the DB has no real activity yet.
_DEMO_QUESTIONS_OVER_TIME = [12, 19, 9, 23, 17, 28, 21]
_DEMO_TOP_QUESTIONS = [
    ("حداقل واحد لازم برای فارغ‌التحصیلی چقدر است؟", 34),
    ("شرایط مرخصی تحصیلی چیست؟", 27),
    ("دانشجوی مشروط چه محدودیت‌هایی دارد؟", 21),
    ("نحوه حذف اضطراری درس چگونه است؟", 18),
    ("مقررات انتقال و مهمانی چیست؟", 14),
]


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------


def _norm(days: int) -> int:
    """Clamp to a supported window instead of failing on odd internal calls."""
    return days if days in RANGE_CHOICES else 7


def _start_of_day(value: datetime) -> datetime:
    return value.replace(hour=0, minute=0, second=0, microsecond=0)


def _bucket_size(days: int) -> int:
    if days <= 7:
        return 1
    if days <= 30:
        return 3
    return 7


def _bucket_plan(days: int, now: datetime) -> List[Tuple[datetime, datetime]]:
    """[(start, end)] buckets covering exactly the selected window.

    The final bucket is shortened when ``days`` is not divisible by the bucket
    size (90 days → 12 full weeks + 6 days), so no bucket reaches into the
    future and no day is counted twice.
    """
    size = _bucket_size(days)
    count = math.ceil(days / size)
    end_of_window = _start_of_day(now) + timedelta(days=1)
    start_of_window = end_of_window - timedelta(days=days)
    buckets: List[Tuple[datetime, datetime]] = []
    for index in range(count):
        start = start_of_window + timedelta(days=index * size)
        end = min(start + timedelta(days=size), end_of_window)
        buckets.append((start, end))
    return buckets


def _weekday_label(dt: datetime) -> str:
    return _PERSIAN_WEEKDAYS[dt.weekday()]


def _count(
    db: Session,
    model,
    timestamp_column,
    start: datetime,
    end: datetime,
    *filters,
) -> int:
    return (
        db.query(model)
        .filter(timestamp_column >= start, timestamp_column < end, *filters)
        .count()
    )


def _metric_counts(
    db: Session,
    start: datetime,
    end: datetime,
) -> Dict[str, int]:
    """Every flow metric used by the KPI cards for one window."""
    return {
        "questions": _count(
            db, ChatMessage, ChatMessage.created_at, start, end, ChatMessage.role == "user"
        ),
        "sessions": _count(db, ChatSession, ChatSession.created_at, start, end),
        "documents": _count(db, Document, Document.uploaded_at, start, end),
        "active_users": (
            db.query(func.count(func.distinct(ChatSession.username)))
            .filter(ChatSession.created_at >= start, ChatSession.created_at < end)
            .scalar()
            or 0
        ),
        "negative_feedback": _count(
            db,
            ChatMessage,
            ChatMessage.created_at,
            start,
            end,
            ChatMessage.feedback == "down",
        ),
    }


def _trend(current: int, previous: int) -> Dict[str, Any]:
    change = None
    if previous:
        change = round((current - previous) / previous * 100, 1)
    return {"current": current, "previous": previous, "change_pct": change}


def _demo_series(length: int) -> List[int]:
    if length == len(_DEMO_QUESTIONS_OVER_TIME):
        return list(_DEMO_QUESTIONS_OVER_TIME)
    # Deterministic, believable shape for 10/13 bucket windows.
    return [9 + ((index * 7) % 17) for index in range(length)]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_analytics(db: Session, days: int = 7) -> Dict[str, Any]:
    days = _norm(days)
    now = datetime.now(timezone.utc)

    total_questions = db.query(ChatMessage).filter(ChatMessage.role == "user").count()
    total_sessions = db.query(ChatSession).count()
    total_documents = db.query(Document).count()
    indexed = db.query(Document).filter(Document.status == "indexed").count()
    pending = db.query(Document).filter(Document.status == "pending").count()
    error = db.query(Document).filter(Document.status == "error").count()

    positive = db.query(ChatMessage).filter(ChatMessage.feedback == "up").count()
    negative = db.query(ChatMessage).filter(ChatMessage.feedback == "down").count()

    active_users = db.query(ChatSession.username).distinct().count()
    if active_users == 0:
        active_users = sum(1 for u in users_service.all_users().values() if u.get("active"))

    avg_qps = round(total_questions / total_sessions, 1) if total_sessions else 0.0

    # ---- buckets: current + equally long previous window ----
    buckets = _bucket_plan(days, now)
    window_start = buckets[0][0]
    window_end = buckets[-1][1]
    previous_start = window_start - timedelta(days=days)
    previous_end = window_start

    current_counts = _metric_counts(db, window_start, window_end)
    previous_counts = _metric_counts(db, previous_start, previous_end)

    sparklines: Dict[str, List[int]] = {
        "questions": [],
        "sessions": [],
        "documents": [],
        "active_users": [],
    }
    for start, end in buckets:
        bucket_counts = _metric_counts(db, start, end)
        for key in sparklines:
            sparklines[key].append(bucket_counts[key])

    sample_fields: List[str] = []

    # ---- questions over the selected window ----
    per_bucket = sparklines["questions"]
    sample_questions = total_questions == 0
    if sample_questions:
        per_bucket = _demo_series(len(buckets))
        sample_fields.append("questions_over_time")

    show_weekdays = len(buckets) <= 7
    questions_over_time = [
        {
            "label": _weekday_label(start) if show_weekdays else "",
            "value": value,
            "date": start.date().isoformat(),
        }
        for (start, _end), value in zip(buckets, per_bucket)
    ]

    # ---- documents by status ----
    documents_by_status = [
        {"label": "ایندکس‌شده", "value": indexed},
        {"label": "در انتظار", "value": pending},
        {"label": "خطا", "value": error},
    ]

    # ---- top questions: current window + comparison with the previous one ----
    current_rows = (
        db.query(ChatMessage.content, func.count(ChatMessage.id))
        .filter(
            ChatMessage.role == "user",
            ChatMessage.created_at >= window_start,
            ChatMessage.created_at < window_end,
        )
        .group_by(ChatMessage.content)
        .order_by(func.count(ChatMessage.id).desc())
        .limit(5)
        .all()
    )
    previous_map = dict(
        db.query(ChatMessage.content, func.count(ChatMessage.id))
        .filter(
            ChatMessage.role == "user",
            ChatMessage.created_at >= previous_start,
            ChatMessage.created_at < previous_end,
        )
        .group_by(ChatMessage.content)
        .all()
    )
    if current_rows:
        top_questions = [
            {
                "question": question,
                "count": count,
                "previous_count": int(previous_map.get(question, 0)),
            }
            for question, count in current_rows
        ]
    elif total_questions == 0:
        top_questions = [
            {"question": question, "count": count, "previous_count": None}
            for question, count in _DEMO_TOP_QUESTIONS
        ]
        sample_fields.append("top_questions")
    else:
        # Real activity exists, just none in this window — show the honest
        # empty state instead of demo questions.
        top_questions = []

    # ---- agent mode usage ----
    # Phase 3: only complete turns count as answered. Partial/cancelled/failed/
    # unknown turns must not inflate the "answered" mix.
    complete_turn_ids = select(ChatTurn.id).where(ChatTurn.status == "complete")
    rag_count = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.role == "assistant",
            ChatMessage.agent_mode == "rag",
            ChatMessage.content != "",
            ChatMessage.turn_id.in_(complete_turn_ids),
        )
        .count()
    )
    multi_count = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.role == "assistant",
            ChatMessage.agent_mode == "multi",
            ChatMessage.content != "",
            ChatMessage.turn_id.in_(complete_turn_ids),
        )
        .count()
    )
    if rag_count == 0 and multi_count == 0:
        rag_count, multi_count = 68, 32
        sample_fields.append("agent_mode_usage")
    agent_mode_usage = [
        {"label": "RAG ساده", "value": rag_count},
        {"label": "چند-عاملی", "value": multi_count},
    ]

    return {
        "range_days": days,
        "range_counts": current_counts,
        "previous_counts": previous_counts,
        "trends": {
            key: _trend(current_counts[key], previous_counts[key])
            for key in ("questions", "sessions", "documents", "active_users")
        },
        "sparklines": sparklines,
        "sample_fields": sample_fields,
        "total_questions": total_questions,
        "total_sessions": total_sessions,
        "total_documents": total_documents,
        "indexed_documents": indexed,
        "pending_documents": pending,
        "active_users": active_users,
        "avg_questions_per_session": avg_qps,
        "positive_feedback": positive,
        "negative_feedback": negative,
        "questions_over_time": questions_over_time,
        "documents_by_status": documents_by_status,
        "top_questions": top_questions,
        "agent_mode_usage": agent_mode_usage,
    }
