# -*- coding: utf-8 -*-
"""PE-T31 citation verifier scaffold tests (no model/network calls)."""
from __future__ import annotations

import asyncio

import pytest

import config
from agentic_v2 import citation_verifier as cv
from agentic_v2 import pipeline as v2
from services import generation_service as gs
from services import rag_service

SOURCE = {
    "doc_name": "آیین‌نامه",
    "excerpt": "حداکثر ۱۸ واحد.",
    "node_path": "ماده ۹",
    "status": "current",
}


def _run(coro):
    return asyncio.run(coro)


def test_null_verifier_always_unknown():
    result = _run(cv.NullVerifier().verify("claim", SOURCE))
    assert result.status == "unknown"
    assert result.verifier_name == "null"


def test_fake_verifier_supported_unsupported_unknown():
    verifier = cv.FakeVerifier(statuses=["supported", "unsupported", "unknown"])
    assert _run(verifier.verify("c1", SOURCE)).status == "supported"
    assert _run(verifier.verify("c2", SOURCE)).status == "unsupported"
    assert _run(verifier.verify("c3", SOURCE)).status == "unknown"


def test_verification_result_rejects_invalid_status():
    with pytest.raises(ValueError):
        cv.VerificationResult(status="maybe", reason="x", verifier_name="fake")


def test_extract_claim_units_keeps_only_cited_sentences():
    units = cv.extract_claim_units("یک جمله. جمله دوم [1]. جمله سوم [2][3]", 3)
    assert len(units) == 2
    assert units[0].indices == (1,)
    assert units[1].indices == (2, 3)


def test_verify_answer_counts_pairs_without_editing():
    async def run():
        return await cv.verify_answer(
            "جمله اول [1]. جمله دوم [2].",
            [SOURCE, SOURCE],
            verifier=cv.FakeVerifier(default_status="supported"),
        )

    result = _run(run())
    assert result["mode"] == "log"
    assert result["claim_count"] == 2
    assert result["pair_count"] == 2
    assert result["status_counts"]["supported"] == 2
    assert len(result["results"]) == 2


def test_get_verifier_modes():
    assert cv.get_verifier("off") is None
    # `log` now prefers the real LLM verifier when LM Studio is configured, and
    # degrades to the NullVerifier (all `unknown`) when it is not.
    assert isinstance(cv.get_verifier("log"), (cv.NullVerifier, cv.LlmVerifier))
    assert cv.get_verifier("unknown") is None


def test_v2_log_mode_adds_verification_without_changing_answer(monkeypatch):
    captured = []
    monkeypatch.setattr(
        v2.system_events,
        "record",
        lambda code, message, **kwargs: captured.append(code),
    )
    monkeypatch.setattr(config, "CITATION_VERIFIER_MODE", "log")
    monkeypatch.setattr(
        v2.cv, "get_verifier", lambda mode: cv.FakeVerifier(default_status="supported")
    )

    async def fake_collect(question, history, student_facts=None):
        return {
            "sources": [dict(SOURCE)],
            "condensed": None,
            "fusion": "single",
            "pool_size": 1,
            "retrieval": None,
        }

    async def fake_stream(messages, *, temperature, max_tokens, finish_state=None):
        yield "متن پاسخ [1]"

    monkeypatch.setattr(v2.rag_remote, "is_enabled", lambda: True)
    monkeypatch.setattr(v2, "collect_evidence", fake_collect)
    monkeypatch.setattr(v2, "_stream_chat", fake_stream)
    monkeypatch.setattr(config, "STRUCTURED_POLICY_MODE", "shadow")

    async def run():
        return [event async for event in v2.answer_events("سوال", 1, "rag")]

    events = _run(run())
    final = events[-1][1]
    assert final["answer"] == "متن پاسخ [1]"
    verification = final["citation_verification"]
    assert verification["status_counts"]["supported"] == 1
    assert verification["results"][0]["claim"] == "متن پاسخ [1]"
    assert "citation_verification" in captured


def test_v2_off_mode_omits_verification(monkeypatch):
    called = []
    monkeypatch.setattr(config, "CITATION_VERIFIER_MODE", "off")
    monkeypatch.setattr(
        v2.cv, "get_verifier", lambda mode: called.append(mode)
    )

    async def fake_collect(question, history, student_facts=None):
        return {
            "sources": [dict(SOURCE)],
            "condensed": None,
            "fusion": "single",
            "pool_size": 1,
            "retrieval": None,
        }

    async def fake_stream(messages, *, temperature, max_tokens, finish_state=None):
        yield "متن پاسخ [1]"

    monkeypatch.setattr(v2.rag_remote, "is_enabled", lambda: True)
    monkeypatch.setattr(v2, "collect_evidence", fake_collect)
    monkeypatch.setattr(v2, "_stream_chat", fake_stream)
    monkeypatch.setattr(config, "STRUCTURED_POLICY_MODE", "shadow")

    async def run():
        return [event async for event in v2.answer_events("سوال", 1, "rag")]

    final = _run(run())[-1][1]
    assert "citation_verification" not in final
    assert called == []


def test_stable_log_mode_adds_verification(monkeypatch):
    monkeypatch.setattr(config, "CITATION_VERIFIER_MODE", "log")
    monkeypatch.setattr(
        rag_service.cv,
        "get_verifier",
        lambda mode: cv.FakeVerifier(default_status="unknown"),
    )

    async def fake_stream(question, sources, *, temperature, max_tokens,
                          student_facts=None, finish_state=None):
        yield "متن پاسخ [1]"

    monkeypatch.setattr(gs, "stream_generate", fake_stream)
    # collect the async generator explicitly
    async def collect():
        return [
            event
            async for event in rag_service._generate_events(
                "سوال", [dict(SOURCE)], None
            )
        ]

    final = _run(collect())[-1][1]
    assert final["answer"] == "متن پاسخ [1]"
    assert final["citation_verification"]["verifier"] == "fake"
    assert final["citation_verification"]["status_counts"]["unknown"] == 1
