# -*- coding: utf-8 -*-
"""Tests for Phase 2 node-aware helpers and dev-cycle scorecard."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


utils = _load("phase2_node_utils", "testing/phase2_node_utils.py")
scorecard = _load("node_scorecard", "testing/node_scorecard.py")


def test_compact_path_drops_long_table_header_and_keeps_tail():
    path = (
        "فهرست دروس کارشناسی مهندسی برق- گرایش الکترونیک: ورودی ۱۴۰۰ و مابعد > "
        "جدول دروس > الکترونیک ۳ > "
        "جدول: دروس عمومی / دروس پایه / دروس تخصصی الزامی / دروس تخصصی اختیاری"
    )
    compact = utils.compact_node_path(path)
    assert "الکترونیک ۳" in compact
    assert "جدول: دروس عمومی" not in compact
    assert len(compact) <= 180


def test_extract_node_intent_and_boost_matches_article_note_entity():
    intent = utils.extract_node_intent(
        "طبق ماده ۱۴ تبصره ۴ و درس «مدارهای الکتریکی ۱» چه واحدی دارد؟"
    )
    assert intent["articles"] == [14]
    assert intent["notes"] == [4]
    assert any("مدارهای الکتریکی" in q for q in intent["quoted"])

    right = {
        "doc_id": "d1",
        "node_path": "شیوه نامه > ماده ۱۴. طول مدت > تبصره ۴",
        "excerpt": "مدارهای الکتریکی ۱",
    }
    wrong = {
        "doc_id": "d1",
        "node_path": "شیوه نامه > ماده ۱۴. طول مدت > تبصره ۱",
        "excerpt": "مدارهای الکتریکی ۲",
    }
    assert utils.node_match_score(right, intent) > utils.node_match_score(wrong, intent)

    quoted_only = utils.extract_node_intent("درس «مدارهای الکتریکی ۱» چند واحد است؟")
    source = {
        "doc_id": "d2",
        "node_path": "برنامه درسی > جدول دروس > مدارهای الکتریکی 1 > جدول: نام درس",
        "excerpt": "",
    }
    assert utils.node_match_score(source, quoted_only) == 1.0


def test_select_topk_exact_dedup():
    sources = [
        {"doc_id": "d", "node_path": "p > a", "excerpt": "متن تکراری"},
        {"doc_id": "d", "node_path": "p > a", "excerpt": "متن تکراری"},
        {"doc_id": "d", "node_path": "p > b", "excerpt": "متن دیگر"},
    ]
    picked = utils.select_topk(sources, 2, dedup_text=True, dedup_path=True)
    assert len(picked) == 2
    assert picked[1]["node_path"] == "p > b"


def test_scorecard_counts_table_and_category(tmp_path):
    gold = tmp_path / "gold.jsonl"
    gold_rows = [
        {
            "id": "q1",
            "category": "numeric",
            "table_based": True,
            "question": "x",
            "relevant": [{"doc": "d1", "node": "ماده ۳ > تبصره ۲"}],
        },
        {
            "id": "q2",
            "category": "factual",
            "table_based": False,
            "question": "y",
            "relevant": [{"doc": "d1", "node": "ماده ۴"}],
        },
    ]
    gold.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in gold_rows) + "\n",
        encoding="utf-8",
    )
    run = tmp_path / "run"
    run.mkdir()
    items = [
        {
            "id": "q1",
            "ok": True,
            "top": [
                {"doc_id": "d1", "node_path": "doc > ماده ۳ > تبصره ۲"}
            ],
        },
        {
            "id": "q2",
            "ok": True,
            "top": [
                {"doc_id": "d1", "node_path": "doc > ماده ۵"}
            ],
        },
    ]
    (run / "items.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in items) + "\n",
        encoding="utf-8",
    )
    doc_map_path = tmp_path / "doc_map.json"
    doc_map_path.write_text(json.dumps({"mappings": []}), encoding="utf-8")
    result = scorecard.evaluate_run(
        run, gold=gold, doc_map={}
    )
    assert result["overall"]["k10"]["doc_hit"]["count"] == 2
    assert result["overall"]["k10"]["node_strict"]["count"] == 1
    assert result["by_table_flag"]["table_20"]["k10"]["node_strict"]["count"] == 1
    assert result["by_category"]["factual"]["k10"]["node_strict"]["count"] == 0
