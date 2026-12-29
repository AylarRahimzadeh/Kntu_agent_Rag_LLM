# -*- coding: utf-8 -*-
"""Phase 2: opt-in node-aware single-turn retrieval in agentic_v2."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agentic_v2 import pipeline  # noqa: E402
from services import rag_remote, rag_service  # noqa: E402


def _source(index: int, *, path: str | None = None) -> dict:
    return {
        "chunk_id": f"c{index}",
        "doc_id": f"d{index}",
        "excerpt": f"متن {index}",
        "node_path": path or f"سند > ماده {index}",
        "doc_name": "سند",
        "score": 1.0 - index * 0.1,
    }


def _enable(monkeypatch, **overrides):
    defaults = {
        "NODE_AWARE_RETRIEVAL": True,
        "NODE_AWARE_POOL_K": 5,
        "NODE_AWARE_PATH_CONTEXT": True,
        "NODE_AWARE_BOOST_ALPHA": 0.0,
        "NODE_AWARE_DEDUP": "none",
    }
    defaults.update(overrides)
    for key, value in defaults.items():
        monkeypatch.setattr(pipeline.config, key, value, raising=False)
    monkeypatch.setattr(
        pipeline.settings_service,
        "load_settings",
        lambda: {"retrieval_top_k": 4, "rerank_top_k": 2},
    )


def test_node_aware_single_turn_uses_deep_pool_and_path_rerank(monkeypatch):
    _enable(monkeypatch)
    calls: list[dict] = []
    rerank_calls: list[tuple] = []

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        calls.append({"top_k": top_k, "rerank": rerank})
        return [_source(0), _source(1), _source(2)], None, {"degree": None}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.1, 0.2, 0.9]]}

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(pipeline.collect_evidence("سؤال آزمایشی", []))
    assert calls == [{"top_k": 5, "rerank": False}]
    assert len(rerank_calls) == 1
    queries, passages = rerank_calls[0]
    assert queries == ["سؤال آزمایشی"]
    assert all(p.startswith("مسیر: ") for p in passages)
    assert [s["chunk_id"] for s in result["sources"]] == ["c2", "c1"]
    assert result["fusion"] == "single"
    assert result["retrieval"]["node_aware"] is True
    assert result["retrieval"]["node_aware_rerank"] == "rerank"


def test_node_aware_single_turn_falls_back_to_hybrid_on_rerank_failure(monkeypatch):
    _enable(monkeypatch, NODE_AWARE_POOL_K=4)

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        return [_source(0), _source(1), _source(2)], None, {"degree": None}

    async def failing_rerank(queries, passages):
        raise rag_remote.RemoteUnavailable("down")

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", failing_rerank)

    result = asyncio.run(pipeline.collect_evidence("سؤال آزمایشی", []))
    assert [s["chunk_id"] for s in result["sources"]] == ["c0", "c1"]
    assert result["retrieval"]["node_aware_rerank"] == "fallback_hybrid"


def test_node_aware_dual_arm_uses_deep_path_context_pool(monkeypatch):
    _enable(
        monkeypatch,
        NODE_AWARE_POOL_K=4,
        NODE_AWARE_BOOST_ALPHA=0.05,
        NODE_AWARE_DEDUP="path",
    )
    search_calls: list[dict] = []
    rerank_calls: list[tuple] = []

    async def fake_condense(question, history):
        return "سؤال بازنویسی‌شده"

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        search_calls.append({"question": question, "top_k": top_k, "rerank": rerank})
        if question == "سؤال آزمایشی":
            return [
                _source(0, path="سند > ماده ۱۴ > تبصره ۴"),
                _source(1, path="سند > ماده ۹"),
            ], None, {}
        secondary = _source(2, path="سند > ماده ۱۴ > تبصره ۴")
        secondary["doc_id"] = "d0"  # same document as c0 → path dedup applies
        return [secondary], None, {}

    async def fake_rerank(queries, passages):
        rerank_calls.append((list(queries), list(passages)))
        return {"scores": [[0.9, 0.5, 0.8], [0.8, 0.4, 0.7]]}

    monkeypatch.setattr(pipeline, "_condense", fake_condense)
    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(
        pipeline.collect_evidence(
            "سؤال آزمایشی", [{"role": "user", "content": "قبلی"}]
        )
    )
    assert [call["top_k"] for call in search_calls] == [4, 4]
    assert len(rerank_calls) == 1
    queries, passages = rerank_calls[0]
    assert queries == ["سؤال آزمایشی", "سؤال بازنویسی‌شده"]
    assert all(p.startswith("مسیر: ") for p in passages)
    assert result["fusion"] == "anchored"
    # c0 and c2 share the same path; path dedup keeps one of them.
    node_paths = [s["node_path"] for s in result["sources"] if s["chunk_id"] in ("c0", "c2")]
    assert len(node_paths) == 1


def test_node_aware_boost_promotes_matching_node(monkeypatch):
    _enable(monkeypatch, NODE_AWARE_BOOST_ALPHA=0.5)

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        return [
            _source(0, path="سند > ماده ۹"),
            _source(1, path="سند > ماده 14 > تبصره 4"),
        ], None, {}

    async def fake_rerank(queries, passages):
        return {"scores": [[0.80, 0.70]]}

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    monkeypatch.setattr(pipeline.rag_remote, "rerank", fake_rerank)

    result = asyncio.run(
        pipeline.collect_evidence("طبق ماده ۱۴ تبصره ۴ چیست؟", [])
    )
    assert [s["chunk_id"] for s in result["sources"]] == ["c1", "c0"]
    assert result["sources"][0]["retriever"] == "rerank+node"
