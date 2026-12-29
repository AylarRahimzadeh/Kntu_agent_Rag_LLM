from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    filename: Mapped[str] = mapped_column(String(256))        # UUID-based stored name
    original_name: Mapped[str] = mapped_column(String(512))   # original upload name
    file_type: Mapped[str] = mapped_column(String(16))        # "markdown" | "pdf"
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    uploaded_by: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    # Content-hash id returned by the remote engine when this doc is indexed.
    # Used to delete / re-index the doc on the remote. NULL when the engine is
    # offline or the file type is not ingestible (only .md is indexed).
    remote_doc_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Regulation identity/validity metadata. The canonical copy is the YAML
    # front-matter inside the stored .md file (the RAG engine reads it); these
    # columns mirror it for the admin UI, filtering and backfill jobs.
    regulation_title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    regulation_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True, index=True)
    regulation_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    approval_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    issued_by: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    metadata_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    @property
    def metadata_complete(self) -> bool:
        """True when the identity card has every field the UI asks for."""
        return bool(
            self.metadata_confirmed
            and self.regulation_title
            and self.regulation_year
            and self.approval_date
            and self.issued_by
        )


class DocumentIndexEvent(Base):
    """Append-only log of upload / re-index / metadata actions.

    The documents page shows this as the «تاریخچهٔ ایندکس» timeline. Rows are
    kept when a document is edited and removed together with the document.
    """

    __tablename__ = "document_index_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id"), index=True
    )
    action: Mapped[str] = mapped_column(String(32))   # upload | reprocess | reindex | metadata | status | publish
    status: Mapped[str] = mapped_column(String(32))   # indexed | pending | error
    detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    actor: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    # Phase 2: which reindex job produced this event (NULL for legacy/manual events).
    job_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ReindexJob(Base):
    """One full re-index run (Phase 2).

    Only one row may be ``RUNNING`` at a time. SQLite enforces this with a
    partial unique index (``WHERE status='RUNNING'``), which is process-agnostic
    and therefore works across multiple app workers/processes.
    """

    __tablename__ = "reindex_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="RUNNING", index=True)
    actor: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    total: Mapped[int] = mapped_column(Integer, default=0)
    processed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index(
            "ux_reindex_jobs_running",
            "status",
            unique=True,
            sqlite_where=text("status = 'RUNNING'"),
            postgresql_where=text("status = 'RUNNING'"),
        ),
    )


class ReindexItem(Base):
    """Per-document state inside a re-index job (Phase 2)."""

    __tablename__ = "reindex_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reindex_jobs.id"), index=True
    )
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), default="PENDING", index=True)
    remote_doc_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        UniqueConstraint("job_id", "document_id", name="ux_reindex_items_job_doc"),
    )


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(128), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    title: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    # Memory Architecture: Rolling summary of older turns in this session
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Memory Architecture: Current active topic (e.g. "conditional_status", "unit_selection")
    active_topic: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    # Soft-delete: when a student "deletes" a chat, we hide it from their view but
    # keep the underlying messages so admin analytics (usage trends, feedback,
    # top questions, agent-mode mix) stay accurate. Hard delete is reserved for
    # admin-side data hygiene if ever needed.
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    messages: Mapped[List["ChatMessage"]] = relationship(
        "ChatMessage", back_populates="session", cascade="all, delete-orphan"
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("chat_sessions.id"), index=True)
    role: Mapped[str] = mapped_column(String(16))   # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    sources: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    agent_mode: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)   # "rag" | "multi"
    feedback: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)      # "up" | "down" | None
    # Phase 7.4: True when this turn was served by the keyword mock fallback.
    # Added additively — ensure_schema() backfills existing rows with False.
    mock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Token accounting for this assistant turn (estimated unless the provider
    # returned a usage block). NULL on legacy/mock rows.
    prompt_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    token_model: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    token_estimated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Prompt identity (PE-T13): which versioned prompt produced this answer.
    # Nullable for legacy rows and keyword-mock turns; ensure_schema() adds the
    # columns additively, so no data migration is required.
    prompt_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    prompt_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    # Phase 3: the generation turn this assistant message belongs to. NULL for
    # legacy rows until the backfill runs (and harmless afterwards).
    turn_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    # Deterministic form-attachment layer: JSON lists persisted alongside the
    # message so reloaded history keeps the same download/offer cards.
    attachments: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    form_offers: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    session: Mapped["ChatSession"] = relationship("ChatSession", back_populates="messages")


class ChatTurn(Base):
    """One generation attempt for a user message (Phase 3).

    status: pending → streaming → complete | partial | failed | cancelled.
    ``unknown`` is reserved for legacy assistant rows backfilled from history
    that had no generation metadata.
    """

    __tablename__ = "chat_turns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(Integer, index=True)
    user_message_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    attempt_no: Mapped[int] = mapped_column(Integer, default=1)
    retry_of_turn_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    model: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    prompt_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # PE-T20 structured policy telemetry. Additive/nullable so ensure_schema()
    # can add them to an existing SQLite/Postgres chat_turns table.
    policy_decision: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    policy_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    policy_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # PE-T24 truncation telemetry (nullable for legacy rows).
    truncated: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    finish_reason: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    # P1: sanitized retrieval diagnostics (JSON text, nullable for legacy rows).
    retrieval_meta: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_chat_turns_session_status", "session_id", "status"),
    )


