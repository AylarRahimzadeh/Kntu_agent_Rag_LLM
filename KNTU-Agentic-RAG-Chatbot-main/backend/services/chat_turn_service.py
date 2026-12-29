"""Chat turn context + short-lived persistence (Phase 1).

Contract
--------
* All data needed by RAG/LLM is loaded into an immutable, ORM-free
  :class:`ChatTurnContext` (dicts/tuples only) inside a **short** Session.
* That Session is committed and closed before the router awaits RAG/LLM, so no
  connection or write transaction is held across generation.
* The assistant row is written with a **new short Session** after generation.
* Services never commit the caller's business transaction implicitly; the
  memory service only flushes, and this module owns the commit.

This module is deliberately router-independent (no FastAPI request objects) so
the same contract can be reused by future workers/tests.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import SessionLocal
from models import ChatMessage, ChatSession, ChatTurn
from services import fact_extractor, memory_service, settings_service, token_budget

logger = logging.getLogger(__name__)

TERMINAL_TURN_STATUSES = {"complete", "partial", "failed", "cancelled", "unknown"}

# Keep in sync with agentic_v2.pipeline.BUFFER_MESSAGES (last 6 messages).
_DEFAULT_HISTORY_LIMIT = 6


@dataclass(frozen=True, slots=True)
class ChatTurnContext:
    """Everything one chat turn needs, with no ORM objects or Session."""

    session_id: int
    user_message_id: int
    turn_id: int
    username: str
    question: str
    agent_mode: str
    history: Tuple[Dict[str, str], ...]
    student_facts: Optional[Dict[str, str]]
    committed_usage: int
    settings_snapshot: Dict[str, Any]
    attempt_no: int = 1
    request_id: Optional[str] = None


def _history_limit() -> int:
    try:
        from agentic_v2.pipeline import BUFFER_MESSAGES

        return int(BUFFER_MESSAGES)
    except Exception:  # noqa: BLE001 — keep the turn alive if v2 is absent
        return _DEFAULT_HISTORY_LIMIT


def _owned_session(db: Session, session_id: int, username: str) -> ChatSession:
    session = db.get(ChatSession, session_id)
    if not session or session.username != username or session.is_deleted:
        raise HTTPException(status_code=404, detail="گفتگو یافت نشد")
    return session


def _load_history(db: Session, session_id: int, *, before_id: Optional[int] = None) -> Tuple[Dict[str, str], ...]:
    """Last N messages, oldest→newest, as plain dicts.

    Called *before* the current user message is added, so it is naturally
    excluded — no content comparison (which could drop a repeated question).
    ``before_id`` excludes an existing user message when a retry reuses it.
    """
    query = db.query(ChatMessage).filter(ChatMessage.session_id == session_id)
    if before_id is not None:
        query = query.filter(ChatMessage.id < before_id)
    rows = (
        query.order_by(ChatMessage.id.desc())
        .limit(_history_limit())
        .all()
    )
    return tuple(
        {
            "role": row.role,
            "content": row.content or "",
            # Extra metadata for the deterministic form layer (ignored by the
            # policy prompt's format_history which only reads role/content).
            "form_offers": list(row.form_offers or []),
        }
        for row in reversed(rows)
    )


def _facts_dict(db: Session, username: str) -> Optional[Dict[str, str]]:
    rows = memory_service.get_student_facts(db, username)
    if not rows:
        return None
    return {row.key: row.value for row in rows}


def committed_usage(username: str) -> int:
    """Today's committed usage via a one-shot Session (used before reserve)."""
    db = SessionLocal()
    try:
        return token_budget.preload_committed_usage(db, username)
    finally:
        db.rollback()
        db.close()


