# -*- coding: utf-8 -*-
"""PE-T22: Jalali source status/validity metadata in live headers and prompts."""
from __future__ import annotations

import jdatetime

from agentic_v2 import policy_prompt as pp
from schemas import Source
from services import generation_service as gs
from services import rag_service, source_metadata

CURRENT_SOURCE = {
    "doc_name": "آیین‌نامه",
    "excerpt": "متن ماده ۹.",
    "node_path": "آیین‌نامه > ماده ۹",
    "regulation_title": "آیین‌نامه آموزشی",
    "regulation_year": 1403,
    "status": "current",
    "approval_date": "1403/01/01",
    "amendment_date": "1403/02/01",
    "effective_date": "1403/02/01",
    "valid_until": "1405/12/29",
    "parent_doc_id": "doc-0",
}

STALE_SOURCE = {
    "doc_name": "آیین‌نامه قدیمی",
    "excerpt": "متن نسخه قدیمی.",
    "node_path": "آیین‌نامه قدیمی > ماده ۹",
    "regulation_title": "آیین‌نامه آموزشی (قدیمی)",
    "regulation_year": 1398,
    "status": "superseded",
    "approval_date": "1398/01/01",
    "amendment_date": "-",
    "effective_date": "1398/07/01",
    "valid_until": "1400/12/29",
    "superseded_by": "آیین‌نامه آموزشی ۱۴۰۳",
}

NO_META_SOURCE = {
    "doc_name": "سند بدون فراداده",
    "excerpt": "متن ساده.",
    "node_path": "بخش ۱",
}


def test_parse_jalali_dates_only():
    assert source_metadata.parse_date("1403/01/01") == jdatetime.date(1403, 1, 1)
    assert source_metadata.parse_date("1403-01-01") == jdatetime.date(1403, 1, 1)
    assert source_metadata.parse_date("۱۴۰۳/۰۱/۰۱") == jdatetime.date(1403, 1, 1)
    assert source_metadata.parse_date("2024-03-20") is None
    assert source_metadata.parse_date("1700/01/01") is None
    assert source_metadata.parse_date("-") is None
    assert source_metadata.parse_date("not-a-date") is None


def test_is_expired_handles_dates_and_unknowns():
    today = jdatetime.date(1403, 1, 1)
    assert source_metadata.is_expired("1402/12/29", today=today) is True
    assert source_metadata.is_expired("1403/01/01", today=today) is False
    assert source_metadata.is_expired("1404/01/01", today=today) is False
    assert source_metadata.is_expired("2020-01-01", today=today) is None
    assert source_metadata.is_expired("-", today=today) is None


def test_status_labels_and_state():
    assert source_metadata.status_label("current") == "جاری"
    assert source_metadata.status_label("superseded") == "منسوخ"
    assert source_metadata.status_label("archived") == "بایگانی‌شده"
    assert source_metadata.validity_state(CURRENT_SOURCE) == "current"
    assert source_metadata.validity_state(STALE_SOURCE) == "stale"
    assert source_metadata.validity_state(
        {"status": "current", "valid_until": "1400/12/29"}
    ) == "expired"
    assert source_metadata.validity_state({}) == "unknown"


def test_is_current_false_infers_superseded():
    source = {"is_current": False}
    assert source_metadata.status_label("superseded") in source_metadata.warning_note(source)
    assert source_metadata.validity_state(source) == "stale"


def test_warning_notes():
    assert source_metadata.warning_note(CURRENT_SOURCE) == ""
    assert "نسخه جاری نیست" in source_metadata.warning_note(STALE_SOURCE)
    assert "منقضی" in source_metadata.warning_note(STALE_SOURCE)
    assert "منقضی" in source_metadata.warning_note(
        {"status": "current", "valid_until": "1400/12/29"}
    )
    assert source_metadata.warning_note(NO_META_SOURCE) == ""


def test_validity_fields_include_all_metadata():
    fields = source_metadata.validity_fields(STALE_SOURCE, to_persian_digits=True)
    joined = " | ".join(fields)
    assert "وضعیت: منسوخ" in joined
    assert "تاریخ اجرا: ۱۳۹۸/۰۷/۰۱" in joined
    assert "اعتبار تا: ۱۴۰۰/۱۲/۲۹" in joined
    assert "جایگزین‌شده با: آیین‌نامه آموزشی ۱۴۰۳" in joined


