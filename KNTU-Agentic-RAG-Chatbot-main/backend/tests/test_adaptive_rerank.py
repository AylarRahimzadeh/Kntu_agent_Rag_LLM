# -*- coding: utf-8 -*-
"""Adaptive rerank budget: deterministic classifier + pipeline budget wiring."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agentic_v2 import pipeline  # noqa: E402
from services import observability, query_router, rag_remote, rag_service  # noqa: E402


def _source(index: int) -> dict:
    return {
        "chunk_id": f"c{index}",
        "doc_id": f"d{index}",
        "excerpt": f"متن {index}",
        "node_path": f"سند > ماده {index + 1}",
        "doc_name": "سند",
        "score": 1.0 - index * 0.01,
    }


def _adaptive(monkeypatch, **overrides):
    defaults = {
        "ADAPTIVE_RERANK_ENABLED": True,
        "ADAPTIVE_RERANK_TWO_STAGE_ENABLED": False,
        "NODE_AWARE_RETRIEVAL": True,
        "NODE_AWARE_POOL_K": 12,
        "NODE_AWARE_PATH_CONTEXT": True,
        "NODE_AWARE_BOOST_ALPHA": 0.0,
        "NODE_AWARE_DEDUP": "none",
        "RERANK_SIMPLE_POOL_K": 8,
        "RERANK_NORMAL_POOL_K": 12,
        "RERANK_COMPLEX_POOL_K": 20,
        "RERANK_DUAL_MAX_PER_ARM": 8,
        "RERANK_FOLLOWUP_SELF_POOL_K": 9,
    }
    defaults.update(overrides)
    for key, value in defaults.items():
        monkeypatch.setattr(pipeline.config, key, value, raising=False)
    monkeypatch.setattr(
        pipeline.settings_service,
        "load_settings",
        lambda: {"retrieval_top_k": 8, "rerank_top_k": 4},
    )


# ── classifier ───────────────────────────────────────────────────────────────


def test_classifier_simple_single_factual_question():
    decision = query_router.classify_rerank_complexity(
        "معدل ورود به دوره کهاد چقدره؟"
    )
    assert decision.complexity == "simple"
    assert decision.table_intent is False
    assert decision.reasons == ()
    assert decision.history_dependency == "none"


def test_classifier_complex_for_table_multi_part_and_conditionals():
    table = query_router.classify_rerank_complexity(
        "جمع واحدهای دروس تخصصی الزامی مشترک در این برنامه چند واحد است؟"
    )
    assert table.complexity == "complex"
    assert "table_like" in table.reasons

    multi = query_router.classify_rerank_complexity(
        "مدت مجاز تحصیل چقدر است و شرایط تمدید آن چیست؟"
    )
    assert multi.complexity == "complex"
    assert "multi_part" in multi.reasons

    cond = query_router.classify_rerank_complexity(
        "اگر در امتحان تقلب کنم چه نمره‌ای ثبت می‌شود؟"
    )
    assert cond.complexity == "complex"
    assert "conditional" in cond.reasons

    table_intent = query_router.classify_rerank_complexity(
        "جدول دروس کارشناسی را نشان بده"
    )
    assert table_intent.complexity == "complex"
    assert table_intent.table_intent is True
    assert "table_intent" in table_intent.reasons


def test_classifier_history_dependency_self_contained_vs_dependent():
    history = [{"role": "user", "content": "معدل ورود به دوره کهاد چقدره؟"}]
    self_contained = query_router.classify_rerank_complexity(
        "آیا برای ورود به دوره کهاد آزمون ورودی جداگانه برگزار می‌شود؟",
        history,
    )
    assert self_contained.history_dependency == "self_contained"
    dependent = query_router.classify_rerank_complexity("شرایطش چیه؟", history)
    assert dependent.history_dependency == "dependent"
    assert dependent.complexity == "complex"
    assert "followup_dependent" in dependent.reasons
    for followup in (
        "واحدهای تابستان هم جزوش حساب میشه؟",
        "نرخش برای دانشجوی ارشد چقدره؟",
        "بعد از موافقت چیکار باید بکنم؟",
    ):
        assert (
            query_router.classify_rerank_complexity(
                followup, history
            ).history_dependency
            == "dependent"
        )


# ── pipeline budget wiring ───────────────────────────────────────────────────


def test_adaptive_simple_uses_small_pool_and_one_query(monkeypatch):
    _adaptive(monkeypatch)
    search_calls: list[dict] = []
    rerank_calls: list[tuple] = []
    stage_calls: list[tuple] = []

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        search_calls.append({"question": question, "top_k": top_k, "rerank": rerank})
        return [_source(i) for i in range(16)], None, {"degree": None}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.1 + 0.01 * i for i in range(len(passages))]]}

    def fake_log_stage(stage, duration_s, **fields):
        stage_calls.append((stage, fields))

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)
    monkeypatch.setattr(observability, "log_stage", fake_log_stage)

    result = asyncio.run(pipeline.collect_evidence("معدل ورود به دوره کهاد چقدره؟", []))
    assert search_calls == [
        {"question": "معدل ورود به دوره کهاد چقدره؟", "top_k": 8, "rerank": False}
    ]
    assert len(rerank_calls) == 1
    queries, passages = rerank_calls[0]
    assert queries == ["معدل ورود به دوره کهاد چقدره؟ میانگین"]
    assert len(passages) == 8
    meta = result["retrieval"]
    assert meta["complexity"] == "simple"
    assert meta["rerank_pool"] == 8
    assert meta["rerank_queries"] == 1
    assert meta["rerank_ms"] >= 0
    assert meta["rerank_budget"]["mode"] == "adaptive"
    assert any(stage == "rerank" for stage, _ in stage_calls)


def test_adaptive_complex_uses_large_pool_and_one_query(monkeypatch):
    _adaptive(monkeypatch)
    search_calls: list[dict] = []
    rerank_calls: list[tuple] = []

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        search_calls.append({"top_k": top_k})
        return [_source(i) for i in range(20)], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.5] * len(passages)]}

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(
        pipeline.collect_evidence(
            "جمع واحدهای دروس تخصصی الزامی مشترک در این برنامه چند واحد است؟", []
        )
    )
    assert search_calls == [{"top_k": 20}]
    assert len(rerank_calls) == 1
    assert len(rerank_calls[0][0]) == 1
    assert len(rerank_calls[0][1]) == 20
    meta = result["retrieval"]
    assert meta["complexity"] == "complex"
    assert meta["rerank_pool"] == 20
    assert meta["rerank_queries"] == 1


def test_adaptive_dependent_followup_dual_arm_capped_8_plus_8(monkeypatch):
    _adaptive(monkeypatch)
    search_calls: list[dict] = []
    rerank_calls: list[tuple] = []

    async def fake_condense(question, history):
        return "شرایط ورود به دوره کهاد چیست"

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        search_calls.append({"question": question, "top_k": top_k})
        if question == "شرایطش چیه؟":
            return [_source(i) for i in range(top_k or 8)], None, {}
        return [_source(i + 20) for i in range(top_k or 8)], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.5] * len(passages), [0.4] * len(passages)]}

    monkeypatch.setattr(pipeline, "_condense", fake_condense)
    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(
        pipeline.collect_evidence(
            "شرایطش چیه؟", [{"role": "user", "content": "معدل ورود به دوره کهاد چقدره؟"}]
        )
    )
    assert [call["top_k"] for call in search_calls] == [8, 8]
    assert len(rerank_calls) == 1
    queries, passages = rerank_calls[0]
    assert len(queries) == 2
    assert queries[0] == "شرایطش چیه؟"
    assert len(passages) <= 16
    meta = result["retrieval"]
    assert meta["complexity"] == "complex"
    assert meta["history_dependency"] == "dependent"
    assert meta["rerank_pool"] <= 16
    assert meta["rerank_queries"] == 2
    assert meta["rerank_ms"] >= 0


def test_adaptive_self_contained_followup_skips_condense_and_uses_small_pool(monkeypatch):
    _adaptive(monkeypatch)
    search_calls: list[dict] = []
    rerank_calls: list[tuple] = []
    condense_calls: list[tuple] = []

    async def fake_condense(question, history):
        condense_calls.append((question, history))
        return "SHOULD NOT BE USED"

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        search_calls.append({"question": question, "top_k": top_k})
        return [_source(i) for i in range(16)], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.5] * len(passages)]}

    monkeypatch.setattr(pipeline, "_condense", fake_condense)
    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(
        pipeline.collect_evidence(
            "معدل ورود به دوره کهاد چقدره؟",
            [{"role": "user", "content": "سؤال قبلی درباره مرخصی"}],
        )
    )
    assert condense_calls == []
    assert search_calls == [
        {"question": "معدل ورود به دوره کهاد چقدره؟", "top_k": 9}
    ]
    assert len(rerank_calls) == 1
    assert len(rerank_calls[0][0]) == 1
    assert len(rerank_calls[0][1]) == 9
    meta = result["retrieval"]
    assert meta["history_dependency"] == "self_contained"
    assert meta["rerank_pool"] == 9
    assert meta["rerank_queries"] == 1
    assert result["fusion"] == "single"


def test_two_stage_short_circuits_when_top_score_is_confident(monkeypatch):
    _adaptive(
        monkeypatch,
        ADAPTIVE_RERANK_TWO_STAGE_ENABLED=True,
        RERANK_TWO_STAGE_SCREEN_K=2,
        RERANK_TWO_STAGE_HIGH_SCORE=0.85,
        RERANK_TWO_STAGE_GAP=0.12,
    )
    rerank_calls: list[int] = []

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        return [_source(i) for i in range(8)], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append(len(passages))
        return {"scores": [[0.95, 0.40] if len(passages) == 2 else [0.5] * len(passages)]}

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(pipeline.collect_evidence("معدل ورود به دوره کهاد چقدره؟", []))
    assert rerank_calls == [2]
    meta = result["retrieval"]
    assert meta["rerank_two_stage"] == "short_circuit"
    assert meta["rerank_pool"] == 2
    assert meta["rerank_budget"]["two_stage_decision"] == "short_circuit"


def test_two_stage_expands_when_scores_are_close(monkeypatch):
    _adaptive(
        monkeypatch,
        ADAPTIVE_RERANK_TWO_STAGE_ENABLED=True,
        RERANK_TWO_STAGE_SCREEN_K=2,
        RERANK_TWO_STAGE_HIGH_SCORE=0.85,
        RERANK_TWO_STAGE_GAP=0.12,
    )
    rerank_calls: list[int] = []

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        return [_source(i) for i in range(8)], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append(len(passages))
        return {"scores": [[0.50, 0.49] if len(passages) == 2 else [0.5] * len(passages)]}

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(pipeline.collect_evidence("معدل ورود به دوره کهاد چقدره؟", []))
    assert rerank_calls == [2, 6]
    meta = result["retrieval"]
    assert meta["rerank_two_stage"] == "expanded"
    assert meta["rerank_pool"] == 8


def test_elliptical_dependent_followup_uses_condensed_single_arm(monkeypatch):
    _adaptive(
        monkeypatch,
        ADAPTIVE_FOLLOWUP_SINGLE_ARM=True,
        RERANK_FOLLOWUP_SINGLE_POOL_K=9,
    )
    search_calls: list[dict] = []
    rerank_calls: list[tuple] = []
    condensed = "شرایط و سقف مجاز مرخصی تحصیلی چیست"

    async def fake_condense(question, history):
        return condensed

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        search_calls.append({"question": question, "top_k": top_k, "rerank": rerank})
        return [_source(i) for i in range(12)], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.4] * len(passages)]}

    monkeypatch.setattr(pipeline, "_condense", fake_condense)
    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(
        pipeline.collect_evidence(
            "شرایطش چیه؟",
            [{"role": "user", "content": "شرایط و سقف مجاز مرخصی تحصیلی چیست؟"}],
        )
    )
    assert search_calls == [
        {"question": condensed, "top_k": 9, "rerank": False}
    ]
    assert len(rerank_calls) == 1
    queries, passages = rerank_calls[0]
    assert queries == [condensed]
    assert len(passages) == 9
    meta = result["retrieval"]
    assert result["fusion"] == "single"
    assert result["condensed"] == condensed
    assert meta["followup_mode"] == "condensed_single"
    assert meta["retrieval_query"] == "condensed"
    assert meta["rerank_pool"] == 9
    assert meta["rerank_queries"] == 1


def test_informative_dependent_followup_stays_dual_arm(monkeypatch):
    _adaptive(monkeypatch, ADAPTIVE_FOLLOWUP_SINGLE_ARM=True)
    search_calls: list[dict] = []
    rerank_calls: list[tuple] = []

    async def fake_condense(question, history):
        return "واحدهای تابستان در سنوات و شهریه چگونه محاسبه می‌شوند"

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        search_calls.append({"question": question, "top_k": top_k})
        if question == "واحدهای تابستان هم جزوش حساب میشه؟":
            return [_source(i) for i in range(top_k or 8)], None, {}
        return [_source(i + 20) for i in range(top_k or 8)], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.5] * len(passages), [0.4] * len(passages)]}

    monkeypatch.setattr(pipeline, "_condense", fake_condense)
    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(
        pipeline.collect_evidence(
            "واحدهای تابستان هم جزوش حساب میشه؟",
            [{"role": "user", "content": "سؤال قبلی درباره تابستان"}],
        )
    )
    assert [call["top_k"] for call in search_calls] == [8, 8]
    assert len(rerank_calls) == 1
    assert len(rerank_calls[0][0]) == 2
    assert result["fusion"] == "anchored"
    assert result["retrieval"]["followup_mode"] == "dual_anchored"


def test_overlap_condense_with_raw_search(monkeypatch):
    _adaptive(monkeypatch, ADAPTIVE_FOLLOWUP_OVERLAP_CONDENSE=True)
    search_started = asyncio.Event()
    condensed = "شرایط و سقف مجاز مرخصی تحصیلی چیست"
    search_calls: list[dict] = []
    rerank_calls: list[tuple] = []

    async def fake_condense(question, history):
        # If the raw search was not started before/during condense this times out.
        await asyncio.wait_for(search_started.wait(), timeout=1.0)
        return condensed

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        search_calls.append({"question": question, "top_k": top_k})
        search_started.set()
        if question == "شرایطش چیه؟":
            return [_source(i) for i in range(top_k or 8)], None, {}
        return [_source(i + 20) for i in range(top_k or 8)], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.5] * len(passages), [0.4] * len(passages)]}

    monkeypatch.setattr(pipeline, "_condense", fake_condense)
    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(
        pipeline.collect_evidence(
            "شرایطش چیه؟",
            [{"role": "user", "content": "شرایط و سقف مجاز مرخصی تحصیلی چیست؟"}],
        )
    )
    assert {call["question"] for call in search_calls} == {
        "شرایطش چیه؟", condensed
    }
    assert len(rerank_calls) == 1
    assert len(rerank_calls[0][0]) == 2
    assert result["fusion"] == "anchored"
    meta = result["retrieval"]
    assert meta["followup_mode"] == "dual_anchored"
    assert meta["condense_overlapped"] is True


def test_fixed_mode_records_rerank_telemetry_without_changing_pool(monkeypatch):
    _adaptive(monkeypatch, ADAPTIVE_RERANK_ENABLED=False, NODE_AWARE_POOL_K=5)
    search_calls: list[dict] = []
    rerank_calls: list[tuple] = []

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        search_calls.append({"top_k": top_k})
        return [_source(i) for i in range(5)], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.5] * len(passages)]}

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(pipeline.collect_evidence("سؤال آزمایشی", []))
    # Fixed Phase-2 behaviour: max(retrieval_top_k=8, pool_k=5, rerank_k=4) = 8
    assert search_calls == [{"top_k": 8}]
    meta = result["retrieval"]
    assert meta["adaptive_rerank"] is False
    assert meta["rerank_pool"] == 5
    assert meta["rerank_queries"] == 1
    assert meta["rerank_ms"] >= 0
    assert meta["rerank_budget"]["mode"] == "fixed"