def prepare_turn(
    *,
    username: str,
    question: str,
    agent_mode: str,
    session_id: Optional[int] = None,
    request_id: Optional[str] = None,
    retry_of_turn_id: Optional[int] = None,
) -> ChatTurnContext:
    """Create/validate the session and durably record the user turn.

    One short transaction: session row (if new), a ``ChatTurn(status=pending)``,
    the user message, and best-effort inferred facts. Committed before
    returning; the caller then runs RAG/LLM with no open connection.

    ``retry_of_turn_id`` links a retry to the previous attempt; the previous
    row is preserved and the new turn gets ``attempt_no = previous + 1``.
    """
    if retry_of_turn_id is not None and session_id is None:
        raise HTTPException(
            status_code=400,
            detail="برای تلاش دوباره باید session_id مشخص باشد",
        )

    db = SessionLocal()
    try:
        if session_id:
            session = _owned_session(db, session_id, username)
        else:
            session = ChatSession(username=username, title=(question or "")[:50])
            db.add(session)
            db.flush()

        retry_id: Optional[int] = None
        attempt_no = 1
        previous_user: Optional[ChatMessage] = None
        if retry_of_turn_id is not None:
            previous = db.get(ChatTurn, retry_of_turn_id)
            if previous is None or previous.session_id != session.id:
                raise HTTPException(status_code=404, detail="تلاش قبلی یافت نشد")
            retry_id = previous.id
            attempt_no = int(previous.attempt_no or 1) + 1
            if previous.user_message_id is not None:
                previous_user = db.get(ChatMessage, previous.user_message_id)

        turn = ChatTurn(
            session_id=session.id,
            status="pending",
            attempt_no=attempt_no,
            retry_of_turn_id=retry_id,
        )
        db.add(turn)
        db.flush()

        # A retry of the same question reuses the previous user message, so the
        # history does not grow a duplicate question bubble. An edited retry
        # (different text) still records a new user message.
        reuse_user = (
            previous_user is not None
            and (previous_user.content or "").strip() == (question or "").strip()
        )

        history = (
            _load_history(db, session.id, before_id=previous_user.id)
            if reuse_user and previous_user is not None
            else _load_history(db, session.id)
        )

        if reuse_user and previous_user is not None:
            user_pk = previous_user.id
            db.flush()
        else:
            user_msg = ChatMessage(
                session_id=session.id, role="user", content=question
            )
            db.add(user_msg)
            db.flush()
            user_pk = user_msg.id
        turn.user_message_id = user_pk

        # Memory capture is best-effort and isolated in a SAVEPOINT: a broken
        # extractor/DB write must not discard the user's message.
        try:
            facts = fact_extractor.extract_facts_for_memory(question)
            if facts:
                with db.begin_nested():
                    memory_service.save_inferred_facts(db, username, facts)
        except Exception:  # noqa: BLE001 — memory must never break a turn
            logger.warning("auto-memory capture failed", exc_info=True)

        student_facts = _facts_dict(db, username)
        usage = token_budget.preload_committed_usage(db, username)
        snapshot = dict(settings_service.load_settings())

        session_pk = session.id
        turn_pk = turn.id
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    if user_pk is None:
        raise RuntimeError("user message was not persisted")

    return ChatTurnContext(
        session_id=session_pk,
        user_message_id=user_pk,
        turn_id=turn_pk,
        username=username,
        question=question,
        agent_mode=agent_mode,
        history=history,
        student_facts=student_facts,
        committed_usage=usage,
        settings_snapshot=snapshot,
        attempt_no=attempt_no,
        request_id=request_id,
    )


def save_assistant_message(
    *,
    session_id: int,
    turn_id: int,
    content: str,
    sources: Any,
    agent_mode: str,
    mock: bool = False,
    usage: Optional[Dict[str, Any]] = None,
    prompt_id: Optional[str] = None,
    prompt_version: Optional[str] = None,
    attachments: Any = None,
    form_offers: Any = None,
) -> int:
    """Insert the assistant row in its own short transaction."""
    db = SessionLocal()
    try:
        message = ChatMessage(
            session_id=session_id,
            role="assistant",
            content=content or "",
            sources=sources,
            agent_mode=agent_mode,
            mock=bool(mock),
            prompt_id=(str(prompt_id)[:64] if prompt_id else None),
            prompt_version=(str(prompt_version)[:32] if prompt_version else None),
            turn_id=turn_id,
            attachments=attachments if attachments is not None else [],
            form_offers=form_offers if form_offers is not None else [],
        )
        _apply_usage(message, usage)
        db.add(message)
        db.commit()
        return int(message.id)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def update_assistant_message(
    message_id: int,
    *,
    content: Optional[str] = None,
    sources: Any = None,
    mock: Optional[bool] = None,
    usage: Optional[Dict[str, Any]] = None,
    prompt_id: Optional[str] = None,
    prompt_version: Optional[str] = None,
    attachments: Any = None,
    form_offers: Any = None,
) -> bool:
    """Update the assistant row in its own short transaction.

    ``content=None`` means "leave unchanged" (an empty final answer is written
    explicitly as ``""`` only by callers that already have the replacement
    text). ``sources=None`` likewise means "keep the existing sources", and the
    prompt identity fields follow the same rule.
    """
    db = SessionLocal()
    try:
        message = db.get(ChatMessage, message_id)
        if message is None:
            return False
        if content is not None:
            message.content = content
        if sources is not None:
            message.sources = sources
        if attachments is not None:
            message.attachments = attachments
        if form_offers is not None:
            message.form_offers = form_offers
        if mock is not None:
            message.mock = bool(mock)
        if prompt_id is not None:
            message.prompt_id = str(prompt_id)[:64]
        if prompt_version is not None:
            message.prompt_version = str(prompt_version)[:32]
        _apply_usage(message, usage)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _apply_usage(message: ChatMessage, usage: Optional[Dict[str, Any]]) -> None:
    if not usage:
        return
    message.prompt_tokens = usage.get("prompt_tokens")
    message.completion_tokens = usage.get("completion_tokens")
    message.token_model = usage.get("model")
    message.token_estimated = bool(usage.get("estimated", True))


