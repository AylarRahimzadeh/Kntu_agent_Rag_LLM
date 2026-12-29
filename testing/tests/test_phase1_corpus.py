# -*- coding: utf-8 -*-
"""Tests for Phase-1 corpus builder and alias-aware node matching."""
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


builder = _load("build_phase1_corpus", "testing/build_phase1_corpus.py")
metrics = _load("node_aware_metrics", "testing/node_aware_metrics.py")


def test_clause_label_normalisation_handles_ocr_truncation():
    labels = builder.extract_clause_labels("۱-۲- دانشجویان", 22)
    assert "۱-۲۲" in labels
    assert "۱-۲" not in labels
    labels25 = builder.extract_clause_labels("۱-۵- به منظور اخذ مجوز", 25)
    assert "۱-۲۵" in labels25
    labels10 = builder.extract_clause_labels("۱۰-۱- مهلت زمانی اعلام", 10)
    assert "۱-۱۰" in labels10
    assert "۱۰-۱۰" not in labels10


def test_table_cell_parsers():
    assert builder.parse_course_cell("الکترونیک ۳ (۳)") == ("الکترونیک ۳", "۳")
    assert builder.parse_course_cell("آز الکترونیک ۳ * (۱)") == (
        "آز الکترونیک ۳",
        "۱",
    )
    entries = builder.parse_packed_cell(
        "**نام درس**: ریاضی عمومی (۱)<br>**تعداد واحد**: ۳<br>"
        "**نام درس**: فیزیک (۱)<br>**تعداد واحد**: ۳"
    )
    assert entries == [("ریاضی عمومی (۱)", "۳"), ("فیزیک (۱)", "۳")]
    assert (
        builder.canonical_summary_group("جمع واحدهای دروس تخصصی الزامی (دروس مشترک)")
        == "دروس تخصصی الزامی مشترک"
    )
    assert (
        builder.canonical_summary_group("جمع واحدهای دروس تخصصی الزامی (مختص هر بسته)")
        == "دروس تخصصی الزامی مختص بسته"
    )


def test_source_line_matching_prefers_longest_prefix():
    lines = [
        "5. **تبصره الحاقی به ماده ۱۲:**  ",
        "6. **تبصره الحاقی به ماده ۱۵:**  ",
    ]
    idx, _ = builder.find_source_line(
        lines,
        builder.key_of("تبصره الحاقی به ماده ۱۵: به حداکثر مدت مجاز"),
    )
    assert idx == 2


def test_alias_aware_node_matching():
    assert metrics.node_path_matches(
        "ماده ۴: غیبت کلاسی",
        "سند > ماده ۴. غیبت کلاسی",
        alias=False,
    )
    assert metrics.node_path_matches(
        "ماده ۳ > جدول: مقطع نوع / کارشناسی ارشد / دکتری",
        "سند > ماده ۳: منبع مالی و میزان پرداخت > "
        "جدول: مقطع نوع / کارشناسی ارشد / دکتری",
        alias=False,
    )
    amendment_gold = (
        "آیین نامه تسهیلات آموزشی ویژه دوره های کاردانی، "
        "کارشناسی ناپیوسته و پیوسته > ۵ - تبصره الحاقی به ماده ۱۲"
    )
    amendment_path = (
        "سند > آيين‌نامه تسهیلات آموزشی دوره‌های کاردانی، "
        "کارشناسی ناپیوسته و پیوسته (ضمیمه ...) > ۵ - تبصره الحاقی به ماده ۱۲"
    )
    assert not metrics.node_path_matches(amendment_gold, amendment_path, alias=False)
    assert metrics.node_path_matches(amendment_gold, amendment_path, alias=True)

    table_gold = (
        "بخش اول: مقدمه و مواد ۱ و ۲ > "
        "جدول: شماره و عنوان / شرح / زمان‌بندی / مسئول انجام"
    )
    table_path = (
        "دستورالعمل > جدول: شماره و عنوان / شرح / زمان‌بندی / مسئول انجام "
        "> مقدمه"
    )
    assert not metrics.node_path_matches(table_gold, table_path, alias=False)
    assert metrics.node_path_matches(table_gold, table_path, alias=True)


def test_phase1_outputs_invariants():
    base_path = ROOT / "dataset-audit" / "knowledge_v3" / "chunks.jsonl"
    table_path = ROOT / "dataset-audit" / "knowledge_table_v2" / "chunks_table.jsonl"
    if not base_path.exists() or not table_path.exists():
        return
    base_rows = [
        json.loads(line)
        for line in base_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    table_rows = [
        json.loads(line)
        for line in table_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(base_rows) >= 1861
    assert len(table_rows) > len(base_rows)
    assert len({row["chunk_id"] for row in base_rows}) == len(base_rows)
    assert len({row["chunk_id"] for row in table_rows}) == len(table_rows)
    assert all(str(row.get("hierarchy_path") or "").strip() for row in base_rows)
    assert all(str(row.get("hierarchy_path") or "").strip() for row in table_rows)
    assert any(":defs:" in row["chunk_id"] for row in base_rows)
    assert any(row.get("chunk_kind") == "table_row" for row in table_rows)
