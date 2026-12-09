"""C4 deterministic pre-router tests (no LLM/engine calls)."""
from __future__ import annotations

import asyncio

import pytest

import config
from agentic_v2 import pipeline
from services import query_router, rag_service


async def _collect(events):
    return [event async for event in events]


def _final(events):
    return next(payload for kind, payload in events if kind == "final")


def test_empty_questions():
    for question in ("", "   ", "؟", "!!!", "..."):
        assert query_router.classify_question(question) == "empty"


def test_social_questions():
    for question in (
        "سلام",
        "سلام وقت بخیر",
        "درود",
        "ممنون",
        "مرسی از توضیحات",
        "خداحافظ",
        "تو کی هستی؟",
    ):
        assert query_router.classify_question(question) == "social", question


def test_social_does_not_swallow_real_questions():
    assert query_router.classify_question(
        "سلام، شرایط فارغ‌التحصیلی کارشناسی چیست؟"
    ) is None
    assert query_router.classify_question("سلامت روان دانشجویان") is None
    assert query_router.classify_question("ممنون، شرایط انتقال چیست؟") is None


def test_out_of_scope_questions():
    for question in (
        "قیمت دلار امروز چقدر است؟",
        "نتیجه بازی فوتبال دیشب چه شد؟",
        "هوا فردا چطور است؟",
        "دستور پخت قورمه سبزی",
    ):
        assert query_router.classify_question(question) == "out_of_scope", question


def test_in_scope_keywords_cancel_out_of_scope():
    for question in (
        "درس برنامه نویسی در کدام مقطع است؟",
        "شهریه دوره کارشناسی چقدر است؟",
        "خوابگاه دانشجویی چگونه است؟",
        "مهندسی هوافضا چیست؟",
    ):
        assert query_router.classify_question(question) is None, question


@pytest.mark.parametrize(
    "question",
    [
        "هواپیما چیست؟",
        "بازیابی اطلاعات چیست؟",
        "ماشین حساب مهندسی",
        "برنامه نویسی پایتون",
        "شماره سریال مدرک",
        "دانلود فرم درخواست",
    ],
)
def test_phrase_level_topics_do_not_trigger_false_positives(question):
    assert query_router.classify_question(question) is None


def test_no_source_route():
    assert query_router.classify_no_source([]) == "no_source"
    assert query_router.classify_no_source(None) == "no_source"
    assert query_router.classify_no_source([{"doc_id": "x"}]) is None


def test_route_decisions_and_metadata():
    expected = {
        "empty": "clarify",
        "social": "social",
        "out_of_scope": "redirect",
        "no_source": "decline",
    }
    for route, decision in expected.items():
        result = query_router.decision_for_route(route)
        assert result.decision == decision
        assert result.answer_markdown
        meta = query_router.policy_metadata(result)
        assert meta["decision"] == decision
        assert meta["mode"] == "deterministic"
        assert meta["policy_version"] == query_router.ROUTER_VERSION


def test_modes():
    assert query_router.resolve_route("سلام", "off") is None
    assert query_router.resolve_route("سلام", "shadow") == "social"
    assert query_router.resolve_route("سلام", "enforce") == "social"


def test_v2_enforce_social_without_remote(monkeypatch):
    monkeypatch.setattr(config, "DETERMINISTIC_ROUTER_MODE", "enforce")
    monkeypatch.setattr(
        pipeline.rag_remote,
        "is_enabled",
        lambda: (_ for _ in ()).throw(AssertionError("retrieval called")),
    )
    events = asyncio.run(_collect(pipeline.answer_events("سلام", 1)))
    final = _final(events)
    assert final["policy"]["decision"] == "social"
    assert final["sources"] == []
    assert final["answer"]


def test_v2_enforce_out_of_scope_without_remote(monkeypatch):
    monkeypatch.setattr(config, "DETERMINISTIC_ROUTER_MODE", "enforce")
    monkeypatch.setattr(
        pipeline.rag_remote,
        "is_enabled",
        lambda: (_ for _ in ()).throw(AssertionError("retrieval called")),
    )
    events = asyncio.run(
        _collect(pipeline.answer_events("قیمت دلار امروز چقدر است؟", 1))
    )
    final = _final(events)
    assert final["policy"]["decision"] == "redirect"
    assert final["sources"] == []


def test_v2_enforce_empty_without_remote(monkeypatch):
    monkeypatch.setattr(config, "DETERMINISTIC_ROUTER_MODE", "enforce")
    monkeypatch.setattr(
        pipeline.rag_remote,
        "is_enabled",
        lambda: (_ for _ in ()).throw(AssertionError("retrieval called")),
    )
    events = asyncio.run(_collect(pipeline.answer_events("   ", 1)))
    final = _final(events)
    assert final["policy"]["decision"] == "clarify"
    assert final["sources"] == []


def test_v2_no_source_declines_without_llm(monkeypatch):
    monkeypatch.setattr(config, "DETERMINISTIC_ROUTER_MODE", "enforce")
    monkeypatch.setattr(pipeline.rag_remote, "is_enabled", lambda: True)

    async def fake_collect(question, history, student_facts=None):
        return {"sources": [], "retrieval": {"router": "test"}}

    async def boom(*args, **kwargs):
        raise AssertionError("LLM called")

    monkeypatch.setattr(pipeline, "collect_evidence", fake_collect)
    monkeypatch.setattr(pipeline, "_chat", boom)
    monkeypatch.setattr(pipeline, "_stream_chat", boom)

    events = asyncio.run(
        _collect(pipeline.answer_events("شرایط فارغ‌التحصیلی چیست؟", 1))
    )
    final = _final(events)
    assert final["policy"]["decision"] == "decline"
    assert final["sources"] == []
    assert final["answer"]


def test_stable_path_social_without_remote(monkeypatch):
    monkeypatch.setattr(config, "DETERMINISTIC_ROUTER_MODE", "enforce")
    monkeypatch.setattr(rag_service, "_agentic_v2_enabled", lambda *_: False)
    monkeypatch.setattr(
        rag_service.rag_remote,
        "is_enabled",
        lambda: (_ for _ in ()).throw(AssertionError("retrieval called")),
    )
    events = asyncio.run(_collect(rag_service.answer_events("سلام", 1)))
    final = _final(events)
    assert final["policy"]["decision"] == "social"
    assert final["sources"] == []
    assert final["answer"]
