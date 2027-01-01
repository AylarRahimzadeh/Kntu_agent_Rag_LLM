# -*- coding: utf-8 -*-
"""Multi-degree question detection and no single-degree filter (offline)."""
from __future__ import annotations

import asyncio

import pytest

from services import rag_service


@pytest.mark.parametrize(
    "question,expected",
    [
        ("معدل مشروطی برای کارشناسی ارشد و کارشناسی چیست", ["master", "bachelor"]),
        ("کارشناسی ارشد و کارشناسی", ["master", "bachelor"]),
        ("کارشناسی و دکتری", ["bachelor", "doctorate"]),
        ("کارشناسی و کارشناسی ارشد", ["bachelor", "master"]),
        ("کارشناسی ارشد و دکتری", ["master", "doctorate"]),
        ("کارشناسی ارشد", ["master"]),
        ("کارشناسی", ["bachelor"]),
        ("دکتری", ["doctorate"]),
        ("شرایط عمومی", []),
        ("کارشناسی\u200cارشد", ["master"]),
        ("Master and bachelor requirements", ["master", "bachelor"]),
    ],
)
def test_degrees_from_query_detects_all_without_overlap(question, expected):
    assert rag_service._degrees_from_query(question) == expected


def test_single_degree_from_query_is_unchanged_longest_label_wins():
    assert rag_service._degree_from_query("کارشناسی ارشد و دکتری") == "master"


def test_resolve_degree_does_not_impose_single_degree_on_multi_question():
    assert (
        rag_service._resolve_degree(
            "کارشناسی ارشد و کارشناسی", {"مقطع": "دکتری"}
        )
        is None
    )
    # Single-degree questions still resolve as before.
    assert (
        rag_service._resolve_degree(
            "شرایط کارشناسی ارشد", {"مقطع": "کارشناسی"}
        )
        == "master"
    )


def test_search_real_multi_degree_skips_degree_filter_and_records_meta(monkeypatch):
    calls = []
    seen_questions = []

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None):
        calls.append(filters)
        seen_questions.append(question)
        return {
            "sources": [{
                "doc_name": "شیوه‌نامه اجرایی آموزش در کلیه مقاطع",
                "excerpt": "میانگین ... مشروط",
                "node_path": "",
                "score": 0.9,
                "retriever": "rerank",
                "status": "current",
            }],
            "agent_steps": None,
            "boot_id": "b1",
        }

    monkeypatch.setattr(rag_service.rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda _: False)

    question = "معدل مشروطی برای کارشناسی ارشد و کارشناسی چیست"
    sources, _steps, meta = asyncio.run(
        rag_service._search_real(
            question, "rag", top_k=8, student_facts={"مقطع": "کارشناسی"}
        )
    )

    assert calls == [{"status": "current"}]
    assert len(seen_questions) == 1
    assert "میانگین نمرات قابل قبول مشروط" in seen_questions[0]
    assert sources
    assert meta["degree"] is None
    assert meta["degree_multi"] is True
    assert meta["degree_candidates"] == ["master", "bachelor"]
    assert meta["filters_applied"] == {"status": "current"}
    assert meta["filter_fallback"] is False
    assert meta["query_expanded"] is True


def test_search_real_multi_degree_never_enters_single_degree_fallback(monkeypatch):
    calls = []

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None):
        calls.append(filters)
        return {"sources": [], "agent_steps": None, "boot_id": "b1"}

    monkeypatch.setattr(rag_service.rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda _: False)

    sources, _steps, meta = asyncio.run(
        rag_service._search_real(
            "کارشناسی ارشد و کارشناسی", "rag", top_k=8
        )
    )

    assert calls == [{"status": "current"}]
    assert sources == []
    assert meta["degree_multi"] is True
    assert meta["degree_candidates"] == ["master", "bachelor"]
    assert meta["filter_fallback"] is False
    assert meta["filters_applied"] == {"status": "current"}


def test_search_real_single_degree_still_filters(monkeypatch):
    calls = []

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None):
        calls.append(filters)
        return {
            "sources": [{
                "doc_name": "x",
                "excerpt": "y",
                "node_path": "",
                "score": 0.9,
                "retriever": "rerank",
                "status": "current",
            }],
            "agent_steps": None,
            "boot_id": "b1",
        }

    monkeypatch.setattr(rag_service.rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda _: False)

    _sources, _steps, meta = asyncio.run(
        rag_service._search_real("قوانین کارشناسی", "rag", top_k=8)
    )

    assert calls == [rag_service._degree_filter("bachelor")]
    assert meta["degree"] == "bachelor"
    assert meta["degree_multi"] is False
    assert meta["degree_candidates"] == ["bachelor"]