class TokenUsageDaily(Base):
    """Shared daily quota counters (Phase 5, opt-in via TOKEN_QUOTA_BACKEND=db).

    Composite primary key ``(username, day)`` makes the reservation update a
    single atomic row operation, which is what allows >1 uvicorn worker to
    enforce one daily quota together. In-memory mode remains the default.
    """

    __tablename__ = "token_usage_daily"

    username: Mapped[str] = mapped_column(String(128), primary_key=True)
    day: Mapped[str] = mapped_column(String(10), primary_key=True, index=True)
    used_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reserved_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    created_by: Mapped[str] = mapped_column(String(128), index=True)
    original_filename: Mapped[str] = mapped_column(String(512))
    # Status flow: CREATED → CONVERTED → REVIEWING → APPROVED → INDEXING → INDEXED
    # Side states: FAILED, REJECTED, CANCELLED
    status: Mapped[str] = mapped_column(String(32), default="CREATED", index=True)
    current_step: Mapped[int] = mapped_column(Integer, default=1)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pdf_path: Mapped[str] = mapped_column(String(512))
    raw_md_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    approved_md_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    md_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    doc_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
    approved_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Regulation identity/validity metadata confirmed by the education officer
    # during step 2 (mirrored into approved.md front-matter at publish time).
    regulation_title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    regulation_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    regulation_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    approval_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    issued_by: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    metadata_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FrequentPrompt(Base):
    __tablename__ = "frequent_prompts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    prompt_text: Mapped[str] = mapped_column(Text)
    category: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class StudentFact(Base):
    __tablename__ = "student_facts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    key: Mapped[str] = mapped_column(String(64), index=True, nullable=False)        # e.g. "term", "entry_year", "major", "units_passed"
    value: Mapped[str] = mapped_column(String(256), nullable=False)               # e.g. "5", "1402", "مهندسی کامپیوتر"
    source: Mapped[str] = mapped_column(String(16), default="declared")            # "admin" | "declared" | "inferred"
    expires_term: Mapped[Optional[str]] = mapped_column(String(32), nullable=True) # e.g. "1403-2"
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class SavedAnswer(Base):
    __tablename__ = "saved_answers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    sources: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    doc_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True) # for stale-answer warning
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class CalendarEvent(Base):
    __tablename__ = "calendar_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # "add_drop" | "exam" | "other" | "holiday"
    event_type: Mapped[str] = mapped_column(String(32), default="add_drop", nullable=False)
    # "bachelor" | "master" | "phd" | "all"
    audience: Mapped[str] = mapped_column(String(32), default="all", nullable=False)
    start_date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    end_date: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class DailyNote(Base):
    __tablename__ = "daily_notes"
    __table_args__ = (
        UniqueConstraint("username", "note_date", name="uq_daily_note_user_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    note_date: Mapped[str] = mapped_column(String(10), index=True, nullable=False)  # YYYY-MM-DD
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Announcement(Base):
    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    badge_text: Mapped[Optional[str]] = mapped_column(String(64), nullable=True) # e.g. "فوری", "اطلاعیه"
    priority: Mapped[str] = mapped_column(String(16), default="medium")          # "high" | "medium" | "low"
    display_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    # Phase 2.5 — additive scheduling/targeting/archive fields. Existing rows
    # are backfilled by database.ensure_schema() with the defaults below.
    starts_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    audience: Mapped[str] = mapped_column(String(16), default="all", nullable=False)  # "all" | "students" | "admins"
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)




