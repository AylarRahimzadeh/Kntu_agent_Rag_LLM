# -*- coding: utf-8 -*-
"""
Agentic v2 — production pipeline (step 2: flagged wiring).

Runs INSIDE ``rag_service.answer_events`` whenever the v2 gate is ON. Gate
precedence: the ``AGENTIC_V2`` env var when set (operational override), else
the admin setting ``agentic_v2_enabled`` (persisted in rag_settings.json,
default ON in this release, editable live from the settings page). With the
gate OFF the stable linear pipeline runs untouched. Rollback = set
``AGENTIC_V2=0``/disable the panel toggle (or delete this folder — the gate
degrades gracefully).

Per turn (the acceptance-tested v2.4 design, 17/18 deterministic):
    1. short-term memory  — recent buffer (last 6 messages) from the app DB
    2. condensation       — conservative standalone-query rewrite (if history)
    3. dual retrieval     — /search on the RAW question AND the condensed one,
                            merged + deduped (drift containment)
    4. policy call        — ONE streamed system/user LLM call (temperature 0,
                            frozen with the accepted contract)
    5. cited-only filter  — only sources the answer actually cites are shown

Event contract (matches the stable pipeline; chat.py stays compatible):
    ("meta",  {"sources": [], "agent_steps": None})    — FIRST (sources empty:
              the cited-only set is only known once the answer completes)
    ("token", "<fragment>")                            — streamed live
    ("final", {"answer": str, "sources": [cited...]})  — LAST; chat.py persists
              the cited sources and forwards them on the SSE ``done`` frame
Fallback parity with the stable pipeline: remote retrieval down → keyword mock;
LLM down before the first token → offline notice (with retrieved sources) or
the generic error message when nothing was retrieved.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import config
from database import SessionLocal
from models import ChatMessage
from services import curriculum_service, llm_client, node_rerank, observability, query_expansion, query_router, rag_remote, settings_service, system_events, token_budget
from services.cache import MISS, TTLCache
from agentic_v2 import citation_verifier as cv
from agentic_v2 import evidence
from agentic_v2 import fusion
from agentic_v2 import policy_decision as pd
from agentic_v2 import policy_prompt as pp

logger = logging.getLogger(__name__)

Event = Tuple[str, Any]

# Recent-buffer size (≈ 3 exchanges). The rolling summary is deferred — for the
# demo's conversation lengths the buffer alone covers the follow-up scenarios.
BUFFER_MESSAGES = 6

# The condensation call stays PINNED at temperature 0: it is an internal text
# transformation whose determinism is an anti-drift safety property, not a
# creativity knob. The POLICY (answer) call reads the admin panel's
# temperature setting per turn (recommended 0 — see the settings-page hint).
_CONDENSE_TEMPERATURE = 0.0
_CONDENSE_MAX_TOKENS = 128
_CONDENSE_CACHE = TTLCache(ttl_seconds=300.0, max_entries=128)

# A new, self-contained question must not inherit the previous assistant answer
# in the policy prompt (the small policy model otherwise copies it even when
# the new evidence contradicts it).  History is kept only for short fragments
# and messages with explicit references to the previous turn.
_REFERENTIAL_HISTORY_RE = re.compile(
    r"(?<![\w])(?:این|آن|همان|همین|مگه|مگر|چرا|میگی|می‌گی|گفتی|گفتید|"
    r"جواب|پاسخ|همچنین|ادامه|دیگه|دیگر|همون|"
    r"این‌طور|آن‌طور)(?![\w])"
)
_CONTINUATION_START_RE = re.compile(r"^\s*(?:و|یا|پس|اما|ولی|در\s*ضمن)\s+")


def policy_history(
    question: str, history: Optional[List[Dict[str, str]]]
) -> List[Dict[str, str]]:
    """Return the prior turns that should accompany this question in the policy prompt."""
    items = list(history or [])
    if not items:
        return []
    text = " ".join(str(question or "").split())
    if not text:
        return []
    words = text.split()
    if len(words) <= 3 or len(text) <= 24:
        return items
    if _CONTINUATION_START_RE.match(text):
        return items
    if _REFERENTIAL_HISTORY_RE.search(text):
        return items
    return []


def clear_condense_cache() -> None:
    """Drop cached condensation rewrites (tests / config changes)."""
    _CONDENSE_CACHE.clear()


def _condense_cache_enabled() -> bool:
    return bool(getattr(config, "CONDENSE_CACHE_ENABLED", True)) and float(
        getattr(config, "CONDENSE_CACHE_TTL_SECONDS", 300.0)
    ) > 0


# Kept as a module-level name because callers/tests catch
# ``pipeline.GenerationUnavailable``.
GenerationUnavailable = llm_client.LLMUnavailable


def _evidence_sufficiency_enabled(settings: Optional[dict] = None) -> bool:
    """C1 gate switch: persisted supervisor setting, default OFF.

    ``settings`` is passed by rag_service; direct callers fall back to the
    persisted settings file. The env var is intentionally not used here so the
    admin switch is the single operational source of truth.
    """
    if settings is not None and "evidence_sufficiency_enabled" in settings:
        return bool(settings.get("evidence_sufficiency_enabled"))
    try:
        return bool(settings_service.load_settings().get("evidence_sufficiency_enabled", False))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Short-term memory (recent buffer from the app's own DB)
# ---------------------------------------------------------------------------
def _load_history(
    session_id: int,
    current_question: str,
    db=None,
) -> List[Dict[str, str]]:
    """LEGACY: last BUFFER_MESSAGES of the session, oldest→newest.

    Retained for backward compatibility with standalone callers/tests. The live
    chat path no longer calls this: ``routers/chat.py`` preloads history into
    ``ChatTurnContext`` and passes it to :func:`answer_events`, so no DB session
    is opened while RAG/LLM runs.
    """
    owns_session = db is None
    if owns_session:
        db = SessionLocal()
    try:
        rows = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.id.desc())
            .limit(BUFFER_MESSAGES + 1)
            .all()
        )
    finally:
        if owns_session:
            db.close()
    rows = list(reversed(rows))
    if (
        rows
        and rows[-1].role == "user"
        and (rows[-1].content or "").strip() == (current_question or "").strip()
    ):
        rows = rows[:-1]
    rows = rows[-BUFFER_MESSAGES:]
    return [{"role": r.role, "content": r.content or ""} for r in rows]


# ---------------------------------------------------------------------------
# LLM transport — thin call-site adapters over the shared services.llm_client
# ---------------------------------------------------------------------------
def _headers() -> Dict[str, str]:
    return llm_client.headers()


def _payload(messages: List[Dict[str, str]], *, temperature: float,
             max_tokens: int, stream: bool) -> Dict[str, Any]:
    return llm_client.build_payload(
        messages,
        temperature=temperature,
        max_tokens=max_tokens,
        stream=stream,
    )


async def _chat(messages: List[Dict[str, str]], *, temperature: float,
                max_tokens: int,
                finish_state: Optional[Dict[str, Any]] = None) -> str:
    """Non-streaming chat completion (used by condensation/enforce)."""
    return await llm_client.chat(
        messages,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=config.LMSTUDIO_TIMEOUT,
        finish_state=finish_state,
        strip=True,
        require_choices=True,
    )


async def _stream_chat(messages: List[Dict[str, str]], *, temperature: float,
                       max_tokens: int,
                       finish_state: Optional[Dict[str, Any]] = None) -> AsyncIterator[str]:
    """Streaming chat completion — yields content fragments as they arrive.

    Raises :class:`GenerationUnavailable` on connection failure (attempted
    before the first token, so the caller can fall back cleanly).
    """
    try:
        async for token in llm_client.stream_chat(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=config.LMSTUDIO_TIMEOUT,
            finish_state=finish_state,
        ):
            yield token
    except GenerationUnavailable as exc:
        if getattr(exc, "reason", None) == "first_token_timeout":
            observability.incr("stream_first_token_timeout")
        logger.warning(
            "v2 LLM stream failed. url=%s error=%s",
            llm_client.chat_url(),
            exc,
        )
        raise


# ---------------------------------------------------------------------------
# Pipeline stages
# ---------------------------------------------------------------------------
async def _condense(question: str, history: List[Dict[str, str]]) -> Optional[str]:
    """Conservative standalone-query rewrite; None when unavailable/unchanged."""
    prompt = pp.build_condense_prompt(question, history)
    use_cache = _condense_cache_enabled()
    cache_key = None
    ttl = float(getattr(config, "CONDENSE_CACHE_TTL_SECONDS", 300.0))
    if use_cache:
        cache_key = (
            getattr(config, "LMSTUDIO_BASE_URL", ""),
            getattr(config, "LMSTUDIO_MODEL", ""),
            prompt,
        )
        cached = _CONDENSE_CACHE.get(cache_key, ttl_seconds=ttl)
        if cached is not MISS:
            observability.incr("condense_cache_hit")
            return cached
        observability.incr("condense_cache_miss")
    started = time.perf_counter()
    try:
        out = await _chat(
            [{"role": "user", "content": prompt}],
            temperature=_CONDENSE_TEMPERATURE, max_tokens=_CONDENSE_MAX_TOKENS,
        )
    except GenerationUnavailable:
        return None  # graceful: retrieval proceeds on the raw question (never cached)
    finally:
        observability.log_stage("condense", time.perf_counter() - started)
    out = (out or "").strip()
    result = out if out and out != question.strip() else None
    if use_cache:
        _CONDENSE_CACHE.set(
            cache_key,
            result,
            ttl_seconds=ttl,
            max_entries=int(getattr(config, "CONDENSE_CACHE_MAX_ENTRIES", 128)),
        )
    return result


async def _mock_events(
    question: str,
    agent_mode: str,
    student_facts: Optional[dict] = None,
) -> AsyncIterator[Event]:
    """Stable keyword-mock fallback (remote retrieval unavailable/disabled).

    Phase 7.4: every event carries ``mock: True`` so the UI banner and the
    per-question result records can never mistake these for real answers.
    Saved memory is still surfaced (the mock responder prefixes it) so the
    demo shows the same personalisation signal as the real pipeline.
    """
    from services import rag_service  # deferred → avoids circular import

    mock = rag_service._mock_answer(question, agent_mode, student_facts=student_facts)
    yield ("meta", {"sources": mock["sources"], "agent_steps": mock.get("agent_steps"),
                    "mock": True})
    yield ("token", mock["answer"])
    yield ("final", {"answer": mock["answer"], "mock": True})


async def _router_events(
    route: str,
    question: str,
    *,
    structured_mode: str,
    retrieval: Optional[dict] = None,
) -> AsyncIterator[Event]:
    """Emit a deterministic pre-router turn — no retrieval, no LLM."""
    decision = query_router.decision_for_route(route)
    prompt_meta = (
        pp.structured_prompt_metadata()
        if structured_mode == "enforce"
        else pp.prompt_metadata()
    )
    observability.incr("router_{}".format(route))
    router_meta = {"route": route, "version": query_router.ROUTER_VERSION}
    yield (
        "meta",
        {
            "sources": [],
            "agent_steps": None,
            "mock": False,
            "retrieval": retrieval or {"router": route},
            "prompt": prompt_meta,
            "router": router_meta,
        },
    )
    yield ("token", decision.answer_markdown)
    yield (
        "final",
        {
            "answer": decision.answer_markdown,
            "sources": [],
            "mock": False,
            "policy": query_router.policy_metadata(decision),
            "prompt": prompt_meta,
            "truncated": False,
            "finish_reason": None,
            "usage": {
                "prompt_tokens": token_budget.estimate_tokens(question),
                "completion_tokens": token_budget.estimate_tokens(
                    decision.answer_markdown
                ),
                "model": "deterministic-router",
                "estimated": True,
            },
            "router": router_meta,
        },
    )


def _node_aware_settings() -> Tuple[bool, int, bool, float, str]:
    return (
        bool(getattr(config, "NODE_AWARE_RETRIEVAL", False)),
        max(1, int(getattr(config, "NODE_AWARE_POOL_K", 24) or 24)),
        bool(getattr(config, "NODE_AWARE_PATH_CONTEXT", True)),
        float(getattr(config, "NODE_AWARE_BOOST_ALPHA", 0.0) or 0.0),
        str(getattr(config, "NODE_AWARE_DEDUP", "none") or "none").strip().lower(),
    )


def _adaptive_rerank_plan(decision: query_router.ComplexityDecision) -> Dict[str, Any]:
    """Resolve the env-driven adaptive rerank budget for one turn.

    When ``ADAPTIVE_RERANK_ENABLED`` is off the plan stays disabled and the
    fixed Phase-2 pools are used unchanged.  The returned dict is also safe to
    log / persist in ``retrieval_meta``.
    """
    enabled = bool(getattr(config, "ADAPTIVE_RERANK_ENABLED", False))
    simple_k = max(1, int(getattr(config, "RERANK_SIMPLE_POOL_K", 8) or 8))
    normal_k = max(1, int(getattr(config, "RERANK_NORMAL_POOL_K", 12) or 12))
    complex_k = max(1, int(getattr(config, "RERANK_COMPLEX_POOL_K", 16) or 16))
    dual_per_arm = max(
        1, int(getattr(config, "RERANK_DUAL_MAX_PER_ARM", 8) or 8)
    )
    followup_self_k = max(
        1, int(getattr(config, "RERANK_FOLLOWUP_SELF_POOL_K", 9) or 9)
    )
    if decision.history_dependency == "self_contained":
        single_pool_k = followup_self_k
    elif decision.complexity == "simple":
        single_pool_k = simple_k
    elif decision.complexity == "normal":
        single_pool_k = normal_k
    else:
        single_pool_k = complex_k
    return {
        "enabled": enabled,
        "complexity": decision.complexity,
        "reasons": list(decision.reasons),
        "table_intent": bool(decision.table_intent),
        "history_dependency": decision.history_dependency,
        "single_pool_k": single_pool_k,
        "dual_per_arm_k": dual_per_arm,
        "single_queries": 1,
        "dual_queries": 2,
        "two_stage": bool(
            enabled and getattr(config, "ADAPTIVE_RERANK_TWO_STAGE_ENABLED", False)
        ),
    }


def _attach_rerank_meta(
    meta: Optional[Dict[str, Any]],
    decision: query_router.ComplexityDecision,
    plan: Dict[str, Any],
    *,
    pool_size: Optional[int] = None,
    queries: Optional[int] = None,
    elapsed_s: Optional[float] = None,
    status: Optional[str] = None,
    mode: Optional[str] = None,
) -> Dict[str, Any]:
    """Add deterministic decision + rerank budget telemetry to retrieval_meta."""
    out = dict(meta or {})
    out.update(
        {
            "complexity": decision.complexity,
            "complexity_reasons": list(decision.reasons),
            "table_intent": bool(decision.table_intent),
            "history_dependency": decision.history_dependency,
            "adaptive_rerank": bool(plan.get("enabled")),
        }
    )
    if pool_size is not None:
        out["rerank_pool"] = int(pool_size)
    if queries is not None:
        out["rerank_queries"] = int(queries)
    if elapsed_s is not None:
        out["rerank_ms"] = round(max(0.0, float(elapsed_s)) * 1000.0, 1)
    if status is not None:
        out["rerank_status"] = str(status)
    budget: Dict[str, Any] = {
        "mode": (
            ("adaptive" if plan.get("enabled") else "fixed")
            if mode is None
            else mode
        ),
        "complexity": decision.complexity,
        "reasons": list(decision.reasons),
        "pool_k": plan.get("single_pool_k"),
        "dual_per_arm_k": plan.get("dual_per_arm_k"),
        "queries": queries,
    }
    if plan.get("two_stage"):
        budget["two_stage"] = True
    out["rerank_budget"] = budget
    return out


async def _node_rerank_score_list(
    question: str,
    sources: List[Dict[str, Any]],
    *,
    path_context: bool,
) -> List[float]:
    """Call the remote cross-encoder once and return raw scores per source."""
    if not sources:
        return []
    passages = [
        node_rerank.build_passage(source, path_context=path_context)
        for source in sources
    ]
    rerank_question = query_expansion.expand_search_query(question)
    data = await rag_remote.rerank([rerank_question], passages)
    matrix = data.get("scores") or []
    if not matrix or len(matrix[0]) != len(sources):
        raise rag_remote.RemoteUnavailable("malformed /rerank response")
    return [float(value) for value in matrix[0]]


async def _node_rerank_candidates(
    question: str,
    sources: List[Dict[str, Any]],
    *,
    top_k: int,
    path_context: bool,
    alpha: float,
    dedup_mode: str,
) -> Tuple[List[Dict[str, Any]], str]:
    """Rank a candidate list with the remote cross-encoder (Phase 2 helper)."""
    if not sources:
        return [], "empty"
    try:
        scores = await _node_rerank_score_list(
            question, sources, path_context=path_context
        )
        selected = node_rerank.rank_sources(
            question,
            sources,
            scores,
            alpha=alpha,
            top_k=top_k,
            dedup_mode=dedup_mode,
        )
        return selected, "rerank"
    except rag_remote.RemoteUnavailable as exc:
        logger.warning(
            "node-aware /rerank unavailable — using hybrid order for this turn: %s",
            exc,
        )
        return list(sources[:top_k]), "fallback_hybrid"


async def _node_aware_single_evidence(
    question: str,
    *,
    per_search_budget: int,
    rerank_k: int,
    student_facts: Optional[dict],
    adaptive_plan: Optional[Dict[str, Any]] = None,
    decision: Optional[query_router.ComplexityDecision] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Node-aware single-turn retrieval: deep hybrid pool → path-aware rerank."""
    from services import rag_service  # deferred → avoids circular import

    _enabled, pool_k, path_context, alpha, dedup_mode = _node_aware_settings()
    two_stage = bool(
        adaptive_plan
        and adaptive_plan.get("enabled")
        and adaptive_plan.get("two_stage")
    )
    complex_pool_k = max(1, int(getattr(config, "RERANK_COMPLEX_POOL_K", 20) or 20))
    if adaptive_plan and adaptive_plan.get("enabled"):
        target_pool = max(1, int(adaptive_plan.get("single_pool_k") or 8))
        # Two-stage screening fetches the complex-depth pool upfront (the
        # hybrid retriever already pulls the same dense/sparse depth), then
        # scores a small prefix first and only expands on uncertainty.
        cap_pool = max(target_pool, complex_pool_k) if two_stage else target_pool
        search_k = max(rerank_k, cap_pool)
    else:
        target_pool = None
        cap_pool = None
        search_k = max(per_search_budget, pool_k, rerank_k)
    primary, _steps, retrieval_meta = await rag_service._search_real(
        question,
        "rag",
        top_k=search_k,
        student_facts=student_facts,
        rerank=False,
    )
    candidates = list(primary or [])
    if cap_pool is not None:
        # Hard cap the rerank candidate list to the adaptive budget.
        candidates = candidates[:cap_pool]
    meta = dict(retrieval_meta or {})
    meta.update(
        {
            "node_aware": True,
            "node_aware_pool_k": search_k,
            "node_aware_candidates": len(candidates),
        }
    )
    if decision is not None and adaptive_plan is not None:
        meta = _attach_rerank_meta(
            meta,
            decision,
            adaptive_plan,
            pool_size=len(candidates) if not two_stage else min(
                len(candidates),
                max(1, int(getattr(config, "RERANK_TWO_STAGE_SCREEN_K", 6) or 6)),
            ),
            queries=1,
            mode="adaptive" if adaptive_plan.get("enabled") else "fixed",
        )

    rerank_started = time.perf_counter()
    two_stage_decision: Optional[str] = None
    rerank_pool_used = len(candidates)
    selected: List[Dict[str, Any]]
    status: str
    if two_stage and candidates:
        screen_k = min(
            len(candidates),
            max(1, int(getattr(config, "RERANK_TWO_STAGE_SCREEN_K", 6) or 6)),
        )
        screen_sources = candidates[:screen_k]
        try:
            scores = await _node_rerank_score_list(
                question, screen_sources, path_context=path_context
            )
            ordered = sorted(scores, reverse=True)
            top_score = ordered[0] if ordered else 0.0
            second_score = ordered[1] if len(ordered) > 1 else 0.0
            gap = top_score - second_score
            high = float(getattr(config, "RERANK_TWO_STAGE_HIGH_SCORE", 0.85))
            min_gap = float(getattr(config, "RERANK_TWO_STAGE_GAP", 0.12))
            if top_score >= high and gap >= min_gap:
                used_sources = screen_sources
                two_stage_decision = "short_circuit"
            else:
                rest = candidates[screen_k:]
                if rest:
                    scores = scores + await _node_rerank_score_list(
                        question, rest, path_context=path_context
                    )
                used_sources = candidates
                two_stage_decision = "expanded"
            rerank_pool_used = len(used_sources)
            selected = node_rerank.rank_sources(
                question,
                used_sources,
                scores,
                alpha=alpha,
                top_k=rerank_k,
                dedup_mode=dedup_mode,
            )
            status = "rerank"
        except rag_remote.RemoteUnavailable as exc:
            logger.warning(
                "node-aware /rerank unavailable — using hybrid order for this turn: %s",
                exc,
            )
            rerank_pool_used = len(screen_sources)
            two_stage_decision = "fallback_hybrid"
            selected = list(screen_sources[:rerank_k])
            status = "fallback_hybrid"
    else:
        selected, status = await _node_rerank_candidates(
            question,
            candidates,
            top_k=rerank_k,
            path_context=path_context,
            alpha=alpha,
            dedup_mode=dedup_mode,
        )
    rerank_elapsed = time.perf_counter() - rerank_started
    meta["node_aware_rerank"] = status
    if two_stage_decision:
        meta["rerank_two_stage"] = two_stage_decision
    if decision is not None and adaptive_plan is not None:
        meta = _attach_rerank_meta(
            meta,
            decision,
            adaptive_plan,
            pool_size=rerank_pool_used,
            queries=1,
            elapsed_s=rerank_elapsed,
            status=status,
            mode="adaptive" if adaptive_plan.get("enabled") else "fixed",
        )
        if two_stage_decision:
            meta["rerank_two_stage"] = two_stage_decision
            meta["rerank_budget"]["two_stage_decision"] = two_stage_decision
        observability.log_stage(
            "rerank",
            rerank_elapsed,
            pool=rerank_pool_used,
            queries=1,
            complexity=decision.complexity,
            adaptive=bool(adaptive_plan.get("enabled")),
            status=status,
            two_stage=two_stage_decision,
        )
    else:
        meta["rerank_pool"] = rerank_pool_used
        meta["rerank_queries"] = 1
        meta["rerank_ms"] = round(rerank_elapsed * 1000.0, 1)
        meta["rerank_status"] = status
        observability.log_stage(
            "rerank",
            rerank_elapsed,
            pool=rerank_pool_used,
            queries=1,
            status=status,
        )
    return selected, meta


