# -*- coding: utf-8 -*-
"""PE-T01: prompt id/version must be observable in logs and turn metadata.

No DB columns are involved in this task; the metadata rides the existing event
contract so the router can expose it without changing answer behaviour.
"""
from __future__ import annotations

import asyncio
import logging

from agentic_v2 import pipeline as v2
from agentic_v2 import policy_prompt
from schemas import ChatQueryResponse
from services import generation_service, rag_service

SOURCE = {
    "doc_name": "آیین‌نامه",
    "excerpt": "متن ماده یک.",
    "node_path": "آیین‌نامه > ماده ۱",
    "score": 1.0,
}

EXPECTED = {"id": "citation.live", "version": "legacy-v4"}
EXPECTED_POLICY = {"id": "policy.live", "version": "legacy-v4"}


def _collect(agen):
    async def run():
        return [event async for event in agen]

    return asyncio.run(run())


def test_prompt_metadata_is_stable_for_both_live_paths():
    assert generation_service.prompt_metadata() == EXPECTED
    assert policy_prompt.prompt_metadata() == EXPECTED_POLICY
    assert generation_service.PROMPT_VERSION == "legacy-v4"
    assert policy_prompt.PROMPT_VERSION == "legacy-v4"


def test_build_prompt_logs_prompt_identity(caplog):
    caplog.set_level(logging.INFO)
    generation_service.build_prompt("سوال", [dict(SOURCE)])
    assert "prompt_id=citation.live" in caplog.text
    assert "prompt_version=legacy-v4" in caplog.text


def test_build_policy_messages_logs_prompt_identity(caplog):
    caplog.set_level(logging.INFO)
    policy_prompt.build_policy_messages("سوال", [dict(SOURCE)])
    assert "prompt_id=policy.live" in caplog.text
    assert "prompt_version=legacy-v4" in caplog.text


def test_stable_final_event_carries_prompt_metadata():
    events = _collect(rag_service._generate_events("سوال بی‌جواب", [], None))
    meta = events[0][1]
    final = events[-1][1]
    assert meta["prompt"] == EXPECTED
    assert final["prompt"] == EXPECTED


def test_get_answer_preserves_prompt_metadata(monkeypatch):
    async def fake_events(*args, **kwargs):
        yield (
            "meta",
            {"sources": [], "agent_steps": None, "mock": False, "prompt": EXPECTED},
        )
        yield (
            "final",
            {"answer": "پاسخ", "mock": False, "prompt": EXPECTED},
        )

    monkeypatch.setattr(rag_service, "answer_events", fake_events)
    result = asyncio.run(rag_service.get_answer("سوال", 1))
    assert result["prompt"] == EXPECTED


def test_agentic_meta_and_final_carry_prompt_metadata(monkeypatch):
    async def fake_collect(question, history, student_facts=None):
        return {
            "sources": [dict(SOURCE)],
            "condensed": None,
            "fusion": "single",
            "pool_size": 1,
            "retrieval": None,
        }

    async def fake_stream(messages, *, temperature, max_tokens, finish_state=None):
        yield "پاسخ بدون ارجاع"

    monkeypatch.setattr(v2.rag_remote, "is_enabled", lambda: True)
    monkeypatch.setattr(v2, "collect_evidence", fake_collect)
    monkeypatch.setattr(v2, "_stream_chat", fake_stream)

    events = _collect(v2.answer_events("سوال", 1, "rag"))
    meta = events[0][1]
    final = events[-1][1]
    assert meta["prompt"] == EXPECTED_POLICY
    assert final["prompt"] == EXPECTED_POLICY


def test_non_streaming_response_schema_exposes_prompt_metadata():
    response = ChatQueryResponse(
        answer="پاسخ",
        sources=[],
        session_id=1,
        prompt_id="citation.live",
        prompt_version="legacy-v4",
    )
    assert response.prompt_id == "citation.live"
    assert response.prompt_version == "legacy-v4"
