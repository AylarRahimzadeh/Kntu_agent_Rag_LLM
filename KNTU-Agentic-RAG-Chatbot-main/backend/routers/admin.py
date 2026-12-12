"""
Admin Router — analytics, RAG settings, and user management.

Authorization tiers (admin_level):
    super   → site-wide manager. Can create/edit/disable any account,
              including other admins.
    faculty → faculty education officer. Can manage students only.
              Other admin accounts are read-only / off-limits.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models import ChatMessage, ChatSession
from schemas import (
    AdminPasswordReset,
    AdminOperationsOut,
    AdminUserCreate,
    AdminUserOut,
    AdminUserUpdate,
    AgenticModeIn,
    AnalyticsOut,
    AuditLogListOut,
    EngineHealthOut,
    FrequentPromptCreate,
    FrequentPromptOut,
    FrequentPromptReorderRequest,
    FrequentPromptUpdate,
    RagSettings,
    AnnouncementCreate,
    AnnouncementUpdate,
    AnnouncementOut,
)
from services import (
    analytics_service,
    audit_service,
    auth_service,
    chat_guard,
    observability,
    operations_service,
    prompt_service,
    rag_remote,
    settings_service,
    system_events,
    users_service,
    announcement_service,
)

router = APIRouter(prefix="/admin", tags=["admin"])

# Settings whose change invalidates the stored vectors (segmentation or the
# embedding space itself) → the documents need a full re-index.
_REINDEX_KEYS = (
    "embedding_model",
    "chunking_strategy", "chunking_mode",
    "max_chunk_tokens", "min_chunk_tokens", "overlap_tokens",
)


def _reindex_needed(prev: dict, saved: dict) -> bool:
    return any(prev.get(k) != saved.get(k) for k in _REINDEX_KEYS)


def _check_range(days: int) -> None:
    """Only the three windows exposed by the dashboard are accepted."""
    if days not in analytics_service.RANGE_CHOICES:
        raise HTTPException(
            status_code=422,
            detail="بازهٔ زمانی باید ۷، ۳۰ یا ۹۰ روز باشد",
        )


def _require_admin(x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User")):
    user = auth_service.get_user_from_header(x_demo_user)
    if not user or user["role"] != "admin":
        raise HTTPException(status_code=403, detail="دسترسی فقط برای مسئول آموزش")
    return user


def _require_super_admin(actor: dict = Depends(_require_admin)) -> dict:
    if actor.get("admin_level") != "super":
        raise HTTPException(
            status_code=403,
            detail="این عملیات فقط توسط مدیر کل سامانه قابل انجام است",
        )
    return actor


def _ensure_can_touch_target(actor: dict, target_username: str) -> dict:
    """Common authorization for routes that mutate a single target user."""
    target = users_service.get(target_username)
    if not target:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    if target["role"] == "admin" and actor.get("admin_level") != "super":
        raise HTTPException(
            status_code=403,
            detail="تغییر حساب مسئولان آموزش فقط توسط مدیر کل سامانه مجاز است",
        )
    return target


@router.get("/metrics")
def metrics(_: dict = Depends(_require_admin)):
    """In-process chat metrics: counters, stage latencies, tokens and queue."""
    return {
        "observability": observability.snapshot(),
        "chat_guard": chat_guard.stats(),
        # D3: the demo's most fragile hop is the ngrok tunnel, so its breaker
        # state is exposed next to the chat counters.
        "remote": {
            "enabled": rag_remote.is_enabled(),
            "circuit": rag_remote.breaker_state(),
        },
    }


@router.get("/analytics", response_model=AnalyticsOut)
def analytics(
    days: int = Query(default=7),
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """KPI + chart data for the dashboard's 7/30/90-day windows."""
    _check_range(days)
    return analytics_service.get_analytics(db, days)