def test_validity_fields_include_amendment_and_parent():
    fields = source_metadata.validity_fields(CURRENT_SOURCE)
    joined = " | ".join(fields)
    assert "تاریخ اصلاحیه: 1403/02/01" in joined
    assert "سند والد: doc-0" in joined


def test_stable_source_header_current():
    rendered = gs._format_source(CURRENT_SOURCE)
    assert "وضعیت: جاری" in rendered
    assert "تاریخ تصویب: ۱۴۰۳/۰۱/۰۱" in rendered
    assert "تاریخ اصلاحیه: ۱۴۰۳/۰۲/۰۱" in rendered
    assert "تاریخ اجرا: ۱۴۰۳/۰۲/۰۱" in rendered
    assert "اعتبار تا: ۱۴۰۵/۱۲/۲۹" in rendered
    assert "هشدار اعتبار منبع" not in rendered


def test_stable_source_header_superseded_and_expired():
    rendered = gs._format_source(STALE_SOURCE)
    assert "وضعیت: منسوخ" in rendered
    assert "هشدار اعتبار منبع" in rendered
    assert "منقضی شده است" in rendered
    assert "جایگزین‌شده با:" in rendered


def test_stable_source_header_without_metadata():
    rendered = gs._format_source(NO_META_SOURCE)
    assert "وضعیت:" not in rendered
    assert "اعتبار تا:" not in rendered
    assert "هشدار اعتبار منبع" not in rendered


def test_policy_source_header_current_and_stale():
    current = pp._format_source(CURRENT_SOURCE)
    stale = pp._format_source(STALE_SOURCE)
    assert "وضعیت: جاری" in current
    assert "اعتبار تا: 1405/12/29" in current
    assert "هشدار اعتبار منبع" not in current
    assert "وضعیت: منسوخ" in stale
    assert "هشدار اعتبار منبع" in stale
    assert "منقضی شده است" in stale


def test_policy_source_header_without_metadata():
    rendered = pp._format_source(NO_META_SOURCE)
    assert "وضعیت:" not in rendered
    assert "هشدار اعتبار منبع" not in rendered


def test_stable_prompt_contains_validity_rule_and_versions():
    prompt, kept = gs.build_prompt(
        "شرایط نسخه جدید چیست؟", [CURRENT_SOURCE, STALE_SOURCE]
    )
    assert kept == 2
    assert source_metadata.STATUS_LABELS["current"] in prompt
    assert source_metadata.STATUS_LABELS["superseded"] in prompt
    from prompts import registry

    assert registry.STATUS_VALIDITY_RULE in prompt


def test_policy_prompt_contains_validity_rule_and_versions():
    messages, kept = pp.build_policy_messages(
        "شرایط نسخه جدید چیست؟", [CURRENT_SOURCE, STALE_SOURCE]
    )
    assert kept == 2
    system = messages[0]["content"]
    assert "وضعیت: جاری" in system
    assert "وضعیت: منسوخ" in system
    from prompts import registry

    assert registry.STATUS_VALIDITY_RULE in system


def test_rag_service_coerce_sources_passes_validity_fields():
    sources = rag_service._coerce_sources([dict(STALE_SOURCE)])
    source = sources[0]
    assert source["status"] == "superseded"
    assert source["amendment_date"] == "-"
    assert source["effective_date"] == "1398/07/01"
    assert source["valid_until"] == "1400/12/29"
    assert source["superseded_by"] == "آیین‌نامه آموزشی ۱۴۰۳"


def test_source_schema_exposes_validity_fields():
    source = Source(
        doc_name="d",
        excerpt="e",
        node_path="n",
        status="superseded",
        approval_date="1398/01/01",
        amendment_date="1398/02/01",
        effective_date="1398/07/01",
        valid_until="1400/12/29",
        parent_doc_id="doc-0",
        superseded_by="new",
    )
    assert source.status == "superseded"
    assert source.amendment_date == "1398/02/01"
    assert source.valid_until == "1400/12/29"
    assert source.parent_doc_id == "doc-0"
    assert source.superseded_by == "new"
