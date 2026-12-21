from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

import config

# ---------- Auth ----------


class LoginRequest(BaseModel):
    username: str
    password: str
    # Terms are enforced on the server as well as in the UI. The timestamp of
    # the accepted version is stored on the user record.
    accept_terms: bool = False
    # Remember-me is metadata for the client (30-day reminder window). The
    # frontend keeps the prefill locally; the server records the choice.
    remember_me: bool = False


class UserOut(BaseModel):
    username: str
    role: str
    name: str
    token: str
    email: Optional[str] = None
    id_code: Optional[str] = None
    faculty: Optional[str] = None
    admin_level: Optional[str] = None  # "super" | "faculty" | None (students)
    last_login_at: Optional[str] = None
    terms_accepted_at: Optional[str] = None
    remember_until: Optional[str] = None


class SelfProfileUpdate(BaseModel):
    name: Optional[str] = None
    # Administrative fields below are only honored when the caller is a
    # super-admin. For students and faculty admins the API silently ignores
    # them — the academic record is owned by the admin team, not the user.
    email: Optional[str] = None
    id_code: Optional[str] = None
    faculty: Optional[str] = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


# ---------- Documents ----------


class RegulationMetadataIn(BaseModel):
    regulation_title: Optional[str] = None
    regulation_key: Optional[str] = None
    regulation_year: Optional[int] = None
    approval_date: Optional[str] = None
    issued_by: Optional[str] = None
    is_current: Optional[bool] = True


class DocumentOut(BaseModel):
    id: int
    filename: str
    original_name: str
    file_type: str
    uploaded_at: datetime
    uploaded_by: str
    status: str
    size_bytes: int
    regulation_title: Optional[str] = None
    regulation_key: Optional[str] = None
    regulation_year: Optional[int] = None
    approval_date: Optional[str] = None
    issued_by: Optional[str] = None
    is_current: bool = True
    metadata_confirmed: bool = False
    metadata_complete: bool = False
    # OCR provenance (front-matter): pages recovered by a local fallback and a
    # coarse quality label ("mixed" when Gemini and OCR pages are combined).
    ocr_fallback_pages: List[int] = []
    ocr_quality: Optional[str] = None

    model_config = {"from_attributes": True}


class DocumentPageOut(BaseModel):
    items: List[DocumentOut]
    total: int
    page: int
    page_size: int
    pages: int


class DocumentStatsOut(BaseModel):
    total: int
    indexed: int
    pending: int
    error: int
    current: int
    metadata_complete: int
    years: List[int] = []
    types: List[str] = []


class DocumentChunkOut(BaseModel):
    id: str
    index: int
    heading: Optional[str] = None
    preview: str
    chars: int


class DocumentIndexEventOut(BaseModel):
    id: int
    action: str
    status: str
    detail: Optional[str] = None
    actor: Optional[str] = None
    created_at: datetime
    synthetic: bool = False

    model_config = {"from_attributes": True}


class DocumentDetailOut(BaseModel):
    document: DocumentOut
    preview: Optional[str] = None
    preview_kind: str = "markdown"  # markdown | unavailable
    content_chars: int = 0
    content_chunks: int = 0
    chunks: List[DocumentChunkOut] = []
    index_history: List[DocumentIndexEventOut] = []
    notes: List[str] = []
    ocr_fallback_pages: List[int] = []
    ocr_quality: Optional[str] = None


class DocumentStatusUpdate(BaseModel):
    status: str


class DocumentBulkDeleteRequest(BaseModel):
    ids: List[int]


class DocumentBulkReindexRequest(BaseModel):
    ids: List[int]


# ---------- Chat ----------


class Source(BaseModel):
    doc_name: str
    excerpt: str
    node_path: str
    score: Optional[float] = None  # similarity / rerank score (0..1)
    retriever: Optional[str] = None  # "dense" | "sparse" | "hybrid" | "rerank"
    chunk_id: Optional[str] = None  # engine chunk identity (dedup across searches)
    # Regulation identity/validity metadata (mirrors the chunk metadata).
    doc_id: Optional[str] = None
    regulation_title: Optional[str] = None
    regulation_key: Optional[str] = None
    regulation_year: Optional[int] = None
    approval_date: Optional[str] = None
    amendment_date: Optional[str] = None
    issued_by: Optional[str] = None
    is_current: Optional[bool] = None
    status: Optional[str] = None
    effective_date: Optional[str] = None
    valid_until: Optional[str] = None
    parent_doc_id: Optional[str] = None
    superseded_by: Optional[str] = None
    # Phase 3 metadata preserved for the form-attachment layer.
    doc_type: Optional[str] = None
    chunk_kind: Optional[str] = None


