# -*- coding: utf-8 -*-
"""Shared prompt-registry parts and shared source-presentation data."""
from __future__ import annotations

from agentic_v2 import policy_prompt as pp
from prompts import registry
from services import generation_service as gs
from services import source_format

SOURCE = {
    "excerpt": "متن ماده ۹.",
    "node_path": "آیین‌نامه > ماده ۹",
    "regulation_title": "آیین‌نامه آموزشی",
    "regulation_year": 1403,
    "approval_date": "1403/01/01",
    "issued_by": "وزارت علوم",
    "doc_type": "form",
    "status": "superseded",
    "valid_until": "1400/12/29",
    "superseded_by": "آیین‌نامه جدید",
}

STABLE_EXPECTED = (
    "[منبع: آیین‌نامه > ماده ۹]\n"
    "[آیین‌نامه: آیین‌نامه آموزشی | سال تصویب: ۱۴۰۳ | تاریخ تصویب: ۱۴۰۳/۰۱/۰۱ | "
    "مرجع تصویب: وزارت علوم | نوع سند: فرم | وضعیت: منسوخ | "
    "اعتبار تا: ۱۴۰۰/۱۲/۲۹ | جایگزین‌شده با: آیین‌نامه جدید]\n"
    "[هشدار اعتبار منبع: این منبع نسخه جاری نیست (وضعیت: منسوخ). "
    "اعتبار این منبع تا 1400/12/29 بوده و منقضی شده است.]\n"
    "متن ماده ۹."
)

POLICY_EXPECTED = (
    "[آیین‌نامه: آیین‌نامه آموزشی | سال تصویب: 1403 | تاریخ تصویب: 1403/01/01 | "
    "مرجع تصویب: وزارت علوم | نوع سند: فرم | وضعیت: منسوخ | "
    "اعتبار تا: 1400/12/29 | جایگزین‌شده با: آیین‌نامه جدید]\n"
    "[هشدار اعتبار منبع: این منبع نسخه جاری نیست (وضعیت: منسوخ). "
    "اعتبار این منبع تا 1400/12/29 بوده و منقضی شده است.]\n"
    "مسیر/عنوان داخلی سند (برای فهم محتوا، نه برای استناد): آیین‌نامه > ماده ۹\n"
    "متن منبع:\n"
    "متن ماده ۹."
)


def test_table_intent_and_directive_are_shared_aliases():
    assert gs._TABLE_INTENT_RE is registry.TABLE_INTENT_RE
    assert pp._TABLE_INTENT_RE is registry.TABLE_INTENT_RE
    assert gs._wants_table is registry.wants_table
    assert pp._wants_table is registry.wants_table
    assert gs._TABLE_DIRECTIVE is registry.TABLE_DIRECTIVE
    assert pp._TABLE_DIRECTIVE is registry.TABLE_DIRECTIVE


def test_shared_source_preparation_keeps_digit_policy_per_path():
    stable = source_format.prepare_source(SOURCE, persian_digits=True)
    policy = source_format.prepare_source(SOURCE, persian_digits=False)

    assert "سال تصویب: ۱۴۰۳" in stable.identity
    assert "اعتبار تا: ۱۴۰۰/۱۲/۲۹" in stable.identity
    assert "سال تصویب: 1403" in policy.identity
    assert "اعتبار تا: 1400/12/29" in policy.identity
    assert "نوع سند: فرم" in stable.identity
    assert "نوع سند: فرم" in policy.identity
    assert stable.warning == policy.warning
    assert "نسخه جاری نیست" in stable.warning


def test_stable_and_policy_source_rendering_is_byte_identical_to_baseline():
    assert gs._format_source(SOURCE) == STABLE_EXPECTED
    assert pp._format_source(SOURCE) == POLICY_EXPECTED
