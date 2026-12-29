# -*- coding: utf-8 -*-
"""P0 curriculum-list expansion and policy-history gating tests."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from agentic_v2 import pipeline  # noqa: E402
from services import curriculum_service, rag_service  # noqa: E402


def test_electronic_digital_query_expands_master_track():
    result, meta = curriculum_service.expand_sources(
        "دروس تخصصی گرایش الکترونیک دیجیتال چیست", []
    )
    assert meta is not None
    assert meta["doc_id"] == "master-curriculum-007"
    assert result[0]["doc_id"] == "master-curriculum-007"
    assert result[0]["chunk_kind"] == "group_listing"
    assert "الکترونیک دیجیتال پیشرفته" in result[0]["excerpt"]
    assert "سمینار" in result[0]["excerpt"]


def test_electronics_bachelor_required_listing_is_complete_and_track_safe():
    wrong_track = {
        "doc_id": "bachelor-curriculum-008",
        "doc_type": "curriculum",
        "chunk_kind": "table_row",
        "excerpt": "گروه: دروس تخصصی الزامی\nنام درس: الکترونیک\nتعداد واحد: ۱",
        "node_path": "فهرست ... گرایش مخابرات",
        "score": 0.95,
    }
    result, meta = curriculum_service.expand_sources(
        "دروس تخصصی الزامی گرایش الکترونیک کارشناسی چیست", [wrong_track]
    )
    assert meta["doc_id"] == "bachelor-curriculum-004"
    assert result[0]["doc_id"] == "bachelor-curriculum-004"
    listing = result[0]["excerpt"]
    assert "الکترونیک ۳ (۳ واحد)" in listing
    assert "سیستم های دیجیتال (۲) (۳ واحد)" in listing
    assert "جمع واحدها: ۵۵ واحد" in listing
    assert "جمع واحدها: ۱۵ واحد" in listing
    # Footnote rows without units must not pollute the course list.
    assert "گذراندن سه آزمایشگاه الزامی است" not in listing
    # The wrong-track (مخابرات) source is removed.
    assert all(s.get("doc_id") != "bachelor-curriculum-008" for s in result)


def test_control_followups_resolve_from_recent_user_context():
    full_analysis = curriculum_service.analyze_query(
        "گرایش کنترل",
        history=[{"role": "user", "content": "جدول دروس کارشناسی چیست"}],
    )
    assert full_analysis is not None
    assert full_analysis["doc_id"] == "bachelor-curriculum-009"
    assert full_analysis["mode"] == "all"

    group_analysis = curriculum_service.analyze_query(
        "تخصصی الزامی",
        history=[
            {
                "role": "user",
                "content": "جدول دروس گرایش کنترل مقطع کارشناسی",
            }
        ],
    )
    assert group_analysis is not None
    assert group_analysis["doc_id"] == "bachelor-curriculum-009"
    assert group_analysis["groups"] == [
        curriculum_service.GROUP_SHARED,
        curriculum_service.GROUP_PACKAGE,
    ]
    result, meta = curriculum_service.expand_sources(
        "تخصصی الزامی",
        [],
        history=[
            {
                "role": "user",
                "content": "جدول دروس گرایش کنترل مقطع کارشناسی",
            }
        ],
    )
    assert meta["doc_id"] == "bachelor-curriculum-009"
    assert "کنترل صنعتی" in result[0]["excerpt"]


def test_standalone_question_ignores_unrelated_history_degree():
    # Earlier user turn mentions «دکتری», but this standalone question must
    # resolve the master's digital-electronics curriculum on its own.
    analysis = curriculum_service.analyze_query(
        "دروس تخصصی گرایش الکترونیک دیجیتال چیست",
        history=[
            {"role": "user", "content": "فرم سمینار دکتری را بفرست"},
            {"role": "assistant", "content": "فرم ..."},
        ],
    )
    assert analysis is not None
    assert analysis["doc_id"] == "master-curriculum-007"


def test_curriculum_table_file_is_available():
    assert Path(config.DATASET_TABLE_CHUNKS).exists()


def test_policy_history_drops_history_for_standalone_questions():
    history = [
        {"role": "user", "content": "سوال قبلی"},
        {"role": "assistant", "content": "پاسخ قبلی"},
    ]
    assert pipeline.policy_history(
        "دروس تخصصی الزامی گرایش الکترونیک کارشناسی چیست", history
    ) == []
    assert pipeline.policy_history(
        "کدام نسخه فرم درخواست برگزاری سمینار دکتری جدیدتر است و چه تفاوتی با نسخه قبلی دارد؟",
        history,
    ) == []


def test_collect_evidence_expands_and_drops_wrong_track(monkeypatch):
    monkeypatch.setattr(pipeline.config, "NODE_AWARE_RETRIEVAL", False)
    monkeypatch.setattr(
        pipeline.settings_service,
        "load_settings",
        lambda: {"retrieval_top_k": 8, "rerank_top_k": 4},
    )
    wrong_track = {
        "doc_id": "bachelor-curriculum-008",
        "doc_type": "curriculum",
        "chunk_kind": "table_row",
        "excerpt": "گروه: دروس تخصصی الزامی\nنام درس: الکترونیک\nتعداد واحد: ۱",
        "node_path": "فهرست ... گرایش مخابرات",
        "score": 0.95,
    }

    async def fake_search_real(
        question, agent_mode, top_k=None, student_facts=None, rerank=None
    ):
        return [wrong_track], None, {"degree": "bachelor"}

    monkeypatch.setattr(rag_service, "_search_real", fake_search_real)
    result = asyncio.run(
        pipeline.collect_evidence(
            "دروس تخصصی الزامی گرایش الکترونیک کارشناسی چیست", []
        )
    )
    assert result["sources"][0]["doc_id"] == "bachelor-curriculum-004"
    assert result["retrieval"]["curriculum_expand"]["doc_id"] == "bachelor-curriculum-004"
    assert all(
        source.get("doc_id") != "bachelor-curriculum-008"
        for source in result["sources"]
    )


def test_policy_history_keeps_short_and_referential_turns():
    history = [
        {"role": "user", "content": "جدول دروس کارشناسی چیست"},
        {"role": "assistant", "content": "لطفاً گرایش را مشخص کنید."},
    ]
    assert pipeline.policy_history("گرایش کنترل", history) == history
    assert pipeline.policy_history(
        "مگه 1393 موجود نیست؟ چرا میگی 1388 جدید تره؟", history
    ) == history
    assert pipeline.policy_history("و بعد؟", history) == history
