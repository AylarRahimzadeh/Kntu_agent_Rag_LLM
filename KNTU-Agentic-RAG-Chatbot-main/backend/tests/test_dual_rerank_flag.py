# -*- coding: utf-8 -*-
"""D1: dual retrieval skips per-arm engine reranking and makes ONE /rerank call."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agentic_v2 import pipeline  # noqa: E402
from services import rag_service  # noqa: E402


def _source(index: int) -> dict:
    return {
        "chunk_id": f"c{index}",
        "doc_id": f"d{index}",
        "excerpt": f"متن {index}",
        "node_path": f"سند > ماده {index}",
        "doc_name": "شیوه‌نامه",
        "score": 1.0 - index * 0.1,
    }


def _install(monkeypatch, *, flag: bool):
    calls: list[dict] = []
    rerank_calls: list[tuple] = []

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        calls.append({"question": question, "rerank": rerank})
        return [_source(0), _source(1)], None, {}

    async def fake_condense(question, history):
        return "پرسش بازنویسی‌شده"

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.9] * len(passages), [0.8] * len(passages)]}

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline, "_condense", fake_condense)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)
    monkeypatch.setattr(
        pipeline.settings_service,
        "load_settings",
        lambda: {"retrieval_top_k": 5, "rerank_top_k": 3},
    )
    monkeypatch.setattr(pipeline.config, "DUAL_RETRIEVAL_ENGINE_RERANK", flag)
    return calls, rerank_calls


def test_dual_arms_skip_engine_rerank(monkeypatch):
    calls, rerank_calls = _install(monkeypatch, flag=False)

    result = asyncio.run(
        pipeline.collect_evidence(
            "شرایط فارغ‌التحصیلی چیست؟",
            [{"role": "user", "content": "سلام"}],
        )
    )

    assert len(calls) == 2
    assert [call["rerank"] for call in calls] == [False, False]
    assert len(rerank_calls) == 1, "exactly one batched /rerank"
    queries, passages = rerank_calls[0]
    assert len(queries) == 2  # raw + condensed
    assert passages
    assert result["fusion"] == "anchored"


def test_flag_restores_per_arm_reranking(monkeypatch):
    calls, rerank_calls = _install(monkeypatch, flag=True)

    asyncio.run(
        pipeline.collect_evidence(
            "شرایط فارغ‌التحصیلی چیست؟",
            [{"role": "user", "content": "سلام"}],
        )
    )

    assert [call["rerank"] for call in calls] == [True, True]
    assert len(rerank_calls) == 1


def test_single_arm_keeps_engine_default(monkeypatch):
    calls, rerank_calls = _install(monkeypatch, flag=False)

    result = asyncio.run(pipeline.collect_evidence("سوال", []))

    assert len(calls) == 1
    assert calls[0]["rerank"] is None  # engine setting decides
    assert rerank_calls == []
    assert result["fusion"] == "single"