def set_turn_status(
    turn_id: int,
    status: str,
    *,
    error_code: Optional[str] = None,
    usage: Optional[Dict[str, Any]] = None,
    model: Optional[str] = None,
    policy_decision: Optional[str] = None,
    policy_confidence: Optional[float] = None,
    policy_version: Optional[str] = None,
    truncated: Optional[bool] = None,
    finish_reason: Optional[str] = None,
    retrieval_meta: Optional[Dict[str, Any]] = None,
) -> bool:
    """Move a turn to a new status in its own short transaction."""
    db = SessionLocal()
    try:
        turn = db.get(ChatTurn, turn_id)
        if turn is None:
            return False
        turn.status = status
        if status in TERMINAL_TURN_STATUSES:
            turn.finished_at = datetime.now(timezone.utc)
        if error_code is not None:
            turn.error_code = error_code[:64]
        if model:
            turn.model = model[:64]
        if policy_decision is not None:
            turn.policy_decision = str(policy_decision)[:16]
        if policy_confidence is not None:
            turn.policy_confidence = float(policy_confidence)
        if policy_version is not None:
            turn.policy_version = str(policy_version)[:64]
        if truncated is not None:
            turn.truncated = bool(truncated)
        if finish_reason is not None:
            turn.finish_reason = str(finish_reason)[:32]
        if retrieval_meta is not None:
            try:
                turn.retrieval_meta = json.dumps(
                    retrieval_meta, ensure_ascii=False, default=str
                )[:20000]
            except (TypeError, ValueError):
                logger.warning("could not serialize retrieval metadata", exc_info=True)
        if usage:
            turn.prompt_tokens = usage.get("prompt_tokens")
            turn.completion_tokens = usage.get("completion_tokens")
            if usage.get("model"):
                turn.model = str(usage["model"])[:64]
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def delete_assistant_message(message_id: int) -> bool:
    """Remove an empty assistant placeholder (cancelled before any token)."""
    db = SessionLocal()
    try:
        message = db.get(ChatMessage, message_id)
        if message is None:
            return False
        db.delete(message)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_turn(turn_id: int) -> Optional[Dict[str, Any]]:
    db = SessionLocal()
    try:
        turn = db.get(ChatTurn, turn_id)
        if turn is None:
            return None
        retrieval = None
        if turn.retrieval_meta:
            try:
                retrieval = json.loads(turn.retrieval_meta)
            except ValueError:
                retrieval = None
        return {
            "id": turn.id,
            "session_id": turn.session_id,
            "user_message_id": turn.user_message_id,
            "status": turn.status,
            "attempt_no": turn.attempt_no,
            "retry_of_turn_id": turn.retry_of_turn_id,
            "error_code": turn.error_code,
            "policy_decision": turn.policy_decision,
            "policy_confidence": turn.policy_confidence,
            "policy_version": turn.policy_version,
            "truncated": turn.truncated,
            "finish_reason": turn.finish_reason,
            "retrieval_meta": retrieval,
        }
    finally:
        db.rollback()
        db.close()


def recover_interrupted_turns(*, lease_seconds: Optional[int] = None) -> int:
    """Mark turns left pending/streaming by a killed process as failed.

    Current deployment is a single uvicorn worker, so at startup no turn can
    still be in flight: every ``pending``/``streaming`` row belongs to the dead
    process. They are moved to ``failed`` with ``error_code='interrupted'`` and
    any empty assistant placeholder is deleted, so the UI never shows a
    permanent "generating" bubble after a crash.

    Multi-worker note: before enabling >1 worker, replace this "all in-flight
    turns are dead" rule with a heartbeat/lease (the optional
    ``lease_seconds`` parameter is the seam) or a distributed ownership check.
    """
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        cutoff = (
            now - timedelta(seconds=lease_seconds)
            if lease_seconds is not None
            else None
        )
        turns = (
            db.query(ChatTurn)
            .filter(ChatTurn.status.in_(["pending", "streaming"]))
            .all()
        )
        recovered_ids = []
        for turn in turns:
            started = turn.started_at
            if started is not None and started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            if cutoff is not None and started is not None and started >= cutoff:
                continue
            turn.status = "failed"
            turn.error_code = "interrupted"
            turn.finished_at = now
            recovered_ids.append(turn.id)

        if recovered_ids:
            # Remove empty placeholders created by the killed stream; partial
            # text (non-empty) is kept for the history.
            db.query(ChatMessage).filter(
                ChatMessage.turn_id.in_(recovered_ids),
                ChatMessage.role == "assistant",
                func.coalesce(func.trim(ChatMessage.content), "") == "",
            ).delete(synchronize_session=False)
            db.commit()
        return len(recovered_ids)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
