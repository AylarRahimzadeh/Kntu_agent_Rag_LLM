# -*- coding: utf-8 -*-
"""Tests for the Phase-0 node-aware metrics and alignment audit helpers."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


audit = _load("audit_node_alignment", "testing/audit_node_alignment.py")
metrics = _load("node_aware_metrics", "testing/node_aware_metrics.py")


def test_canonical_path_covers_handles_punctuation_and_extra_title_words():
    assert audit.canonical_path_covers(
        "ماده ۴: غیبت کلاسی", "doc > ماده ۴: غیبت کلاسی"
    )
    # Article title text appended between parent and child segments should not
    # block canonical segment-wise coverage.
    assert audit.canonical_path_covers(
        "ماده ۳ > جدول: مقطع نوع / کارشناسی ارشد / دکتری",
        "doc > ماده ۳: منبع مالی و میزان پرداخت > "
        "جدول: مقطع نوع / کارشناسی ارشد / دکتری",
    )
    assert audit.canonical_path_covers(
        "نیمسال اول > ریاضی ۱",
        "doc > جدول دروس پیشنهادی > نیمسال اول > ریاضی 1",
    )
    # The missing article title/clause is not covered.
    assert not audit.canonical_path_covers(
        "ماده ۴: غیبت کلاسی", "doc > ماده ۴"
    )
    # Table entity with no matching parent segment is not covered.
    assert not audit.canonical_path_covers(
        "جدول دروس > الکترونیک ۳",
        "doc > دروس تخصصی الزامی > الکترونیک ۳",
    )


def test_engine_fallback_path_matches_phase3_indexer_rules():
    assert (
        audit.engine_fallback_path(
            {"title": "سند", "article_no": 3, "note_no": 0}
        )
        == "سند > ماده ۳"
    )
    assert (
        audit.engine_fallback_path(
            {"title": "سند", "article_no": 8, "note_no": 2}
        )
        == "سند > ماده ۸ > تبصره ۲"
    )
    assert (
        audit.engine_fallback_path(
            {
                "title": "سند",
                "article_no": 3,
                "note_no": 0,
                "hierarchy_path": "سند > ماده ۳ > تبصره ۲",
            }
        )
        == "سند > ماده ۳ > تبصره ۲"
    )


def test_cell_matching_does_not_confuse_summary_cell_with_group_label():
    summary_cell = {
        "key": audit.key_of("جمع واحدهای دروس پایه"),
        "is_packed": False,
        "is_summary": True,
        "parts": [],
        "folded": audit.fold_text("جمع واحدهای دروس پایه"),
    }
    assert audit._cell_matches_segment("دروس پایه", audit.key_of("دروس پایه"), summary_cell) is None
    assert audit._summary_cell_match("دروس پایه", summary_cell) == "summary_group_alias"

    entity_cell = {
        "key": audit.key_of("الکترونیک ۳ (۳)"),
        "is_packed": False,
        "is_summary": False,
        "parts": [],
        "folded": audit.fold_text("الکترونیک ۳ (۳)"),
    }
    assert (
        audit._cell_matches_segment(
            "الکترونیک ۳", audit.key_of("الکترونیک ۳"), entity_cell
        )
        == "cell_prefix"
    )


def test_table_header_list_rejects_numeric_mismatch_and_truncated_table():
    tables = [
        {
            "index": 1,
            "start_line": 10,
            "heading": "جدول",
            "headers": ["نام درس", "تعداد واحد"],
            "header_join_key": audit.key_of("نام درس")
            + audit.key_of("تعداد واحد"),
            "header_tokens": set(
                audit.tokens_of("نام درس تعداد واحد")
            ),
        },
        {
            "index": 2,
            "start_line": 20,
            "heading": "دروس تخصصی اختیاری",
            "headers": ["نام درس", "تعداد واحد", "نام درس", "تعداد واحد"],
            "header_join_key": "".join(
                audit.key_of(x)
                for x in ["نام درس", "تعداد واحد", "نام درس", "تعداد واحد"]
            ),
            "header_tokens": set(
                audit.tokens_of("نام درس تعداد واحد نام درس تعداد واحد")
            ),
        },
        {
            "index": 3,
            "start_line": 30,
            "heading": "ویژگیها",
            "headers": ["الف) عنوان درس به فارسی: مدارهای الکتریکی 1", ""],
            "header_join_key": audit.key_of(
                "الف) عنوان درس به فارسی: مدارهای الکتریکی 1"
            ),
            "header_tokens": set(
                audit.tokens_of("الف) عنوان درس به فارسی: مدارهای الکتریکی 1")
            ),
        },
    ]
    matches = audit._match_table_header_list(
        "جدول: نام درس / تعداد واحد / نام درس", tables
    )
    assert [m["table_index"] for m in matches] == [2]
    matches = audit._match_table_header_list(
        "جدول: الف) عنوان درس به فارسی: مدارهای الکتریکی 2", tables
    )
    assert matches == []


def test_node_aware_metrics_small_retrieval_and_e2e():
    gold = [
        {
            "id": "q1",
            "category": "numeric",
            "table_based": True,
            "relevant": [
                {"doc": "3_text.md", "node": "نیمسال اول > ریاضی 1"}
            ],
        },
        {
            "id": "q2",
            "category": "factual",
            "table_based": False,
            "relevant": [
                {"doc": "3_text.md", "node": "ماده ۴: غیبت کلاسی"}
            ],
        },
    ]
    doc_map = {"3_text.md": "docA"}
    retrieval_items = [
        {
            "id": "q1",
            "ok": True,
            "doc_hit": True,
            "node_hit": True,
            "top": [
                {
                    "doc_id": "docA",
                    "node_path": "doc > نیمسال اول > ریاضی 1",
                }
            ],
        },
        {
            "id": "q2",
            "ok": True,
            "doc_hit": True,
            "node_hit": False,
            "top": [
                {"doc_id": "docA", "node_path": "doc > ماده ۴"}
            ],
        },
    ]
    out = metrics.retrieval_metrics(
        gold, retrieval_items, doc_map, top_k=10
    )
    assert out["overall"]["n"] == 2
    assert out["overall"]["node_hit_at_1"] == 1
    assert out["overall"]["node_hit_at_5"] == 1
    assert out["overall"]["node_hit_at_stored_topk"] == 1
    assert out["by_table_flag"]["table_20"]["n"] == 1
    assert out["by_table_flag"]["non_table_147"]["node_hit_at_stored_topk"] == 0

    e2e_items = [
        {
            "id": "q1",
            "ok": True,
            "policy_decision": "answer",
            "retrieval": {"doc_hit": True, "node_hit": True},
        },
        {
            "id": "q2",
            "ok": True,
            "policy_decision": "answer",
            "retrieval": {"doc_hit": True, "node_hit": False},
        },
    ]
    e2e = metrics.e2e_metrics(gold, e2e_items)
    assert e2e["overall"]["node_hit_cited"] == 1
    assert e2e["overall"]["taxonomy"] == {
        "node_hit": 1,
        "doc_hit_node_miss": 1,
    }
    assert e2e["by_table_flag"]["non_table_147"]["node_hit_cited"] == 0