class FormVersionRef(BaseModel):
    """Another downloadable version of the same form (older/newer edition)."""

    doc_id: str
    title: str
    degree: Optional[str] = None
    available_degrees: List[str] = []
    file_ext: Optional[str] = None
    mime_type: Optional[str] = None
    filename: str
    download_url: str
    version_label: Optional[str] = None


class FormAttachment(BaseModel):
    """A form file attached to (or offered with) an assistant answer."""

    doc_id: str
    title: str
    degree: Optional[str] = None
    available_degrees: List[str] = []
    file_ext: Optional[str] = None
    mime_type: Optional[str] = None
    filename: str
    download_url: str
    version_label: Optional[str] = None
    other_versions: List[FormVersionRef] = []


class AgentStep(BaseModel):
    """A single step in the multi-agent trace (shown in the UI for agent_mode='multi')."""

    name: str
    detail: str


class ChatQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=config.CHAT_MAX_QUESTION_CHARS)
    session_id: Optional[int] = None
    agent_mode: Literal["rag", "multi"] = "rag"  # "rag" | "multi"
    # Phase 3: explicit retry link (a new turn pointing at the failed/stopped one).
    retry_of_turn_id: Optional[int] = None


class ChatQueryResponse(BaseModel):
    answer: str
    sources: List[Source]
    session_id: int
    agent_mode: str = "rag"
    agent_steps: Optional[List[AgentStep]] = None
    message_id: Optional[int] = None
    turn_id: Optional[int] = None
    status: Optional[str] = None
    mock: bool = False  # Phase 7.4: True when served by the keyword mock fallback
    # Prompt identity used for this answer (None for the keyword mock fallback).
    prompt_id: Optional[str] = None
    prompt_version: Optional[str] = None
    # PE-T20 structured policy telemetry (stored on ChatTurn).
    policy_decision: Optional[str] = None
    policy_confidence: Optional[float] = None
    policy_version: Optional[str] = None
    # PE-T24 generation truncation signal.
    truncated: bool = False
    finish_reason: Optional[str] = None
    citation_verification: Optional[dict] = None
    # Forms sent/offered by the deterministic form-attachment layer.
    attachments: List[FormAttachment] = []
    form_offers: List[FormAttachment] = []


class ChatMessageOut(BaseModel):
    id: int
    session_id: int
    role: str
    content: str
    created_at: datetime
    sources: Optional[List[Source]] = None
    agent_mode: Optional[str] = None
    feedback: Optional[str] = None
    mock: bool = False  # Phase 7.4: True when served by the keyword mock fallback
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    token_model: Optional[str] = None
    token_estimated: bool = True
    prompt_id: Optional[str] = None
    prompt_version: Optional[str] = None
    turn_id: Optional[int] = None
    turn_status: Optional[str] = None
    # PE-T24 truncation telemetry, joined from ChatTurn for history reload.
    truncated: Optional[bool] = None
    finish_reason: Optional[str] = None
    attachments: Optional[List[FormAttachment]] = None
    form_offers: Optional[List[FormAttachment]] = None

    model_config = {"from_attributes": True}


class ChatSessionOut(BaseModel):
    id: int
    username: str
    created_at: datetime
    title: Optional[str] = None

    model_config = {"from_attributes": True}


class SessionRename(BaseModel):
    title: str


class FeedbackIn(BaseModel):
    value: Optional[str] = None  # "up" | "down" | None (toggle off)


# ---------- Admin: RAG settings ----------


class RagSettings(BaseModel):
    chunking_strategy: str
    chunking_mode: str
    max_chunk_tokens: int
    min_chunk_tokens: int
    overlap_tokens: int
    retrieval_top_k: int
    rerank_enabled: bool
    rerank_top_k: int
    dense_weight: float
    sparse_weight: float
    reranker_model: str
    embedding_model: str
    agent_mode_default: str
    temperature: float
    max_tokens: int = 1024
    agentic_v2_enabled: bool = True
    evidence_sufficiency_enabled: bool = False


