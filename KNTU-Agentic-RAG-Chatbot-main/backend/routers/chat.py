"""
Chat Router — POST /api/chat/query and session management.

Phase 1: Calls rag_service.get_answer() (mock).
Phase 2: Same call, real RAG pipeline injected into rag_service.
Phase 3 (multi-agent): `body.agent_mode` ("rag" | "multi") is forwarded to
    rag_service and persisted on the message; the router signature is stable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import nullcontext
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from config import (
    CHAT_MAX_INPUT_TOKENS,
    CHAT_MAX_OUTPUT_TOKENS,
    SUGGESTED_QUESTIONS,
    TURN_DEADLINE_SECONDS,
)
from database import get_db
from models import ChatMessage, ChatSession, ChatTurn
from schemas import (
    ChatMessageOut,
    ChatQueryRequest,
    ChatQueryResponse,
    ChatSessionOut,
    FeedbackIn,
    FrequentPromptOut,
    SessionRename,
)
from services import auth_service, chat_guard, chat_turn_service, fact_extractor, memory_service, observability, prompt_service, rag_service, site_guide_service, token_budget

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatPersistenceError(RuntimeError):
    """Generation succeeded but the assistant row could not be written."""


def _capture_inferred_memory(db: Session, username: str, text: str) -> None:
    """Auto-save facts the student states about themselves (best-effort).

    Phase 1 contract: this helper only ``add``/``flush``es via
    ``memory_service.save_inferred_facts``; the **caller owns commit**. The live
    chat path uses ``chat_turn_service.prepare_turn`` which commits the user
    message and the inferred facts together in one short transaction. Kept as a
    thin helper for standalone callers/tests; it never raises.
    """
    try:
        facts = fact_extractor.extract_facts_for_memory(text)
        if not facts:
            return
        saved = memory_service.save_inferred_facts(db, username, facts)
        if saved:
            logger.info(
                "auto-memory: captured %s for %s",
                {row.key: row.value for row in saved},
                username,
            )
    except Exception:  # noqa: BLE001 — memory must never break a turn
        logger.warning("auto-memory capture failed", exc_info=True)


def _sse(obj: dict) -> str:
    """Serialise one event as an SSE `data:` frame (UTF-8, Persian preserved)."""
    return "data: " + json.dumps(obj, ensure_ascii=False) + "\n\n"


def _require_auth(x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User")):
    user = auth_service.get_user_from_header(x_demo_user)
    if not user:
        raise HTTPException(status_code=401, detail="احراز هویت نشده")
    return user


async def _chat_slot(user: dict = Depends(_require_auth)):
    """Admission control for chat turns.

    Declared before the DB dependency on the chat endpoints so a queued request
    does not check out a SQLAlchemy connection while it waits. The slot stays
    held for the whole turn, including an SSE response.
    """
    observability.bind_request()
    await chat_guard.acquire(user["username"])
    try:
        yield user
    finally:
        chat_guard.release()


def _owned_session(session_id: int, username: str, db: Session) -> ChatSession:
    session = db.get(ChatSession, session_id)
    if not session or session.username != username or session.is_deleted:
        raise HTTPException(status_code=404, detail="گفتگو یافت نشد")
    return session


@router.get("/suggested")
def suggested_questions(_: dict = Depends(_require_auth), db: Session = Depends(get_db)):
    active_prompts = prompt_service.list_active(db)
    if not active_prompts:
        return {"questions": SUGGESTED_QUESTIONS, "prompts": []}
    return {
        "questions": [p.prompt_text for p in active_prompts],
        "prompts": [FrequentPromptOut.model_validate(p) for p in active_prompts],
    }



@router.get("/mode")
def chat_mode(_: dict = Depends(_require_auth)):
    """Which answering core is live — feeds the chat-window mode badge so the
    defense-day audience SEES the Agentic-V2 toggle take effect."""
    from services import rag_service

    return {"agentic_v2_enabled": rag_service._agentic_v2_enabled()}


@router.post("/query", response_model=ChatQueryResponse)
async def query(
    body: ChatQueryRequest,
    user: dict = Depends(_chat_slot),
):
    """Non-streaming turn.

    Phase 1: the user message is committed in a short Session, that Session is
    closed, and RAG/LLM runs with no DB connection. The assistant row is then
    written in a second short Session. A generation failure therefore leaves
    the user message intact; a persistence failure is reported separately.
    """
    started = time.perf_counter()
    observability.incr("chat_requests")
    username = user["username"]

    # Reserve before persisting: a 429 must not create an unanswered turn.
    preloaded_usage = chat_turn_service.committed_usage(username)
    reservation = await token_budget.reserve(
        username,
        CHAT_MAX_INPUT_TOKENS + CHAT_MAX_OUTPUT_TOKENS,
        preloaded_usage,
    )
    actual_tokens = 0
    turn_id: Optional[int] = None
    try:
        context = chat_turn_service.prepare_turn(
            username=username,
            question=body.question,
            agent_mode=body.agent_mode,
            session_id=body.session_id,
            request_id=observability.get_request_id(),
            retry_of_turn_id=body.retry_of_turn_id,
        )
        turn_id = context.turn_id
        observability.bind_session(context.session_id)

        # Product/site questions ("how do I upload a document?", "what can I do
        # in this panel?") are answered deterministically for the caller's role
        # instead of going through regulation retrieval/LLM.
        guide_result = site_guide_service.build_answer(context.question, user)
        if guide_result is not None:
            result = guide_result
        else:
            # D3: bound the whole turn. A stalled engine or LLM used to hold the
            # admission slot (and a DB-free turn row) forever.
            _deadline = float(TURN_DEADLINE_SECONDS or 0)
            try:
                async with (asyncio.timeout(_deadline) if _deadline > 0 else nullcontext()):
                    result = await rag_service.get_answer(
                        context.question,
                        context.session_id,
                        context.agent_mode,
                        student_facts=context.student_facts,
                        history=list(context.history),
                        settings=context.settings_snapshot,
                    )
            except TimeoutError:
                observability.incr("chat_deadline")
                if turn_id is not None:
                    try:
                        chat_turn_service.set_turn_status(
                            turn_id, "failed", error_code="turn_deadline"
                        )
                    except Exception:
                        logger.exception("could not mark turn %s deadline", turn_id)
                raise HTTPException(
                    status_code=504,
                    detail="پاسخ‌دهی بیش از حد طول کشید؛ لطفاً دوباره تلاش کنید.",
                ) from None
        answer_text = result.get("answer") or ""
        prompt_meta = result.get("prompt") or {}
        policy_meta = result.get("policy") or {}
        retrieval_meta = result.get("retrieval")
        usage = token_budget.usage_from_result(
            result.get("usage"), body.question, answer_text
        )
        actual_tokens = usage["total_tokens"]
        observability.record_tokens(
            usage["prompt_tokens"], usage["completion_tokens"]
        )
        mock = bool(result.get("mock", False))
        if mock:
            observability.incr("chat_mock")
        elif "تولید پاسخ" in answer_text and "در دسترس نیست" in answer_text:
            observability.incr("chat_offline")

        # Persist assistant message in a fresh short Session (the generation
        # Session is already closed). Phase 7.4: mock flag persists so history
        # renders the banner/badge after reload, not just on the live stream.
        try:
            message_id = chat_turn_service.save_assistant_message(
                session_id=context.session_id,
                turn_id=context.turn_id,
                content=answer_text,
                sources=result.get("sources"),
                agent_mode=context.agent_mode,
                mock=mock,
                usage=usage,
                prompt_id=prompt_meta.get("id"),
                prompt_version=prompt_meta.get("version"),
                attachments=result.get("attachments") or [],
                form_offers=result.get("form_offers") or [],
            )
            chat_turn_service.set_turn_status(
                context.turn_id,
                "complete",
                usage=usage,
                policy_decision=policy_meta.get("decision"),
                policy_confidence=policy_meta.get("confidence"),
                policy_version=policy_meta.get("policy_version"),
                truncated=bool(result.get("truncated", False)),
                finish_reason=result.get("finish_reason"),
                retrieval_meta=retrieval_meta,
            )
        except Exception as exc:
            observability.incr("chat_persist_error")
            logger.exception("chat response persistence failed")
            raise ChatPersistenceError("assistant persistence failed") from exc
        observability.incr("chat_success")
    except ChatPersistenceError:
        # Already counted as chat_persist_error; the user message stays.
        if turn_id is not None:
            try:
                chat_turn_service.set_turn_status(
                    turn_id, "failed", error_code="persistence_error"
                )
            except Exception:
                logger.exception("could not mark turn %s failed (persistence)", turn_id)
        raise
    except HTTPException:
        # Already classified (e.g. 504 turn_deadline) and persisted above.
        raise
    except Exception:
        observability.incr("chat_error")
        if turn_id is not None:
            try:
                chat_turn_service.set_turn_status(
                    turn_id, "failed", error_code="generation_error"
                )
            except Exception:
                logger.exception("could not mark turn %s failed (generation)", turn_id)
        raise
    finally:
        await token_budget.settle(username, reservation, actual_tokens)
        observability.log_stage("chat.total", time.perf_counter() - started)

    return ChatQueryResponse(
        answer=answer_text,
        sources=result.get("sources") or [],
        session_id=context.session_id,
        agent_mode=body.agent_mode,
        agent_steps=result.get("agent_steps"),
        message_id=message_id,
        turn_id=context.turn_id,
        status="complete",
        mock=mock,
        prompt_id=prompt_meta.get("id"),
        prompt_version=prompt_meta.get("version"),
        policy_decision=policy_meta.get("decision"),
        policy_confidence=policy_meta.get("confidence"),
        policy_version=policy_meta.get("policy_version"),
        truncated=bool(result.get("truncated", False)),
        finish_reason=result.get("finish_reason"),
        citation_verification=result.get("citation_verification"),
        attachments=result.get("attachments") or [],
        form_offers=result.get("form_offers") or [],
    )


@router.post("/stream")
async def query_stream(
    body: ChatQueryRequest,
    user: dict = Depends(_chat_slot),
):
    """Streaming chat: forwards rag_service events to the client as SSE.

    Event frames (`data: {json}`):
        {"type":"meta",  session_id, message_id, sources, agent_steps, mock}  — first
        {"type":"token", text}                                                — many
        {"type":"done",  message_id, mock}                                    — last
        {"type":"error", detail}                                              — on failure

    Phase 1 session contract: there is **no request-scoped DB dependency** here.
    The user message and the assistant row are each written in their own short
    Session, so no connection is checked out while RAG/LLM runs or between SSE
    frames. This also removes the earlier ``get_db``-closed-before-generator
    leak (Phase 0, F0-2).

    Phase 7.4: ``mock`` is True when the turn was served by the keyword mock
    fallback (engine unreachable/unconfigured). The frontend renders the
    persistent mock banner and per-message badge from it; evaluators must
    refuse mock turns (see agentic_v2/guard.py).
    """
    started = time.perf_counter()
    observability.incr("chat_requests")
    username = user["username"]

    # Reserve before persisting: a 429 must not create an unanswered turn.
    preloaded_usage = chat_turn_service.committed_usage(username)
    reservation = await token_budget.reserve(
        username,
        CHAT_MAX_INPUT_TOKENS + CHAT_MAX_OUTPUT_TOKENS,
        preloaded_usage,
    )
    actual_tokens = 0

    try:
        context = chat_turn_service.prepare_turn(
            username=username,
            question=body.question,
            agent_mode=body.agent_mode,
            session_id=body.session_id,
            request_id=observability.get_request_id(),
            retry_of_turn_id=body.retry_of_turn_id,
        )
    except Exception:
        observability.incr("chat_error")
        await token_budget.settle(username, reservation, 0)
        observability.log_stage("chat.total", time.perf_counter() - started)
        raise

    observability.bind_session(context.session_id)

    async def event_gen():
        nonlocal actual_tokens
        assistant_id: Optional[int] = None
        full = ""
        prompt_meta = {}
        policy_meta = {}
        retrieval_meta = None
        mock = False  # Phase 7.4: True once any event flags the mock fallback
        final_attachments: List[dict] = []
        final_form_offers: List[dict] = []
        _deadline = float(TURN_DEADLINE_SECONDS or 0)
        _remaining = (
            max(0.001, _deadline - (time.perf_counter() - started))
            if _deadline > 0
            else 0.0
        )
        deadline_ctx = (
            asyncio.timeout(_remaining) if _deadline > 0 else nullcontext()
        )
        guide_result = site_guide_service.build_answer(context.question, user)
        try:
            async with deadline_ctx:
                if guide_result is not None:
                    source_events = site_guide_service.answer_events(
                        context.question, user
                    )
                else:
                    source_events = rag_service.answer_events(
                        context.question,
                        context.session_id,
                        context.agent_mode,
                        student_facts=context.student_facts,
                        history=list(context.history),
                        settings=context.settings_snapshot,
                    )
                async for kind, payload in source_events:
                    if kind == "meta":
                        mock = bool(payload.get("mock", False))
                        prompt_meta = payload.get("prompt") or prompt_meta
                        if payload.get("retrieval") is not None:
                            retrieval_meta = payload.get("retrieval")
                        assistant_id = chat_turn_service.save_assistant_message(
                            session_id=context.session_id,
                            turn_id=context.turn_id,
                            content="",
                            sources=payload["sources"],
                            agent_mode=context.agent_mode,
                            mock=mock,
                            prompt_id=prompt_meta.get("id"),
                            prompt_version=prompt_meta.get("version"),
                        )
                        chat_turn_service.set_turn_status(context.turn_id, "streaming")
                        yield _sse({
                            "type": "meta",
                            "session_id": context.session_id,
                            "message_id": assistant_id,
                            "turn_id": context.turn_id,
                            "status": "streaming",
                            "sources": payload["sources"],
                            "agent_steps": payload.get("agent_steps"),
                            "mock": mock,
                            "prompt_id": prompt_meta.get("id"),
                            "prompt_version": prompt_meta.get("version"),
                        })
                    elif kind == "token":
                        full += payload
                        yield _sse({"type": "token", "text": payload})
                    elif kind == "final":
                        full = payload["answer"]
                        prompt_meta = payload.get("prompt") or prompt_meta
                        policy_meta = payload.get("policy") or policy_meta
                        if payload.get("retrieval") is not None:
                            retrieval_meta = payload.get("retrieval")
                        # The agentic pipeline reveals the cited-only sources on
                        # `final` (they're unknown until the answer completes);
                        # the stable pipeline omits the key → None → no change.
                        final_sources = payload.get("sources")
                        final_attachments = payload.get("attachments") or []
                        final_form_offers = payload.get("form_offers") or []
                        if payload.get("mock") is not None:
                            mock = bool(payload.get("mock"))
                        usage = token_budget.usage_from_result(
                            payload.get("usage"), context.question, full
                        )
                        actual_tokens = usage["total_tokens"]
                        observability.record_tokens(
                            usage["prompt_tokens"], usage["completion_tokens"]
                        )
                        if mock:
                            observability.incr("chat_mock")
                        elif "تولید پاسخ" in full and "در دسترس نیست" in full:
                            observability.incr("chat_offline")
                        if assistant_id is not None:
                            chat_turn_service.update_assistant_message(
                                assistant_id,
                                content=full,
                                sources=final_sources,
                                mock=mock,
                                usage=usage,
                                prompt_id=prompt_meta.get("id"),
                                prompt_version=prompt_meta.get("version"),
                                attachments=final_attachments,
                                form_offers=final_form_offers,
                            )
                        chat_turn_service.set_turn_status(
                            context.turn_id,
                            "complete",
                            usage=usage,
                            policy_decision=policy_meta.get("decision"),
                            policy_confidence=policy_meta.get("confidence"),
                            policy_version=policy_meta.get("policy_version"),
                            truncated=bool(payload.get("truncated", False)),
                            finish_reason=payload.get("finish_reason"),
                            retrieval_meta=retrieval_meta,
                        )
                        observability.incr("chat_success")
                        yield _sse({
                            "type": "done",
                            "message_id": assistant_id,
                            "turn_id": context.turn_id,
                            "status": "complete",
                            "sources": final_sources,
                            "mock": mock,
                            "prompt_id": prompt_meta.get("id"),
                            "prompt_version": prompt_meta.get("version"),
                            "policy_decision": policy_meta.get("decision"),
                            "policy_confidence": policy_meta.get("confidence"),
                            "policy_version": policy_meta.get("policy_version"),
                            "truncated": bool(payload.get("truncated", False)),
                            "finish_reason": payload.get("finish_reason"),
                            "citation_verification": payload.get("citation_verification"),
                            "attachments": final_attachments,
                            "form_offers": final_form_offers,
                            # Final canonical answer text: the agentic pipeline may
                            # renumber in-text citations to match the filtered
                            # source cards, so the client replaces the streamed
                            # text with this on done.
                            "answer": full,
                        })
        except TimeoutError:
            # #6: whole-turn deadline on the SSE path too. The stream headers
            # are already sent, so surface a terminal error frame and persist
            # the turn as partial/failed with error_code=turn_deadline.
            observability.incr("chat_deadline")
            observability.incr("chat_deadline_stream")
            logger.warning(
                "Chat stream deadline exceeded turn=%s", context.turn_id
            )
            status = "partial" if full.strip() else "failed"
            if assistant_id is not None:
                try:
                    if full.strip():
                        chat_turn_service.update_assistant_message(
                            assistant_id, content=full
                        )
                    else:
                        chat_turn_service.delete_assistant_message(assistant_id)
                except Exception:  # noqa: BLE001 — cleanup must not mask timeout
                    observability.incr("chat_persist_error")
                    logger.exception("chat stream deadline persistence failed")
            try:
                chat_turn_service.set_turn_status(
                    context.turn_id, status, error_code="turn_deadline"
                )
            except Exception:  # noqa: BLE001
                logger.exception(
                    "could not mark turn %s deadline", context.turn_id
                )
            yield _sse({
                "type": "error",
                "detail": "پاسخ‌دهی بیش از حد طول کشید؛ لطفاً دوباره تلاش کنید.",
                "turn_id": context.turn_id,
                "status": status,
                "error_code": "turn_deadline",
            })
        except (asyncio.CancelledError, GeneratorExit):
            # Client disconnect / user "stop". Finish the turn as cancelled:
            # keep partial text, never leave an empty assistant bubble.
            try:
                if assistant_id is not None:
                    if full.strip():
                        chat_turn_service.update_assistant_message(
                            assistant_id, content=full
                        )
                    else:
                        chat_turn_service.delete_assistant_message(assistant_id)
                chat_turn_service.set_turn_status(
                    context.turn_id, "cancelled", error_code="client_disconnected"
                )
            except Exception:  # noqa: BLE001 — cleanup must not mask cancellation
                logger.exception("chat stream cancellation persistence failed")
            raise
        except Exception as exc:  # noqa: BLE001 — surface any failure to the client
            observability.incr("chat_error")
            logger.exception("Chat stream failed: %s", exc)
            status = "partial" if full.strip() else "failed"
            if assistant_id is not None:
                # Persist whatever we managed to generate so the turn isn't lost.
                try:
                    chat_turn_service.update_assistant_message(
                        assistant_id,
                        content=full or rag_service.ERROR_MESSAGE,
                    )
                except Exception:
                    observability.incr("chat_persist_error")
                    logger.exception("chat stream error persistence failed")
            try:
                chat_turn_service.set_turn_status(
                    context.turn_id, status, error_code="generation_error"
                )
            except Exception:
                logger.exception(
                    "could not mark turn %s failed/partial", context.turn_id
                )
            yield _sse({
                "type": "error",
                "detail": rag_service.ERROR_MESSAGE,
                "turn_id": context.turn_id,
                "status": status,
            })
        finally:
            await token_budget.settle(
                username, reservation, actual_tokens
            )
            observability.log_stage(
                "chat.total", time.perf_counter() - started
            )

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            # Disable proxy/buffering (Vite dev proxy, nginx) so tokens flush live.
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions", response_model=List[ChatSessionOut])
def list_sessions(
    user: dict = Depends(_require_auth),
    db: Session = Depends(get_db),
):
    return (
        db.query(ChatSession)
        .filter(ChatSession.username == user["username"], ChatSession.is_deleted == False)  # noqa: E712
        .order_by(ChatSession.created_at.desc())
        .all()
    )


@router.get("/sessions/{session_id}/messages", response_model=List[ChatMessageOut])
def get_messages(
    session_id: int,
    user: dict = Depends(_require_auth),
    db: Session = Depends(get_db),
):
    _owned_session(session_id, user["username"], db)
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at)
        .all()
    )
    turn_ids = {m.turn_id for m in messages if m.turn_id is not None}
    turn_meta = {}
    if turn_ids:
        turn_meta = {
            row[0]: row
            for row in (
                db.query(
                    ChatTurn.id,
                    ChatTurn.status,
                    ChatTurn.truncated,
                    ChatTurn.finish_reason,
                )
                .filter(ChatTurn.id.in_(turn_ids))
                .all()
            )
        }
    for message in messages:
        # Exposed via ChatMessageOut so the UI can render
        # cancelled/partial/failed and truncation warnings after a reload.
        meta = turn_meta.get(message.turn_id)
        message.turn_status = meta[1] if meta else None
        message.truncated = meta[2] if meta else None
        message.finish_reason = meta[3] if meta else None
    return messages


@router.patch("/sessions/{session_id}", response_model=ChatSessionOut)
def rename_session(
    session_id: int,
    body: SessionRename,
    user: dict = Depends(_require_auth),
    db: Session = Depends(get_db),
):
    session = _owned_session(session_id, user["username"], db)
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="عنوان نمی‌تواند خالی باشد")
    session.title = title[:256]
    db.commit()
    db.refresh(session)
    return session


@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: int,
    user: dict = Depends(_require_auth),
    db: Session = Depends(get_db),
):
    # Soft delete: hides the conversation from the student's UI but preserves
    # messages so admin analytics (usage trends, feedback, top questions) remain
    # an honest record of system activity.
    session = _owned_session(session_id, user["username"], db)
    session.is_deleted = True
    db.commit()
    return {"message": "گفتگو حذف شد"}


@router.post("/messages/{message_id}/feedback", response_model=ChatMessageOut)
def set_feedback(
    message_id: int,
    body: FeedbackIn,
    user: dict = Depends(_require_auth),
    db: Session = Depends(get_db),
):
    msg = db.get(ChatMessage, message_id)
    if not msg:
        raise HTTPException(status_code=404, detail="پیام یافت نشد")
    _owned_session(msg.session_id, user["username"], db)
    if body.value not in (None, "up", "down"):
        raise HTTPException(status_code=400, detail="مقدار بازخورد نامعتبر است")
    # Phase 3: feedback is meaningful only for a complete assistant answer.
    if msg.role != "assistant" or not (msg.content or "").strip():
        raise HTTPException(
            status_code=400, detail="بازخورد فقط برای پاسخ کامل مجاز است"
        )
    turn = db.get(ChatTurn, msg.turn_id) if msg.turn_id is not None else None
    if turn is None or turn.status != "complete":
        raise HTTPException(
            status_code=400, detail="بازخورد فقط برای پاسخ کامل مجاز است"
        )
    # toggle off if the same value is sent again
    msg.feedback = None if msg.feedback == body.value else body.value
    db.commit()
    db.refresh(msg)
    msg.turn_status = turn.status
    msg.truncated = turn.truncated
    msg.finish_reason = turn.finish_reason
    return msg


@router.get("/stats")
def chat_stats(
    user: dict = Depends(_require_auth),
    db: Session = Depends(get_db),
):
    # One aggregate query instead of three sequential COUNT/MAX queries. The
    # compound indexes in ensure_schema keep this cheap as chat_messages grows.
    sessions_count, last_created, total = (
        db.query(
            func.count(func.distinct(ChatSession.id)),
            func.max(ChatSession.created_at),
            func.count(ChatMessage.id),
        )
        .outerjoin(
            ChatMessage,
            and_(
                ChatMessage.session_id == ChatSession.id,
                ChatMessage.role == "user",
            ),
        )
        .filter(
            ChatSession.username == user["username"],
            ChatSession.is_deleted == False,  # noqa: E712
        )
        .one()
    )
    return {
        "total_questions": int(total or 0),
        "total_sessions": int(sessions_count or 0),
        "last_session": last_created.isoformat() if last_created else None,
    }