@router.get("/operations", response_model=AdminOperationsOut)
def operations(
    days: int = Query(default=7),
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Today's tasks + a short real activity timeline (roadmap 1.3)."""
    _check_range(days)
    return operations_service.get_operations(db, days)


@router.get("/engine-health", response_model=EngineHealthOut)
def engine_health(
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Live engine reachability, active collection and recent fallback events."""
    return operations_service.get_engine_health(db)


@router.get("/settings", response_model=RagSettings)
def get_settings(_: dict = Depends(_require_super_admin)):
    return settings_service.load_settings()


@router.put("/settings", response_model=RagSettings)
def update_settings(body: RagSettings, _: dict = Depends(_require_super_admin)):
    prev = settings_service.load_settings()
    saved = settings_service.save_settings(body.model_dump())
    # Switching the embedding model (new, empty collection) OR changing how
    # documents are chunked invalidates the stored vectors — flag a pending
    # re-index until the admin rebuilds.
    if _reindex_needed(prev, saved):
        settings_service.set_reindex_pending(True)
    return saved


@router.post("/settings/reset", response_model=RagSettings)
def reset_settings(_: dict = Depends(_require_super_admin)):
    prev = settings_service.load_settings()
    defaults = settings_service.reset_settings()
    if _reindex_needed(prev, defaults):
        settings_service.set_reindex_pending(True)
    return defaults


@router.post("/agentic-mode")
def set_agentic_mode(body: AgenticModeIn, _: dict = Depends(_require_super_admin)):
    """Instant Agentic-V2 flip (defense-day live A/B switch).

    Persists ONLY this key — separate from the batched settings form so the
    admin can toggle mid-demo without touching the rest of the configuration.
    Takes effect on the very next chat turn (the flag is read per-call).
    """
    saved = settings_service.save_settings({"agentic_v2_enabled": bool(body.enabled)})
    return {"agentic_v2_enabled": bool(saved.get("agentic_v2_enabled", True))}


@router.get("/system-events")
def get_system_events(_: dict = Depends(_require_admin)):
    """Recent degradation/fallback events (fusion fallbacks, dead arms, ...)."""
    return {"events": system_events.list_events()}


@router.post("/system-events/clear")
def clear_system_events(_: dict = Depends(_require_admin)):
    return {"cleared": system_events.clear()}


@router.get("/models")
def get_models(_: dict = Depends(_require_super_admin)):
    """Available embedding/reranker models for the settings-page pickers.

    Prefers the live engine registry (the remote's GET /models — the single
    source of truth for each model's intrinsic params); falls back to the static
    mirror in config when the engine is offline. Shape:
    ``{"embedding": {model_id: {label, ...}}, "reranker": {model_id: {label}}}``.
    """
    return settings_service.get_model_registry()


# ---------------------------------------------------------------------------
# Audit log (roadmap 4.4)
# ---------------------------------------------------------------------------

@router.get("/audit", response_model=AuditLogListOut)
def audit_log(
    actor: Optional[str] = Query(default=None, max_length=128),
    action: Optional[str] = Query(default=None, max_length=32),
    status: Optional[str] = Query(default=None, max_length=32),
    days: Optional[int] = Query(default=None, ge=1, le=3650),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Newest-first, admin-only audit trail from the existing event table.

    Read-only: ``document_index_events`` is already written by the document
    service and the ingestion wizard; this endpoint only projects it.
    """
    return audit_service.get_audit_log(
        db,
        actor=actor,
        action=action,
        status=status,
        days=days,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

@router.get("/users", response_model=List[AdminUserOut])
def list_users(
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    # live question count per username (user-role messages, including soft-deleted
    # sessions so the count reflects real activity).
    rows = (
        db.query(ChatSession.username, func.count(ChatMessage.id))
        .join(ChatMessage, ChatMessage.session_id == ChatSession.id)
        .filter(ChatMessage.role == "user")
        .group_by(ChatSession.username)
        .all()
    )
    counts = {username: n for username, n in rows}
    users = auth_service.list_users()
    for u in users:
        u["question_count"] = counts.get(u["username"], 0)
    return users


@router.post("/users", response_model=AdminUserOut, status_code=201)
def create_user(body: AdminUserCreate, actor: dict = Depends(_require_admin)):
    # Faculty admins can onboard students; only super-admin can create other
    # admin accounts (so faculty officers can't grant themselves peers).
    if body.role == "admin" and actor.get("admin_level") != "super":
        raise HTTPException(
            status_code=403,
            detail="ایجاد حساب مسئول آموزش فقط توسط مدیر کل سامانه مجاز است",
        )
    err = users_service.create_user(body.username, body.model_dump(exclude={"username"}))
    if err:
        raise HTTPException(status_code=400, detail=err)
    return {**users_service.public_profile(body.username), "question_count": 0}


@router.patch("/users/{username}", response_model=AdminUserOut)
def update_user(
    username: str,
    body: AdminUserUpdate,
    actor: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    _ensure_can_touch_target(actor, username)
    updated = users_service.update_profile(
        username,
        name=body.name,
        email=body.email,
        id_code=body.id_code,
        faculty=body.faculty,
        active=body.active,
        admin_level=body.admin_level,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    qcount = (
        db.query(func.count(ChatMessage.id))
        .join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .filter(ChatSession.username == username, ChatMessage.role == "user")
        .scalar() or 0
    )
    return {**updated, "question_count": qcount}


@router.post("/users/{username}/password")
def admin_reset_password(
    username: str,
    body: AdminPasswordReset,
    actor: dict = Depends(_require_admin),
):
    _ensure_can_touch_target(actor, username)
    err = users_service.reset_password(username, body.new_password)
    if err:
        raise HTTPException(status_code=400, detail=err)
    return {"message": "گذرواژه با موفقیت بازنشانی شد"}


@router.delete("/users/{username}")
def delete_user(username: str, actor: dict = Depends(_require_admin)):
    _ensure_can_touch_target(actor, username)
    if username == actor["username"]:
        raise HTTPException(status_code=400, detail="نمی‌توانید حساب خودتان را حذف کنید")
    err = users_service.delete_user(username)
    if err:
        raise HTTPException(status_code=404, detail=err)
    return {"message": "کاربر حذف شد"}


@router.get("/users/{username}/activity")
def user_activity(
    username: str,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Recent per-user activity for the details drawer (roadmap 2.3).

    Reuses the session/message tables already counted by ``list_users`` — no
    separate activity store is introduced. Returns at most 20 question events
    plus the profile timestamps needed by the drawer.
    """
    profile = users_service.public_profile(username)
    if not profile:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")

    rows = (
        db.query(ChatMessage, ChatSession)
        .join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .filter(
            ChatSession.username == username,
            ChatMessage.role == "user",
        )
        .order_by(ChatMessage.created_at.desc())
        .limit(20)
        .all()
    )
    question_count = (
        db.query(func.count(ChatMessage.id))
        .join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .filter(ChatSession.username == username, ChatMessage.role == "user")
        .scalar()
        or 0
    )
    events = [
        {
            "id": f"message-{message.id}",
            "type": "question",
            "title": (message.content or "").strip()[:160],
            "detail": session.title or "گفتگو با دستیار",
            "ts": message.created_at.isoformat() if message.created_at else None,
        }
        for message, session in rows
    ]

    return {
        "username": username,
        "question_count": question_count,
        "last_login_at": profile.get("last_login_at"),
        "joined": profile.get("joined"),
        "events": events,
    }


# ---------- Frequent Prompts (FAQs) ----------


@router.get("/prompts", response_model=List[FrequentPromptOut])
def list_prompts(_: dict = Depends(_require_admin), db: Session = Depends(get_db)):
    return prompt_service.list_all(db)


@router.post("/prompts", response_model=FrequentPromptOut)
def create_prompt(
    body: FrequentPromptCreate,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    if not body.prompt_text or not body.prompt_text.strip():
        raise HTTPException(status_code=400, detail="متن پرومپت نمی‌تواند خالی باشد")
    return prompt_service.create(db, body)


@router.patch("/prompts/reorder")
def reorder_prompts(
    body: FrequentPromptReorderRequest,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    prompt_service.reorder(db, body.items)
    return {"message": "ترتیب پرومپت‌ها به‌روزرسانی شد"}


@router.patch("/prompts/{prompt_id}", response_model=FrequentPromptOut)
def update_prompt(
    prompt_id: int,
    body: FrequentPromptUpdate,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    if body.prompt_text is not None and not body.prompt_text.strip():
        raise HTTPException(status_code=400, detail="متن پرومپت نمی‌تواند خالی باشد")
    updated = prompt_service.update(db, prompt_id, body)
    if not updated:
        raise HTTPException(status_code=404, detail="پرومپت یافت نشد")
    return updated


@router.delete("/prompts/{prompt_id}")
def delete_prompt(
    prompt_id: int,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    success = prompt_service.delete(db, prompt_id)
    if not success:
        raise HTTPException(status_code=404, detail="پرومپت یافت نشد")
    return {"message": "پرومپت با موفقیت حذف شد"}


# ---------- Announcements Management ----------


def _validate_announcement_window(starts_at, ends_at) -> None:
    if starts_at and ends_at and ends_at <= starts_at:
        raise HTTPException(
            status_code=400,
            detail="زمان پایان انتشار باید بعد از زمان شروع باشد",
        )


@router.get("/announcements", response_model=List[AnnouncementOut])
def list_announcements(_: dict = Depends(_require_admin), db: Session = Depends(get_db)):
    return announcement_service.list_all(db)


@router.post("/announcements", response_model=AnnouncementOut)
def create_announcement(
    body: AnnouncementCreate,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    if not body.title or not body.title.strip():
        raise HTTPException(status_code=400, detail="تیتر اطلاعیه نمی‌تواند خالی باشد")
    if not body.content or not body.content.strip():
        raise HTTPException(status_code=400, detail="متن اطلاعیه نمی‌تواند خالی باشد")
    _validate_announcement_window(body.starts_at, body.ends_at)
    return announcement_service.create(db, body)


@router.patch("/announcements/{announcement_id}", response_model=AnnouncementOut)
def update_announcement(
    announcement_id: int,
    body: AnnouncementUpdate,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    if body.title is not None and not body.title.strip():
        raise HTTPException(status_code=400, detail="تیتر اطلاعیه نمی‌تواند خالی باشد")
    if body.content is not None and not body.content.strip():
        raise HTTPException(status_code=400, detail="متن اطلاعیه نمی‌تواند خالی باشد")

    existing = announcement_service.get_by_id(db, announcement_id)
    if not existing:
        raise HTTPException(status_code=404, detail="اطلاعیه یافت نشد")

    fields_set = body.model_fields_set
    starts_at = body.starts_at if "starts_at" in fields_set else existing.starts_at
    ends_at = body.ends_at if "ends_at" in fields_set else existing.ends_at
    _validate_announcement_window(starts_at, ends_at)

    updated = announcement_service.update(db, announcement_id, body)
    if not updated:
        raise HTTPException(status_code=404, detail="اطلاعیه یافت نشد")
    return updated


@router.delete("/announcements/{announcement_id}")
def delete_announcement(
    announcement_id: int,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    success = announcement_service.delete(db, announcement_id)
    if not success:
        raise HTTPException(status_code=404, detail="اطلاعیه یافت نشد")
    return {"message": "اطلاعیه با موفقیت حذف شد"}