class AgenticModeIn(BaseModel):
    """Body of the instant Agentic-V2 toggle (defense-day live A/B switch)."""

    enabled: bool


# ---------- Admin: analytics ----------


class TimePoint(BaseModel):
    label: str
    value: int
    # ISO start date of the bucket — the frontend renders it in Jalali so the
    # backend stays locale-neutral (roadmap 1.3).
    date: Optional[str] = None


class TrendPoint(BaseModel):
    current: int
    previous: int
    change_pct: Optional[float] = None


class TopQuestion(BaseModel):
    question: str
    count: int
    # Same question's count in the previous equal-length window; None when the
    # list itself is a demo fallback (nothing real to compare against).
    previous_count: Optional[int] = None


class AnalyticsOut(BaseModel):
    range_days: int = 7
    range_counts: Dict[str, int] = {}
    previous_counts: Dict[str, int] = {}
    trends: Dict[str, TrendPoint] = {}
    sparklines: Dict[str, List[int]] = {}
    # Fields that currently display demo fallbacks (empty = everything is real).
    sample_fields: List[str] = []
    total_questions: int
    total_sessions: int
    total_documents: int
    indexed_documents: int
    pending_documents: int
    active_users: int
    avg_questions_per_session: float
    positive_feedback: int
    negative_feedback: int
    questions_over_time: List[TimePoint]
    documents_by_status: List[TimePoint]
    top_questions: List[TopQuestion]
    agent_mode_usage: List[TimePoint]


class AdminOperationsOut(BaseModel):
    days: int
    generated_at: datetime
    tasks: Dict[str, int]
    activity: List[Dict[str, Any]]


class EngineHealthOut(BaseModel):
    configured: bool
    reachable: bool
    mode: str
    agentic_v2_enabled: bool
    reindex_pending: bool
    collection: Optional[str] = None
    indexed_chunks: Optional[int] = None
    embedding_model: Optional[str] = None
    reranker_model: Optional[str] = None
    boot_id: Optional[str] = None
    last_indexed_at: Optional[datetime] = None
    settings_updated_at: Optional[datetime] = None
    fallback_events: Dict[str, Any] = {}


# ---------- Admin: users ----------


class AdminUserOut(BaseModel):
    username: str
    name: str
    role: str
    email: Optional[str] = None
    id_code: Optional[str] = None
    faculty: Optional[str] = None
    admin_level: Optional[str] = None
    active: bool = True
    joined: Optional[str] = None
    last_login_at: Optional[str] = None
    question_count: int = 0


class AdminUserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    id_code: Optional[str] = None
    faculty: Optional[str] = None
    active: Optional[bool] = None
    admin_level: Optional[str] = None  # only honored for role="admin"


class AdminUserCreate(BaseModel):
    username: str
    password: str
    role: str  # "student" | "admin"
    name: str
    email: Optional[str] = None
    id_code: Optional[str] = None
    faculty: Optional[str] = None
    admin_level: Optional[str] = None  # "super" | "faculty"


class AdminPasswordReset(BaseModel):
    new_password: str


# ---------- Frequent Prompts (FAQs) ----------


class FrequentPromptCreate(BaseModel):
    prompt_text: str
    category: Optional[str] = "عمومی"
    display_order: Optional[int] = 0
    is_active: Optional[bool] = True


class FrequentPromptUpdate(BaseModel):
    prompt_text: Optional[str] = None
    category: Optional[str] = None
    display_order: Optional[int] = None
    is_active: Optional[bool] = None


class FrequentPromptOut(BaseModel):
    id: int
    prompt_text: str
    category: Optional[str] = None
    display_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class FrequentPromptReorderItem(BaseModel):
    id: int
    display_order: int


class FrequentPromptReorderRequest(BaseModel):
    items: List[FrequentPromptReorderItem]


# ---------- Memory Architecture ----------


class StudentFactCreate(BaseModel):
    key: str
    value: str
    source: Optional[str] = "declared"  # "admin" | "declared" | "inferred"
    expires_term: Optional[str] = None


class StudentFactOut(BaseModel):
    id: int
    username: str
    key: str
    value: str
    source: str
    expires_term: Optional[str] = None
    updated_at: datetime

    model_config = {"from_attributes": True}


class SavedAnswerCreate(BaseModel):
    question: str
    answer: str
    sources: Optional[List[dict]] = None
    doc_version: Optional[str] = None


