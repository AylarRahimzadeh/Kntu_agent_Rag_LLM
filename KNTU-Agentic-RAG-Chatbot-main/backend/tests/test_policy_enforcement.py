# -*- coding: utf-8 -*-
"""PE-T20 enforcement: citation/confidence/decision rules + pipeline wiring."""
from __future__ import annotations

import asyncio
import json

import config
from agentic_v2 import pipeline as v2
from agentic_v2 import policy_decision as pd
from agentic_v2 import policy_prompt as pp

CURRENT_SOURCE = {
    "doc_name": "آیین‌نامه جاری",
    "excerpt": "حداکثر ۱۸ واحد.",
    "node_path": "ماده ۹",
    "status": "current",
    "valid_until": "2099-12-31",
}

STALE_SOURCE = {
    "doc_name": "آیین‌نامه قدیمی",
    "excerpt": "حداکثر ۱۴ واحد.",
    "node_path": "ماده ۱۴",
    "status": "superseded",
    "valid_until": "2020-01-01",
}


def _raw(**overrides):
    payload = {
        "decision": "answer",
        "answer_markdown": "حداکثر ۱۸ واحد است. [1]",
        "citations": [1],
        "confidence": 0.9,
        "missing_info": [],
        "followup_question": None,
        "risk_flags": [],
    }
    payload.update(overrides)
    return json.dumps(payload, ensure_ascii=False)


def _decision(**overrides):
    payload = {
        "decision": "answer",
        "answer_markdown": "حداکثر ۱۸ واحد است. [1]",
        "citations": [1],
        "confidence": 0.9,
    }
    payload.update(overrides)
    return pd.PolicyDecision(**payload)


def test_enforce_answer_with_valid_citation():
    result = pd.enforce_policy_decision(_decision(), [CURRENT_SOURCE])
    assert result.decision == "answer"
    assert result.citations == [1]
    assert "answer_without_citation" not in result.risk_flags


def test_enforce_answer_requires_in_text_citation():
    result = pd.enforce_policy_decision(
        _decision(answer_markdown="بدون ارجاع", citations=[1]),
        [CURRENT_SOURCE],
    )
    assert result.decision == "clarify"
    assert result.citations == []
    assert "answer_without_citation" in result.risk_flags


def test_enforce_missing_citation_can_decline():
    result = pd.enforce_policy_decision(
        _decision(answer_markdown="بدون ارجاع", citations=[]),
        [CURRENT_SOURCE],
        missing_citation_action="decline",
    )
    assert result.decision == "decline"
    assert result.degraded is True


def test_enforce_low_confidence_downgrades_answer():
    result = pd.enforce_policy_decision(
        _decision(confidence=0.2), [CURRENT_SOURCE]
    )
    assert result.decision == "clarify"
    assert "low_confidence" in result.risk_flags


def test_enforce_social_strips_citations():
    result = pd.enforce_policy_decision(
        _decision(
            decision="social",
            answer_markdown="سلام! [1]",
            citations=[1],
            confidence=0.9,
        ),
        [CURRENT_SOURCE],
    )
    assert result.decision == "social"
    assert result.citations == []
    assert "[1]" not in result.answer_markdown


def test_enforce_decline_and_redirect_strip_citations():
    for decision in ("decline", "redirect"):
        result = pd.enforce_policy_decision(
            _decision(
                decision=decision,
                answer_markdown="متن [1]",
                citations=[1],
            ),
            [CURRENT_SOURCE],
        )
        assert result.decision == decision
        assert result.citations == []
        assert "[1]" not in result.answer_markdown


def test_enforce_clarify_keeps_only_text_citations():
    result = pd.enforce_policy_decision(
        _decision(
            decision="clarify",
            answer_markdown="بخش پاسخ [2]",
            citations=[1, 2],
            confidence=0.8,
        ),
        [CURRENT_SOURCE, CURRENT_SOURCE],
    )
    assert result.decision == "clarify"
    assert result.citations == [2]


def test_enforce_stale_source_risk_flag():
    # C3: a cited source that is stale/superseded must not stand alone.
    result = pd.enforce_policy_decision(_decision(), [STALE_SOURCE])
    assert result.decision == "decline"
    assert result.citations == []
    assert "stale_source" in result.risk_flags
    assert "only_stale_sources" in result.risk_flags


