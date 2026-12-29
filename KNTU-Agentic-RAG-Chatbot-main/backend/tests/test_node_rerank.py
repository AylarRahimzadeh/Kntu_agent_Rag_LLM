# -*- coding: utf-8 -*-
"""Tests for Phase 2 node-aware reranking helpers."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services import node_rerank  # noqa: E402


def _source(cid: str, path: str, excerpt: str, score: float = 0.5) -> dict:
    return {
        "chunk_id": cid,
        "doc_id": "doc-1",
        "node_path": path,
        "excerpt": excerpt,
        "score": score,
    }


def test_build_passage_compacts_path_and_keeps_excerpt():
    source = _source(
        "c1",
        "برنامه درسی > جدول دروس > الکترونیک ۳ > جدول: دروس عمومی / دروس پایه / طولانی",
        "نام درس: الکترونیک ۳\nتعداد واحد: ۳",
    )
    passage = node_rerank.build_passage(source, path_context=True)
    assert passage.startswith("مسیر: ")
    assert "الکترونیک ۳" in passage
    assert "جدول: دروس عمومی" not in passage
    assert "تعداد واحد: ۳" in passage


def test_extract_intent_and_boost_prefers_matching_node():
    question = "طبق ماده ۱۴ تبصره ۴ چه محدودیتی دارد؟"
    intent = node_rerank.extract_node_intent(question)
    assert intent["articles"] == [14]
    assert intent["notes"] == [4]

    right = _source("right", "شیوه نامه > ماده ۱۴. مدت > تبصره ۴", "متن درست")
    wrong = _source("wrong", "شیوه نامه > ماده ۱۴. مدت > تبصره ۱", "متن دیگر")
    assert node_rerank.node_match_score(right, intent) > node_rerank.node_match_score(
        wrong, intent
    )
    ranked = node_rerank.rank_sources(
        question,
        [wrong, right],
        [0.60, 0.56],
        alpha=0.1,
        top_k=2,
    )
    assert ranked[0]["chunk_id"] == "right"


def test_entity_quote_matches_parenthesized_digit_variant():
    question = "درس «مدارهای الکتریکی ۱» چند واحد است؟"
    intent = node_rerank.extract_node_intent(question)
    source = _source(
        "c1",
        "برنامه پیشنهادی > جدول دروس پیشنهادی > نیمسال دوم > مدارهای الکتریکی (۱)",
        "",
    )
    assert node_rerank.node_match_score(source, intent) == 1.0


def test_rank_sources_dedups_exact_duplicates():
    sources = [
        _source("a", "doc > جدول دروس > الکترونیک ۳", "متن یکسان"),
        _source("b", "doc > جدول دروس > الکترونیک ۳", "متن یکسان"),
        _source("c", "doc > جدول دروس > الکترونیک ۲", "متن دوم"),
    ]
    ranked = node_rerank.rank_sources(
        "سؤال",
        sources,
        [0.9, 0.8, 0.7],
        alpha=0.0,
        top_k=2,
        dedup_mode="both",
    )
    assert [s["chunk_id"] for s in ranked] == ["a", "c"]
    assert ranked[0]["retriever"] == "rerank"