async def collect_evidence(
    question: str,
    history: List[Dict[str, str]],
    student_facts: Optional[dict] = None,
) -> Dict[str, Any]:
    """Dual retrieval + anchored cross-reranking → the final evidence set.

    The approved station-2 algorithm (shared by the live pipeline AND the
    acceptance runner):
      1. condense-if-history (pinned temp 0, graceful)
      2. PARALLEL dual search, per-search budget = settings.retrieval_top_k
         (primary via rag_service._search_real → boot_id resync preserved)
      3. dedupe by chunk identity → candidate pool + provenance
      4. ONE batched /rerank call scoring the pool against BOTH queries →
         Anchored Cross-Reranking  S = α·σ_raw + (1−α)·σ_condensed
      5. fallback: /rerank unavailable → CW-RRF rank fusion (VISIBLY recorded)
      6. evidence-density cut: top-min(rerank_k, |{S ≥ τ}|) — never padded

    Returns ``{"sources", "condensed", "fusion", "pool_size"}`` where
    ``fusion`` ∈ {"single", "anchored", "rrf"}.
    Raises rag_remote.RemoteUnavailable when the PRIMARY search fails.
    """
    from services import rag_service  # deferred → avoids circular import

    settings = settings_service.load_settings()
    per_search_budget = max(1, int(settings.get("retrieval_top_k", 8)))
    rerank_k = max(1, int(settings.get("rerank_top_k", 4)))

    # Deterministic complexity decision (no LLM): drives the adaptive rerank
    # budget when enabled, and is always recorded for observability.
    complexity_decision = query_router.classify_rerank_complexity(question, history)
    adaptive_plan = _adaptive_rerank_plan(complexity_decision)
    adaptive_on = bool(adaptive_plan.get("enabled"))
    node_aware, node_pool_k, node_path_context, node_boost_alpha, node_dedup = (
        _node_aware_settings()
    )

    # A self-contained follow-up needs no condensation / dual arm: one search
    # arm + one rerank query on the small follow-up budget (8-10 candidates).
    history_for_condense = history
    if adaptive_on and complexity_decision.history_dependency == "self_contained":
        history_for_condense = []
    followup_single_arm = bool(
        adaptive_on
        and node_aware
        and history_for_condense
        and complexity_decision.history_dependency == "dependent"
        and getattr(config, "ADAPTIVE_FOLLOWUP_SINGLE_ARM", False)
        and query_router.is_elliptical_followup(question)
    )
    overlap_condense = bool(
        history_for_condense
        and getattr(config, "ADAPTIVE_FOLLOWUP_OVERLAP_CONDENSE", False)
    )
    if adaptive_on:
        dual_search_k = max(
            rerank_k, int(adaptive_plan.get("dual_per_arm_k") or 8)
        )
    else:
        dual_search_k = (
            max(per_search_budget, node_pool_k) if node_aware else per_search_budget
        )

    # Start the raw-arm search concurrently with the condensation LLM call on
    # dual-arm follow-ups (same queries/candidates, lower wall-clock time).
    raw_prefetch_task: Optional[Any] = None
    if overlap_condense and not followup_single_arm:
        raw_prefetch_task = asyncio.create_task(
            rag_service._search_real(
                question,
                "rag",
                top_k=dual_search_k,
                student_facts=student_facts,
                rerank=config.DUAL_RETRIEVAL_ENGINE_RERANK,
            )
        )
    try:
        condensed = (
            await _condense(question, history_for_condense)
            if history_for_condense
            else None
        )
    except BaseException:
        if raw_prefetch_task is not None:
            if not raw_prefetch_task.done():
                raw_prefetch_task.cancel()
            try:
                await raw_prefetch_task
            except BaseException:
                pass
        raise

    def _expand_curriculum(
        selected: List[Dict[str, Any]],
        retrieval_meta: Optional[Dict[str, Any]],
    ) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        expanded, meta = curriculum_service.expand_sources(
            question, selected, history=history
        )
        if meta:
            retrieval_meta = dict(retrieval_meta or {})
            retrieval_meta["curriculum_expand"] = meta
        return expanded, retrieval_meta

    if followup_single_arm and condensed is not None:
        # Elliptical dependent follow-up: the condensed query is the standalone
        # information-bearing query; retrieve + rerank once on the small pool.
        branch_plan = dict(adaptive_plan)
        branch_plan["single_pool_k"] = max(
            1, int(getattr(config, "RERANK_FOLLOWUP_SINGLE_POOL_K", 9) or 9)
        )
        selected, retrieval_meta = await _node_aware_single_evidence(
            condensed,
            per_search_budget=per_search_budget,
            rerank_k=rerank_k,
            student_facts=student_facts,
            adaptive_plan=branch_plan,
            decision=complexity_decision,
        )
        retrieval_meta = dict(retrieval_meta or {})
        retrieval_meta["followup_mode"] = "condensed_single"
        retrieval_meta["retrieval_query"] = "condensed"
        retrieval_meta["condense_overlapped"] = False
        selected, retrieval_meta = _expand_curriculum(selected, retrieval_meta)
        return {
            "sources": selected,
            "condensed": condensed,
            "fusion": "single",
            "pool_size": int(
                retrieval_meta.get("node_aware_candidates", len(selected))
            ),
            "retrieval": retrieval_meta,
        }

    if condensed is None:
        if raw_prefetch_task is not None:
            if not raw_prefetch_task.done():
                raw_prefetch_task.cancel()
            try:
                await raw_prefetch_task
            except (asyncio.CancelledError, Exception):
                pass
            raw_prefetch_task = None
        if node_aware:
            selected, retrieval_meta = await _node_aware_single_evidence(
                question,
                per_search_budget=per_search_budget,
                rerank_k=rerank_k,
                student_facts=student_facts,
                adaptive_plan=adaptive_plan,
                decision=complexity_decision,
            )
            if isinstance(retrieval_meta, dict):
                retrieval_meta = dict(retrieval_meta)
                retrieval_meta.setdefault(
                    "followup_mode",
                    (
                        "self_contained_single"
                        if complexity_decision.history_dependency
                        == "self_contained"
                        else "single"
                    ),
                )
            selected, retrieval_meta = _expand_curriculum(selected, retrieval_meta)
            return {
                "sources": selected,
                "condensed": None,
                "fusion": "single",
                "pool_size": int(
                    (retrieval_meta or {}).get(
                        "node_aware_candidates", len(selected)
                    )
                ),
                "retrieval": retrieval_meta,
            }
        # Single-arm turn: the engine's own reranked cut IS the evidence set;
        # apply the same quality floor + final cap.
        primary, _steps, retrieval_meta = await rag_service._search_real(
            question, "rag", top_k=per_search_budget, student_facts=student_facts
        )
        qualified = [s for s in primary if float(s.get("score") or 0.0) >= fusion.TAU]
        selected, retrieval_meta = _expand_curriculum(
            qualified[:rerank_k], retrieval_meta
        )
        if isinstance(retrieval_meta, dict):
            retrieval_meta = _attach_rerank_meta(
                retrieval_meta,
                complexity_decision,
                adaptive_plan,
                mode="fixed" if not node_aware else None,
            )
        return {
            "sources": selected,
            "condensed": None,
            "fusion": "single",
            "pool_size": len(primary),
            "retrieval": retrieval_meta,
        }

    logger.info("v2 condense: %r -> %r", question, condensed)

    # Dependent follow-up / condensed turn: dual-arm budget is capped per arm
    # (8+8 by default) while keeping the two anchored queries.
    search_k = dual_search_k

    # 2) parallel dual search (raw arm is authoritative; condensed arm optional)
    async def _search_condensed():
        started = time.perf_counter()
        sources, _steps, _meta = await rag_service._search_real(
            condensed,
            "rag",
            top_k=search_k,
            student_facts=student_facts,
            rerank=config.DUAL_RETRIEVAL_ENGINE_RERANK,
        )
        observability.log_stage(
            "search.condensed", time.perf_counter() - started,
            top_k=search_k,
        )
        return sources

    overlap_used = raw_prefetch_task is not None
    primary_task = (
        raw_prefetch_task
        if raw_prefetch_task is not None
        else rag_service._search_real(
            question, "rag", top_k=search_k, student_facts=student_facts,
            rerank=config.DUAL_RETRIEVAL_ENGINE_RERANK,
        )
    )
    results = await asyncio.gather(
        primary_task, _search_condensed(), return_exceptions=True
    )

    if isinstance(results[0], Exception):
        raise results[0]  # primary arm down → caller falls back to mock
    primary, _primary_steps, retrieval_meta = results[0]

    if isinstance(results[1], Exception):
        system_events.record(
            "search_condensed_failed",
            "بازوی جستجوی پرسشِ بازنویسی‌شده در بازیابی دوگانه ناموفق بود؛ "
            "این نوبت فقط با پرسش خام بازیابی شد.",
        )
        secondary: List[Dict[str, Any]] = []
    else:
        secondary = results[1]

    # 3) dedupe + provenance
    pool, ann = fusion.dedupe(primary, secondary)
    if adaptive_on:
        # Dependent follow-up dual-arm cap: max 2 * per-arm (8+8 default).
        max_dual_pool = max(
            1, int(adaptive_plan.get("dual_per_arm_k") or 8) * 2
        )
        if len(pool) > max_dual_pool:
            pool = pool[:max_dual_pool]
            ann = ann[:max_dual_pool]

    # 4) anchored cross-reranking (one batched call), 5) CW-RRF fallback
    rerank_elapsed: Optional[float] = None
    rerank_status: Optional[str] = None
    rerank_queries_used = 0
    rerank_pool_used = 0
    if secondary:
        rerank_pool_used = len(pool)
        rerank_queries_used = 2
        rerank_started = time.perf_counter()
        try:
            if node_aware:
                passages = [
                    node_rerank.build_passage(s, path_context=node_path_context)
                    for s in pool
                ]
            else:
                passages = [s.get("excerpt") or "" for s in pool]
            data = await rag_remote.rerank(
                [
                    query_expansion.expand_search_query(question),
                    query_expansion.expand_search_query(condensed),
                ],
                passages,
            )
            rerank_elapsed = time.perf_counter() - rerank_started
            observability.log_stage(
                "rerank",
                rerank_elapsed,
                pool=len(pool),
                queries=2,
                complexity=complexity_decision.complexity,
                adaptive=adaptive_on,
                status="rerank",
            )
            matrix = data.get("scores") or []
            if len(matrix) != 2 or any(len(row) != len(pool) for row in matrix):
                raise rag_remote.RemoteUnavailable("malformed /rerank response")
            boosts = None
            dedup_mode = "none"
            if node_aware:
                dedup_mode = node_dedup
                if node_boost_alpha:
                    intent = node_rerank.extract_node_intent(question)
                    boosts = [
                        node_boost_alpha * node_rerank.node_match_score(s, intent)
                        for s in pool
                    ]
            selected = fusion.anchored_select(
                pool,
                ann,
                matrix[0],
                matrix[1],
                rerank_k,
                boosts=boosts,
                dedup_mode=dedup_mode,
            )
            rerank_label = (
                "rerank+node" if node_aware and node_boost_alpha else "rerank"
            )
            for item in selected:
                item["retriever"] = rerank_label
            mode = "anchored"
            rerank_status = "rerank"
        except rag_remote.RemoteUnavailable as exc:
            rerank_elapsed = time.perf_counter() - rerank_started
            rerank_status = "fallback_rrf"
            observability.log_stage(
                "rerank",
                rerank_elapsed,
                pool=len(pool),
                queries=2,
                complexity=complexity_decision.complexity,
                adaptive=adaptive_on,
                status="fallback_rrf",
            )
            system_events.record(
                "rerank_fallback_rrf",
                "سطح دومِ هم‌جوشی (بازرتبه‌بندی متقاطع /rerank) در دسترس نبود — "
                "به هم‌جوشی رتبه‌ای CW-RRF سقوط کرد. اگر موتور Kaggle به‌روز است، "
                "وضعیت بازرتبه‌بند را بررسی کنید. جزئیات: {}".format(exc),
            )
            selected = fusion.rrf_select(pool, ann, rerank_k)
            mode = "rrf"
    else:
        # No second arm → effectively single-list; floor + cap on own scores.
        if node_aware:
            rerank_pool_used = len(primary)
            rerank_queries_used = 1
            rerank_started = time.perf_counter()
            selected, status = await _node_rerank_candidates(
                question,
                primary,
                top_k=rerank_k,
                path_context=node_path_context,
                alpha=node_boost_alpha,
                dedup_mode=node_dedup,
            )
            rerank_elapsed = time.perf_counter() - rerank_started
            rerank_status = status
            observability.log_stage(
                "rerank",
                rerank_elapsed,
                pool=len(primary),
                queries=1,
                complexity=complexity_decision.complexity,
                adaptive=adaptive_on,
                status=status,
            )
            if isinstance(retrieval_meta, dict):
                retrieval_meta = dict(retrieval_meta)
                retrieval_meta["node_aware"] = True
                retrieval_meta["node_aware_rerank"] = status
        else:
            selected = [
                s for s in primary if float(s.get("score") or 0.0) >= fusion.TAU
            ][:rerank_k]
        mode = "single"

    if isinstance(retrieval_meta, dict):
        retrieval_meta = dict(retrieval_meta)
        if node_aware:
            retrieval_meta.setdefault("node_aware", True)
            retrieval_meta.setdefault("node_aware_pool_k", search_k)
            if mode == "anchored":
                retrieval_meta.setdefault("node_aware_rerank", "rerank")
            elif mode == "rrf":
                retrieval_meta.setdefault("node_aware_rerank", "fallback_rrf")
        retrieval_meta = _attach_rerank_meta(
            retrieval_meta,
            complexity_decision,
            adaptive_plan,
            pool_size=rerank_pool_used or len(pool),
            queries=rerank_queries_used,
            elapsed_s=rerank_elapsed,
            status=rerank_status,
            mode="adaptive" if adaptive_on else "fixed",
        )
        retrieval_meta["followup_mode"] = (
            "dual_anchored" if mode == "anchored" else "dual_fallback"
        )
        retrieval_meta["condense_overlapped"] = bool(overlap_used)
    selected, retrieval_meta = _expand_curriculum(selected, retrieval_meta)
    return {
        "sources": selected,
        "condensed": condensed,
        "fusion": mode,
        "pool_size": len(pool),
        "retrieval": retrieval_meta,
    }