def test_enforce_out_of_range_citation_is_filtered():
    result = pd.enforce_policy_decision(
        _decision(answer_markdown="متن [9]", citations=[9]), [CURRENT_SOURCE]
    )
    assert result.decision == "clarify"
    assert result.citations == []
    assert "answer_without_citation" in result.risk_flags


def test_enforce_degraded_returns_safe_decline():
    result = pd.enforce_policy_decision(
        pd.safe_decline("policy_parse_failed"), [CURRENT_SOURCE]
    )
    assert result.decision == "decline"
    assert result.degraded is True
    assert result.citations == []


def test_policy_metadata_fields():
    meta = pd.policy_metadata(
        _decision(), policy_version="policy-structured-v1", mode="enforce"
    )
    assert meta["decision"] == "answer"
    assert meta["confidence"] == 0.9
    assert meta["policy_version"] == "policy-structured-v1"
    assert meta["mode"] == "enforce"


def test_structured_prompt_contains_json_contract():
    messages, kept = pp.build_structured_policy_messages(
        "سوال", [dict(CURRENT_SOURCE)]
    )
    assert kept == 1
    system = messages[0]["content"]
    assert "answer_markdown" in system
    assert "decision" in system
    assert "citations" in system
    assert "JSON" in system
    assert pp.STRUCTURED_PROMPT_ID == "policy.structured"
    assert pp.STRUCTURED_PROMPT_VERSION == "policy-structured-v1"


def _run_enforce(monkeypatch, responses):
    calls = []

    async def fake_collect(question, history, student_facts=None):
        return {
            "sources": [dict(CURRENT_SOURCE)],
            "condensed": None,
            "fusion": "single",
            "pool_size": 1,
            "retrieval": None,
        }

    async def fake_chat(messages, *, temperature, max_tokens, finish_state=None):
        calls.append(messages)
        return responses.pop(0)

    monkeypatch.setattr(v2.rag_remote, "is_enabled", lambda: True)
    monkeypatch.setattr(v2, "collect_evidence", fake_collect)
    monkeypatch.setattr(v2, "_chat", fake_chat)
    monkeypatch.setattr(config, "STRUCTURED_POLICY_MODE", "enforce")
    monkeypatch.setattr(config, "STRUCTURED_POLICY_MIN_CONFIDENCE", 0.6)
    monkeypatch.setattr(
        config, "STRUCTURED_POLICY_MISSING_CITATION_ACTION", "clarify"
    )

    async def run():
        return [event async for event in v2.answer_events("سوال", 1, "rag")]

    return asyncio.run(run()), calls


def test_pipeline_enforce_uses_structured_answer_and_sources(monkeypatch):
    events, calls = _run_enforce(monkeypatch, [ _raw() ])
    assert len(calls) == 1
    meta = events[0][1]
    final = events[-1][1]
    assert meta["prompt"]["id"] == "policy.structured"
    assert final["policy"]["decision"] == "answer"
    assert final["answer"] == "حداکثر ۱۸ واحد است. [1]"
    assert [s["doc_name"] for s in final["sources"]] == ["آیین‌نامه جاری"]


def test_pipeline_enforce_retries_invalid_json(monkeypatch):
    events, calls = _run_enforce(monkeypatch, ["not json", _raw()])
    assert len(calls) == 2
    final = events[-1][1]
    assert final["policy"]["decision"] == "answer"
    assert final["answer"] == "حداکثر ۱۸ واحد است. [1]"


def test_pipeline_enforce_falls_back_after_two_invalid_outputs(monkeypatch):
    events, calls = _run_enforce(monkeypatch, ["bad", "still bad"])
    assert len(calls) == 2
    final = events[-1][1]
    assert final["policy"]["decision"] == "decline"
    assert final["policy"]["degraded"] is True
    assert final["sources"] == []


def test_pipeline_enforce_social_has_no_sources(monkeypatch):
    raw = _raw(
        decision="social",
        answer_markdown="سلام! [1]",
        citations=[1],
    )
    events, _ = _run_enforce(monkeypatch, [raw])
    final = events[-1][1]
    assert final["policy"]["decision"] == "social"
    assert final["sources"] == []
    assert "[1]" not in final["answer"]
