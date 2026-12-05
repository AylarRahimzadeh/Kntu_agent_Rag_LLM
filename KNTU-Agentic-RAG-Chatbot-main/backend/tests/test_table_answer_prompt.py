"""Table-answer prompt guards (stable + agentic v2)."""

from __future__ import annotations

from agentic_v2 import policy_prompt
from services import generation_service

SOURCE = {
    "doc_name": "برنامه درسی",
    "excerpt": "کنترل مدرن — ۳ واحد",
    "node_path": "برنامه درسی > دروس تخصصی",
    "score": 1.0,
    "retriever": "hybrid",
    "regulation_title": "برنامه درسی کارشناسی ارشد",
    "regulation_year": 1402,
}


def test_table_intent_is_detected():
    assert generation_service._wants_table("جدول دروس تخصصی اختیاری را بده")
    assert generation_service._wants_table("دروس عمومی را مقایسه کن")
    assert not generation_service._wants_table("شرایط مرخصی تحصیلی چیست؟")


def test_stable_prompt_contains_table_directive():
    prompt, kept = generation_service.build_prompt(
        "جدول دروس تخصصی اختیاری را بده", [SOURCE]
    )
    assert kept == 1
    assert "جدول Markdown" in prompt
    assert "| --- | --- |" in prompt


def test_policy_prompt_contains_table_directive():
    messages, kept = policy_prompt.build_policy_messages(
        "جدول دروس تخصصی اختیاری را بده", [SOURCE]
    )
    assert kept == 1
    assert messages[0]["role"] == "system"
    assert "جدول Markdown" in messages[0]["content"]
    assert "| --- | --- |" in messages[0]["content"]