def _facts_as_prompt_list(student_facts: Optional[dict]) -> Optional[List[Dict[str, Any]]]:
    """Convert the router's ``{key: value}`` memory dict to the prompt shape.

    ``policy_prompt.build_policy_messages`` expects a list of
    ``{"key", "value", "source"}`` records; empty values are dropped so a blank
    profile field never renders as a dangling bullet.
    """
    if not student_facts:
        return None
    facts = [
        {"key": str(key), "value": str(value), "source": "declared"}
        for key, value in student_facts.items()
        if str(value).strip()
    ]
    return facts or None


async def _maybe_verify_citations(
    answer: str, sources: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """PE-T31 log-only verifier; never edits the answer or citations."""
    mode = str(getattr(config, "CITATION_VERIFIER_MODE", "off")).lower()
    if mode != "log":
        return None
    verifier = cv.get_verifier(mode)
    if verifier is None:
        return None
    result = await cv.verify_answer(answer, sources, verifier=verifier)
    system_events.record("citation_verification", cv.summary_message(result))
    return result


async def answer_events(
    question: str,
    session_id: int,
    agent_mode: str = "rag",
    student_facts: Optional[dict] = None,
    *,
    stream: bool = True,
    history: Optional[List[Dict[str, str]]] = None,
    settings: Optional[dict] = None,
) -> AsyncIterator[Event]:
    """The v2 evidence-first turn. Same event contract as the stable pipeline.

    ``history`` is preloaded by the caller (short Session, then released), so
    this pipeline never queries the app DB during retrieval/generation.
    ``student_facts`` is the student's declared profile memory
    (``{key: value}``) loaded by ``routers/chat.py``.  It is injected into the
    policy prompt as personalisation context; every legal claim must still be
    grounded in the numbered sources.
    """
    from services import rag_service  # stable helpers (search/boot-resync, mock)

    # 0) short-term memory supplied by the turn context (no DB here)
    raw_history = list(history or [])
    # Self-contained questions do not carry prior turns into retrieval
    # condensation or the policy prompt; short/referential follow-ups do.
    history = policy_history(question, raw_history)
    structured_mode = str(getattr(config, "STRUCTURED_POLICY_MODE", "shadow")).lower()
    if structured_mode not in ("off", "shadow", "enforce"):
        structured_mode = "shadow"

    # C4: deterministic pre-router (empty / social / clearly off-topic).
    router_mode = str(
        getattr(config, "DETERMINISTIC_ROUTER_MODE", "enforce")
    ).strip().lower()
    if router_mode not in ("off", "shadow", "enforce"):
        router_mode = "enforce"
    pre_route = query_router.resolve_route(question, router_mode)
    if pre_route and router_mode == "enforce":
        async for event in _router_events(
            pre_route,
            question,
            structured_mode=structured_mode,
        ):
            yield event
        return
    if pre_route and router_mode == "shadow":
        logger.info("C4 router shadow: %s", pre_route)

    # 1) standalone demo parity: no remote configured → keyword mock
    if not rag_remote.is_enabled():
        async for event in _mock_events(question, agent_mode, student_facts):
            yield event
        return

    # 2) station 2 — dual retrieval + anchored cross-reranking (shared with
    #    the acceptance runner; see collect_evidence for the algorithm).
    try:
        # With adaptive reranking enabled, let collect_evidence see the raw
        # history so its deterministic classifier can distinguish a
        # self-contained follow-up (single arm) from a dependent one (dual).
        evidence_history = (
            raw_history
            if getattr(config, "ADAPTIVE_RERANK_ENABLED", False)
            else history
        )
        evidence = await collect_evidence(
            question, evidence_history, student_facts=student_facts
        )
    except rag_remote.RemoteUnavailable:
        system_events.record(
            "engine_unreachable_mock",
            "موتور بازیابی (Kaggle) در دسترس نبود — پاسخ این نوبت از حالت "
            "نمایشی (mock) سرو شد. تونل ngrok و سرور موتور را بررسی کنید.",
            level="error",
        )
        async for event in _mock_events(question, agent_mode, student_facts):
            yield event
        return
    sources = evidence["sources"]

    # C4: zero sources is a deterministic decline — never spend an LLM call.
    no_source_route = query_router.classify_no_source(sources)
    if no_source_route and router_mode == "enforce":
        async for event in _router_events(
            no_source_route,
            question,
            structured_mode=structured_mode,
            retrieval=evidence.get("retrieval"),
        ):
            yield event
        return
    if no_source_route and router_mode == "shadow":
        logger.info("C4 router shadow: no_source")

    # 3) meta first — sources intentionally EMPTY (cited-only set is revealed
    #    on `final`, so weak/uncited retrievals are never rendered).
    #    Phase 7.4: ``mock: False`` — real retrieval ran for this turn.
    yield (
        "meta",
        {
            "sources": [],
            "agent_steps": None,
            "mock": False,
            "retrieval": evidence.get("retrieval"),
            "prompt": (
                pp.structured_prompt_metadata()
                if structured_mode == "enforce"
                else pp.prompt_metadata()
            ),
        },
    )

    # 4) single streamed policy call (system/user split). Temperature is the
    #    admin panel's live setting (recommended 0 — see the settings hint).
    if structured_mode == "enforce":
        messages, kept = pp.build_structured_policy_messages(
            question,
            sources,
            history=history,
            summary="",
            student_facts=_facts_as_prompt_list(student_facts),
        )
    else:
        messages, kept = pp.build_policy_messages(
            question,
            sources,
            history=history,
            summary="",
            student_facts=_facts_as_prompt_list(student_facts),
        )
    settings = settings_service.load_settings()
    max_tokens = int(settings.get("max_tokens", 1024))
    max_tokens = min(max_tokens, int(config.CHAT_MAX_OUTPUT_TOKENS))
    temperature = float(settings.get("temperature", 0.0))
    prompt_tokens = token_budget.estimate_tokens(
        "\n".join(str(message.get("content") or "") for message in messages)
    )
    finish_state: Dict[str, Any] = {}

    # PE-T20 enforce: JSON-only call + deterministic enforcement. Shadow/off
    # continue with the legacy free-text streaming path below.
    if structured_mode == "enforce":
        gen_started = time.perf_counter()
        decision = None
        try:
            raw = await _chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                finish_state=finish_state,
            )
            decision = pd.parse_policy_decision(raw, kept, question)
            if decision.degraded:
                repair_messages = list(messages) + [
                    {"role": "assistant", "content": raw or ""},
                    {"role": "user", "content": pd.REPAIR_INSTRUCTION},
                ]
                repaired_raw = await _chat(
                    repair_messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    finish_state=finish_state,
                )
                repaired = pd.parse_policy_decision(repaired_raw, kept, question)
                if not repaired.degraded:
                    decision = repaired
        except GenerationUnavailable as exc:
            system_events.record(
                "generation_offline",
                "سرویس تولید پاسخ (LLM) در دسترس نبود؛ مسیر enforce به fallback "
                "امن منتقل شد. جزئیات: {}".format(exc),
                level="error",
            )
            decision = pd.safe_decline("generation_offline")

        if decision is None:
            decision = pd.safe_decline("structured_policy_empty")

        evidence_assessment = None
        evidence_mode = (
            "enforce" if _evidence_sufficiency_enabled(settings) else "off"
        )
        if evidence_mode == "enforce":
            evidence_assessment = await evidence.assess(question, sources)
        enforced = pd.enforce_policy_decision(
            decision,
            sources,
            min_confidence=float(
                getattr(config, "STRUCTURED_POLICY_MIN_CONFIDENCE", 0.6)
            ),
            missing_citation_action=getattr(
                config, "STRUCTURED_POLICY_MISSING_CITATION_ACTION", "clarify"
            ),
            question=question,
        )
        if evidence_mode == "enforce" and evidence_assessment is not None:
            enforced = evidence.apply_sufficiency(
                enforced,
                evidence_assessment,
                min_confidence=float(
                    getattr(config, "EVIDENCE_SUFFICIENCY_MIN_CONFIDENCE", 0.6)
                ),
            )
        pd.log_policy_decision(
            enforced,
            mode="enforce",
            policy_id=pp.STRUCTURED_PROMPT_ID,
            policy_version=pp.STRUCTURED_PROMPT_VERSION,
        )
        answer = enforced.answer_markdown
        cited = list(enforced.citations)
        shown = [dict(sources[i - 1]) for i in cited]
        answer = pp.renumber_citations(answer, cited)
        policy_meta = pd.policy_metadata(
            enforced,
            policy_version=pp.STRUCTURED_PROMPT_VERSION,
            mode="enforce",
        )
        if evidence_assessment is not None:
            policy_meta.update(
                {
                    "evidence_level": evidence_assessment.level,
                    "evidence_confidence": evidence_assessment.confidence,
                    "evidence_reason": evidence_assessment.reason,
                    "evidence_prompt": evidence.prompt_metadata(),
                }
            )
        finish_reason = finish_state.get("finish_reason")
        truncated = finish_reason in ("length", "max_tokens")
        if truncated:
            system_events.record(
                "generation_truncated",
                "پاسخ structured policy به سقف max_tokens رسید و ممکن است ناقص "
                "باشد. finish_reason={} max_tokens={}.".format(
                    finish_reason, max_tokens
                ),
            )
        observability.log_stage(
            "generation",
            time.perf_counter() - gen_started,
            kept_sources=kept,
            structured_mode="enforce",
        )
        verification = await _maybe_verify_citations(answer, shown)
        yield ("token", answer)
        final_payload = {
            "answer": answer,
            "sources": shown,
            "mock": False,
            "prompt": pp.structured_prompt_metadata(),
            "policy": policy_meta,
            "truncated": truncated,
            "finish_reason": finish_reason,
            "usage": token_budget.usage_payload(
                finish_state,
                prompt_estimate=prompt_tokens,
                answer=answer,
                model=config.LMSTUDIO_MODEL,
            ),
        }
        if verification is not None:
            final_payload["citation_verification"] = verification
        yield ("final", final_payload)
        return

    accumulated: List[str] = []
    got_any = False
    gen_started = time.perf_counter()

    async def _nonstream_or_fallback() -> str:
        """Reliable completion + offline notice when the model returns nothing."""
        try:
            text = await _chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                finish_state=finish_state,
            )
        except GenerationUnavailable as exc:
            system_events.record(
                "generation_offline",
                "سرویس تولید پاسخ (LLM) در دسترس نبود؛ تونل/سرور generation را "
                "بررسی کنید. جزئیات: {}".format(exc),
                level="error",
            )
            text = ""
        text = (text or "").strip()
        if text:
            return text
        system_events.record(
            "generation_empty",
            "مدل تولید پاسخ خروجی خالی برگرداند؛ پاسخ جایگزین همراه منابع نمایش داده شد.",
            level="error",
        )
        return (
            rag_service._offline_generation_answer(sources)
            if sources
            else rag_service.ERROR_MESSAGE
        )

    if not stream:
        text = await _nonstream_or_fallback()
        accumulated = [text]
        got_any = True
        yield ("token", text)
    else:
        try:
            async for tok in _stream_chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                finish_state=finish_state,
            ):
                got_any = True
                accumulated.append(tok)
                yield ("token", tok)
        except GenerationUnavailable as exc:
            if got_any:
                note = "\n\n> ⚠️ ارتباط با مدل تولید پاسخ وسط پاسخ‌دهی قطع شد."
                accumulated.append(note)
                yield ("token", note)
            else:
                system_events.record(
                    "generation_offline",
                    "سرویس تولید پاسخ (LLM) در دسترس نبود یا وسط پاسخ قطع شد؛ "
                    "تونل/سرور generation را بررسی کنید. جزئیات: {}".format(exc),
                    level="error",
                )

        if not got_any:
            # Concurrent SSE can end with HTTP 200 and zero tokens on some
            # LM Studio/ngrok setups; retry through the non-streaming endpoint
            # instead of showing the student a blank answer.
            observability.incr("stream_empty_fallback")
            logger.warning("v2 stream produced no tokens — retrying non-streaming.")
            text = await _nonstream_or_fallback()
            accumulated = [text]
            yield ("token", text)

    # 5) cited-only postprocess + renumbering: the filtered cards are numbered
    #    1..n, so the in-text markers are rewritten to match ([۴] → [۲] etc.).
    #    The renumbered full answer rides the `final` payload; chat.py forwards
    #    it on the `done` frame and the frontend swaps the streamed text.
    answer = "".join(accumulated)
    cited = pp.cited_indices(answer, kept)

    # PE-T20 shadow/log-only telemetry. It never edits the answer, citations or
    # source cards; it only records decision/confidence/version. `enforce`
    # returned above; `off` emits no policy metadata.
    policy_meta: Dict[str, Any] = {}
    if structured_mode == "shadow":
        try:
            decision = pd.shadow_decision(answer, question, kept)
            pd.log_policy_decision(
                decision,
                mode="shadow",
                policy_id=pp.PROMPT_ID,
                policy_version=pp.PROMPT_VERSION,
            )
            policy_meta = pd.policy_metadata(
                decision,
                policy_version=pp.PROMPT_VERSION,
                mode="shadow",
            )
            if _evidence_sufficiency_enabled(settings):
                assessment = await evidence.assess(question, kept)
                evidence_meta = {
                    "evidence_level": assessment.level,
                    "evidence_confidence": assessment.confidence,
                    "evidence_reason": assessment.reason,
                    "evidence_prompt": evidence.prompt_metadata(),
                }
                policy_meta.update(evidence_meta)
                enforced = evidence.apply_sufficiency(
                    decision,
                    assessment,
                    min_confidence=float(
                        getattr(config, "EVIDENCE_SUFFICIENCY_MIN_CONFIDENCE", 0.6)
                    ),
                )
                if (
                    enforced.decision != decision.decision
                    or enforced.answer_markdown != answer
                ):
                    answer = enforced.answer_markdown
                    cited = list(enforced.citations)
                    policy_meta = pd.policy_metadata(
                        enforced,
                        policy_version=pp.PROMPT_VERSION,
                        mode="shadow",
                    )
                    policy_meta.update(evidence_meta)
        except Exception:  # noqa: BLE001 — telemetry must never break the live turn
            logger.exception("structured policy telemetry failed; answer unchanged")

    shown = [dict(sources[i - 1]) for i in cited]
    answer = pp.renumber_citations(answer, cited)
    finish_reason = finish_state.get("finish_reason")
    truncated = finish_reason in ("length", "max_tokens")
    if truncated:
        system_events.record(
            "generation_truncated",
            "پاسخ مدل به سقف max_tokens رسید و ممکن است ناقص باشد. "
            "finish_reason={} max_tokens={}.".format(finish_reason, max_tokens),
        )
    observability.log_stage(
        "generation", time.perf_counter() - gen_started, kept_sources=kept
    )
    verification = await _maybe_verify_citations(answer, shown)
    final_payload = {
        "answer": answer,
        "sources": shown,
        "mock": False,
        "prompt": pp.prompt_metadata(),
        "policy": policy_meta,
        "truncated": truncated,
        "finish_reason": finish_reason,
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": token_budget.estimate_tokens(answer),
            "model": config.LMSTUDIO_MODEL,
            "estimated": True,
        },
    }
    if verification is not None:
        final_payload["citation_verification"] = verification
    yield ("final", final_payload)
