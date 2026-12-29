# -*- coding: utf-8 -*-
"""Deterministic form registry / attachment rules (no network, no LLM)."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from services import forms_service, rag_service

FORM_SOURCE = {
    "doc_id": "bachelor-form-001",
    "doc_type": "form",
    "chunk_kind": "form",
    "doc_name": "فرم دفاع از پروژه کارشناسی.md",
    "regulation_title": "فرم دفاع از پروژه کارشناسی",
    "excerpt": "فرم: فرم دفاع از پروژه کارشناسی",
    "node_path": "فرم",
}
FORM_SOURCE_DR = {
    "doc_id": "doctorate-form-008",
    "doc_type": "form",
    "chunk_kind": "form",
    "doc_name": "فرم خروج از کشور - دکتری.md",
    "regulation_title": "فرم خروج از کشور دانشجویان دکتری",
    "excerpt": "درخواست خروج از کشور دانشجویان مشمول (دکتری)",
    "node_path": "فرم",
}
FORM_SOURCE_M = {
    "doc_id": "master-form-002",
    "doc_type": "form",
    "chunk_kind": "form",
    "doc_name": "فرم خروج از کشور دانشجویان کارشناسی ارشد.md",
    "regulation_title": "فرم خروج از کشور دانشجویان کارشناسی ارشد",
    "excerpt": "درخواست خروج از کشور دانشجویان مشمول (کارشناسی ارشد)",
    "node_path": "فرم",
}
SEMINAR_NEW = {
    "doc_id": "doctorate-form-003",
    "doc_type": "form",
    "chunk_kind": "form",
}
SEMINAR_OLD = {
    "doc_id": "doctorate-form-004",
    "doc_type": "form",
    "chunk_kind": "form",
}


def test_registry_loads_all_27_forms():
    forms = forms_service.list_forms()
    assert len(forms) == 27
    by_id = {f["doc_id"]: f for f in forms}
    assert by_id["doctorate-form-008"]["available_degrees"] == ["doctorate"]
    for general in (
        "doctorate-form-011",
        "doctorate-form-013",
        "doctorate-form-017",
        "master-form-003",
        "master-form-008",
    ):
        assert set(by_id[general]["available_degrees"]) == {
            "bachelor",
            "master",
            "doctorate",
        }
    assert by_id["doctorate-form-003"]["version_group"] == "doctorate_seminar_request"
    assert by_id["doctorate-form-003"]["version_rank"] > by_id["doctorate-form-004"]["version_rank"]
    expected_files = {
        "بachelor-form-001.doc",
        "master-form-005.docx",
        "master-form-001.pdf",
    }
    names = {
        f["doc_id"]: forms_service.download_filename(f) for f in forms
    }
    for doc_id, name in names.items():
        assert name
        assert "/" not in name and "\\" not in name
    assert names["bachelor-form-001"].endswith(".doc")
    assert names["master-form-005"].endswith(".docx")
    assert names["master-form-001"].endswith(".pdf")
    assert any(name.endswith(".pdf") for name in names.values())
    assert any(name.endswith(".docx") for name in names.values())
    assert any(name.endswith(".doc") for name in names.values())
    assert expected_files  # documents the expected format coverage above


@pytest.mark.parametrize(
    "question,expected",
    [
        ("فرم دفاع از پروژه کارشناسی را بفرست", True),
        ("فرم خروج از کشور دکتری رو بفرست", True),
        ("لطفا فرم مهمانی تک‌درس را ارسال کنید", True),
        ("فرم سمینار دکتری رو می‌خوام", True),
        ("فرم خروج از کشور را از کجا بگیرم؟", False),
        ("چطور فرم خروج از کشور را دانلود کنم؟", False),
        ("فرم دفاع از پروژه کارشناسی چیست؟", False),
        ("می‌خواهم بدانم فرم مهمانی تک‌درس چه شرایطی دارد؟", False),
        ("فرم دفاع از پروژه کارشناسی حداکثر چند روز قبل از دفاع باید تحویل شود؟", False),
        ("سلام", False),
    ],
)
def test_explicit_request_detection(question, expected):
    assert forms_service.is_explicit_form_request(question) is expected


def test_explicit_request_attaches_newer_version_and_exposes_other():
    result = forms_service.build_turn_forms("فرم سمینار دکتری رو بفرست")
    assert result["form_offers"] == []
    assert [a["doc_id"] for a in result["attachments"]] == ["doctorate-form-003"]
    attachment = result["attachments"][0]
    assert attachment["download_url"] == "/api/forms/doctorate-form-003/file"
    assert attachment["version_label"] == "نسخه ۱۳۹۳"
    assert [v["doc_id"] for v in attachment["other_versions"]] == ["doctorate-form-004"]
    assert attachment["other_versions"][0]["version_label"] == "نسخه ۱۳۸۸"


def test_explicit_request_for_older_version_inverts_choice():
    result = forms_service.build_turn_forms("فرم سمینار دکتری نسخه ۱۳۸۸ رو بفرست")
    assert [a["doc_id"] for a in result["attachments"]] == ["doctorate-form-004"]
    assert [
        v["doc_id"] for v in result["attachments"][0]["other_versions"]
    ] == ["doctorate-form-003"]


def test_direct_request_with_no_sources_still_attaches_from_registry():
    result = forms_service.build_turn_forms(
        "فرم خروج از کشور دکتری رو بفرست", sources=[]
    )
    assert [a["doc_id"] for a in result["attachments"]] == ["doctorate-form-008"]
    assert result["attachments"][0]["file_ext"] == ".doc"


def test_degree_resolution_for_ambiguous_generic_form():
    master = forms_service.build_turn_forms(
        "فرم خروج از کشور رو بفرست",
        student_facts={"مقطع": "کارشناسی ارشد"},
    )
    assert [a["doc_id"] for a in master["attachments"]] == ["master-form-002"]
    doctorate = forms_service.build_turn_forms(
        "فرم خروج از کشور دکتری رو بفرست",
        student_facts={"مقطع": "کارشناسی ارشد"},
    )
    assert [a["doc_id"] for a in doctorate["attachments"]] == ["doctorate-form-008"]


def test_indirect_question_offers_form_without_attaching():
    result = forms_service.build_turn_forms(
        "فرم دفاع از پروژه کارشناسی حداکثر چند روز قبل از دفاع باید تحویل شود؟",
        sources=[FORM_SOURCE],
        cited_sources_only=True,
    )
    assert result["attachments"] == []
    assert [o["doc_id"] for o in result["form_offers"]] == ["bachelor-form-001"]
    assert "بachelor" not in result["offer_text"]
    assert "فرم دفاع از پروژه کارشناسی" in result["offer_text"]
    assert "آیا مایلید" in result["offer_text"]


def test_source_based_offer_works_for_two_related_forms():
    sources = [SEMINAR_OLD, SEMINAR_NEW]
    result = forms_service.build_turn_forms(
        "تفاوت نسخه‌های فرم سمینار دکتری چیست؟",
        sources=sources,
        cited_sources_only=True,
    )
    assert result["attachments"] == []
    assert [o["doc_id"] for o in result["form_offers"]] == ["doctorate-form-003"]
    assert [v["doc_id"] for v in result["form_offers"][0]["other_versions"]] == [
        "doctorate-form-004"
    ]


def test_newer_version_question_keeps_newest_even_when_old_source_cited():
    result = forms_service.build_turn_forms(
        "کدام نسخه فرم درخواست برگزاری سمینار دکتری جدیدتر است و چه تفاوتی با نسخه قبلی دارد؟",
        sources=[SEMINAR_OLD],
        cited_sources_only=True,
    )
    assert result["attachments"] == []
    assert [o["doc_id"] for o in result["form_offers"]] == ["doctorate-form-003"]
    assert result["form_offers"][0]["version_label"] == "نسخه ۱۳۹۳"
    assert [v["doc_id"] for v in result["form_offers"][0]["other_versions"]] == [
        "doctorate-form-004"
    ]


def test_generic_request_with_old_cited_source_still_attaches_newest():
    result = forms_service.build_turn_forms(
        "فرم سمینار دکتری رو بفرست",
        sources=[SEMINAR_OLD],
        cited_sources_only=True,
    )
    assert [a["doc_id"] for a in result["attachments"]] == ["doctorate-form-003"]
    assert [v["doc_id"] for v in result["attachments"][0]["other_versions"]] == [
        "doctorate-form-004"
    ]


def test_comparison_with_previous_edition_does_not_flip_offer():
    result = forms_service.build_turn_forms(
        "چه تفاوتی بین فرم سمینار دکتری نسخه جدید و نسخه قبلی وجود دارد؟",
        sources=[SEMINAR_NEW, SEMINAR_OLD],
        cited_sources_only=True,
    )
    assert [o["doc_id"] for o in result["form_offers"]] == ["doctorate-form-003"]
    assert [v["doc_id"] for v in result["form_offers"][0]["other_versions"]] == [
        "doctorate-form-004"
    ]


def test_stable_path_ignores_unrelated_form_in_retrieved_sources():
    result = forms_service.build_turn_forms(
        "شرایط مرخصی تحصیلی چیست؟",
        answer="مرخصی حداکثر دو نیمسال است.",
        sources=[FORM_SOURCE],
        cited_sources_only=False,
    )
    assert result["attachments"] == []
    assert result["form_offers"] == []


def test_forms_from_sources_only_accepts_form_sources():
    forms = forms_service.forms_from_sources(
        [
            {"doc_id": "bachelor-regulation-001", "doc_type": "regulation"},
            FORM_SOURCE,
            FORM_SOURCE,
            FORM_SOURCE_DR,
        ]
    )
    assert [f["doc_id"] for f in forms] == [
        "bachelor-form-001",
        "doctorate-form-008",
    ]


async def _collect(events):
    return [event async for event in events]


def test_rag_events_wrapper_appends_offer_and_payload(monkeypatch):
    async def fake_raw(question, session_id, agent_mode="rag", student_facts=None, *,
                       stream=True, history=None, settings=None):
        yield ("meta", {"sources": [FORM_SOURCE], "agent_steps": None, "mock": False})
        yield ("token", "پنج روز قبل از دفاع.")
        yield ("final", {"answer": "پنج روز قبل از دفاع.", "sources": [FORM_SOURCE],
                         "mock": False, "prompt": {}, "truncated": False})

    monkeypatch.setattr(rag_service, "_raw_answer_events", fake_raw)
    events = asyncio.run(
        _collect(
            rag_service.answer_events(
                "فرم دفاع از پروژه کارشناسی حداکثر چند روز قبل از دفاع باید تحویل شود؟",
                1,
            )
        )
    )
    final = next(payload for kind, payload in events if kind == "final")
    tokens = [payload for kind, payload in events if kind == "token"]
    assert [o["doc_id"] for o in final["form_offers"]] == ["bachelor-form-001"]
    assert final["attachments"] == []
    assert "آیا مایلید" in final["answer"]
    assert any("آیا مایلید" in token for token in tokens)
    assert final["sources"] == [FORM_SOURCE]


def test_rag_events_wrapper_attaches_direct_request(monkeypatch):
    async def fake_raw(question, session_id, agent_mode="rag", student_facts=None, *,
                       stream=True, history=None, settings=None):
        yield ("meta", {"sources": [FORM_SOURCE_DR], "agent_steps": None, "mock": False})
        yield ("token", "فرم خروج از کشور دانشجویان دکتری.")
        yield ("final", {"answer": "فرم خروج از کشور دانشجویان دکتری.",
                         "sources": [FORM_SOURCE_DR], "mock": False,
                         "prompt": {}, "truncated": False})

    monkeypatch.setattr(rag_service, "_raw_answer_events", fake_raw)
    result = asyncio.run(
        rag_service.get_answer("فرم خروج از کشور دکتری رو بفرست", 1)
    )
    assert [a["doc_id"] for a in result["attachments"]] == ["doctorate-form-008"]
    assert result["form_offers"] == []
    assert "آیا مایلید" not in result["answer"]


def test_affirmative_reply_helpers_and_negative_reply():
    offer = forms_service.build_turn_forms(
        "فرم دفاع از پروژه کارشناسی چه زمانی تحویل می‌شود؟"
    )["form_offers"][0]
    history = [
        {"role": "assistant", "content": "پاسخ", "form_offers": [offer]},
    ]
    assert rag_service._is_affirmative_form_reply("بله، فایل را بفرست") is True
    assert rag_service._is_affirmative_form_reply("آره بفرست") is True
    assert rag_service._is_affirmative_form_reply("خیر، نیازی نیست") is False
    assert rag_service._is_affirmative_form_reply("نه ممنون") is False
    assert rag_service._pending_form_offers(history)[0]["doc_id"] == "bachelor-form-001"
    assert rag_service._pending_form_offers(
        [{"role": "user", "content": "بله"}]
    ) == []


def test_rag_events_accept_typed_yes_for_pending_offer(monkeypatch):
    offer = forms_service.build_turn_forms(
        "فرم دفاع از پروژه کارشناسی چه زمانی تحویل می‌شود؟"
    )["form_offers"][0]

    async def fail_raw(*args, **kwargs):
        raise AssertionError("raw pipeline must not run for accepted offer")
        yield ("meta", {})  # pragma: no cover

    monkeypatch.setattr(rag_service, "_raw_answer_events", fail_raw)
    history = [
        {"role": "assistant", "content": "آیا مایلید فایل ...؟", "form_offers": [offer]},
    ]
    events = asyncio.run(
        _collect(rag_service.answer_events("بله", 1, history=history))
    )
    final = next(payload for kind, payload in events if kind == "final")
    assert [a["doc_id"] for a in final["attachments"]] == ["bachelor-form-001"]
    assert "برایتان ارسال شد" in final["answer"]
    assert final["form_offers"] == []


def test_download_filename_sanitizes_and_adds_extension():
    assert forms_service.sanitize_download_filename("فرم/تست: ۱", ".pdf") == "فرم تست ۱.pdf"
    assert forms_service.sanitize_download_filename("", ".doc") == "form.doc"

    
