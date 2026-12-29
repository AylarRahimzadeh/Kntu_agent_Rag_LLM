# -*- coding: utf-8 -*-
"""Offline retrieval query-expansion checks (R09 استعداد درخشان)."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from services import query_expansion, rag_remote, rag_service  # noqa: E402


def test_singular_eligible_student_phrase_expands_to_plural():
    question = "چگونه می توانم واجد شرایط استعداد درخشان شوم ؟"
    expanded = query_expansion.expand_search_query(question)
    assert expanded.startswith(question)
    assert "استعدادهای درخشان" in expanded
    assert query_expansion.expansion_terms(question) == ["استعدادهای درخشان"]


def test_plural_eligible_student_phrase_expands_to_singular():
    question = "شرایط استعدادهای درخشان چیست؟"
    assert query_expansion.expansion_terms(question) == ["استعداد درخشان"]


def test_plain_question_is_not_rewritten():
    question = "شرایط مرخصی تحصیلی چیست؟"
    assert query_expansion.expand_search_query(question) == question
    assert query_expansion.expansion_terms(question) == []


def test_search_real_sends_expanded_query_to_remote(monkeypatch):
    captured = {}

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None, rerank=None):
        captured["question"] = question
        return {"sources": [], "agent_steps": None, "boot_id": "b1"}

    monkeypatch.setattr(rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda *_a: False)
    q = "چگونه می توانم واجد شرایط استعداد درخشان شوم ؟"
    sources, _steps, meta = asyncio.run(
        rag_service._search_real(q, "rag", top_k=8, student_facts=None)
    )
    assert sources == []
    assert "استعدادهای درخشان" in captured["question"]
    assert meta["query_expanded"] is True