class SavedAnswerOut(BaseModel):
    id: int
    username: str
    question: str
    answer: str
    sources: Optional[List[dict]] = None
    doc_version: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------- Phase 3 — Admin Dataset Browser ----------


class DatasetPatch(BaseModel):
    """Legacy sidecar fields (year/approving_body/topic/status)."""

    year: Optional[str] = None
    approving_body: Optional[str] = None
    topic: Optional[str] = None
    status: Optional[str] = None


class DatasetMetadataPatch(BaseModel):
    """Supervisor-editable Jalali metadata written to manifest + JSONL.

    Dates must be Jalali ``YYYY/MM/DD`` (``YYYY-MM-DD`` is accepted only as a
    separator variant).  Missing values may be sent as ``-`` or ``null``.
    """

    status: Optional[str] = None
    approval_date: Optional[str] = None
    amendment_date: Optional[str] = None
    effective_date: Optional[str] = None
    valid_until: Optional[str] = None
    parent_doc_id: Optional[str] = None
    amends: Optional[str] = None
    supersedes: Optional[str] = None
    superseded_by: Optional[str] = None


# ---------- Announcements ----------


class AnnouncementCreate(BaseModel):
    title: str
    content: str
    badge_text: Optional[str] = "اطلاعیه"
    priority: Optional[str] = "medium"
    display_order: Optional[int] = 0
    is_active: Optional[bool] = True
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    audience: Literal["all", "students", "admins"] = "all"
    is_archived: bool = False


class AnnouncementUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    badge_text: Optional[str] = None
    priority: Optional[str] = None
    display_order: Optional[int] = None
    is_active: Optional[bool] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    audience: Optional[Literal["all", "students", "admins"]] = None
    is_archived: Optional[bool] = None


class AnnouncementOut(BaseModel):
    id: int
    title: str
    content: str
    badge_text: Optional[str] = None
    priority: str
    display_order: int
    is_active: bool
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    audience: Optional[str] = "all"
    is_archived: bool = False
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------- Notifications (roadmap 4.3) ----------


class NotificationItemOut(BaseModel):
    """One real notification derived from an existing record."""

    id: str
    kind: Literal["system", "document", "job", "feedback", "announcement", "answer"]
    severity: Literal["info", "success", "warning", "error"]
    title: str
    detail: Optional[str] = None
    ts: Optional[datetime] = None
    href: Optional[str] = None


class NotificationListOut(BaseModel):
    items: List[NotificationItemOut]
    generated_at: datetime


# ---------- Audit log (roadmap 4.4) ----------


class AuditLogActionOut(BaseModel):
    value: str
    label: str


class AuditLogFacetsOut(BaseModel):
    actors: List[str] = []
    actions: List[AuditLogActionOut] = []
    statuses: List[str] = []


class AuditLogItemOut(BaseModel):
    """One real row from ``document_index_events`` (no synthetic rows)."""

    id: int
    document_id: int
    document_name: Optional[str] = None
    document_type: Optional[str] = None
    action: str
    action_label: str
    status: str
    detail: Optional[str] = None
    actor: Optional[str] = None
    created_at: datetime


class AuditLogListOut(BaseModel):
    items: List[AuditLogItemOut]
    total: int
    page: int
    page_size: int
    pages: int
    facets: AuditLogFacetsOut


# ---------- Public landing ----------


class LandingStatsOut(BaseModel):
    """Aggregate-only counts for the public landing page (roadmap 1.4)."""

    regulations: int
    documents: int
    faqs: int
    generated_at: datetime


# ---------- Management calendar ----------


class CalendarEventCreate(BaseModel):
    title: str
    description: Optional[str] = None
    event_type: str = "add_drop"   # add_drop | exam | other | holiday
    audience: str = "all"          # bachelor | master | phd | all
    start_date: str                # YYYY-MM-DD (Gregorian)
    end_date: Optional[str] = None # YYYY-MM-DD (inclusive); None = single day


class CalendarEventUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    event_type: Optional[str] = None
    audience: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class CalendarEventOut(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    event_type: str
    audience: str
    start_date: str
    end_date: Optional[str] = None
    created_by: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DailyNoteIn(BaseModel):
    content: str = ""


class DailyNoteOut(BaseModel):
    note_date: str
    content: str
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
