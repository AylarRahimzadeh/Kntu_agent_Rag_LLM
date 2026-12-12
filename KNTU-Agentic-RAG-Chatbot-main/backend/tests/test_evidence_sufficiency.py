# -*- coding: utf-8 -*-
"""C1: evidence sufficiency classifier and its decision downgrades."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from agentic_v2 import evidence  # noqa: E402
from agentic_v2 import policy_decision as pd  # noqa: E402

SOURCES = [{"excerpt": "حداقل واحد کارشناسی ۱۴۰ واحد است.", "score": 0.8}]


def _decision(**overrides):
    payload = {
        "decision": "answer",
        "answer_markdown": "۱۴۰ واحد است. [1]",
        "citations": [1],
        "confidence": 0.9,
    }
    payload.update(overrides)
    return pd.PolicyDecision(**payload)


def test_parse_accepts_levels():
    assert evidence._parse('{"level": "partial", "confidence": 0.7}') == {
        "level": "partial",
        "confidence": 0.7,
        "reason": "",
    }
    assert evidence._parse('{"level": "maybe"}') is None
    assert evidence._parse("nope") is None


def test_assess_without_sources_is_none():
    result = asyncio.run(evidence.assess("سوال", []))
    assert result.level == "none"
    assert result.confidence == 1.0


def test_assess_without_model_is_unknown(monkeypatch):
    monkeypatch.setattr(config, "LMSTUDIO_BASE_URL", "")
    result = asyncio.run(evidence.assess("سوال", SOURCES))
    assert result.level == "unknown"


def test_enforce_none_declines():
    result = evidence.apply_sufficiency(
        _decision(), evidence.EvidenceAssessment("none", 0.9, "irrelevant")
    )
    assert result.decision == "decline"
    assert result.citations == []


def test_enforce_partial_clarifies():
    result = evidence.apply_sufficiency(
        _decision(), evidence.EvidenceAssessment("partial", 0.8, "incomplete")
    )
    assert result.decision == "clarify"
    assert result.citations == []
    assert "partial_evidence" in result.risk_flags


def test_enforce_sufficient_keeps_answer():
    decision = _decision()
    result = evidence.apply_sufficiency(
        decision, evidence.EvidenceAssessment("sufficient", 0.9, "ok")
    )
    assert result.decision == "answer"


def test_unknown_or_low_confidence_never_downgrades():
    decision = _decision()
    assert evidence.apply_sufficiency(
        decision, evidence.EvidenceAssessment("unknown", 0.9, "down")
    ).decision == "answer"
    assert evidence.apply_sufficiency(
        decision, evidence.EvidenceAssessment("none", 0.2, "unsure")
    ).decision == "answer"


def test_non_answer_decisions_are_untouched():
    decision = _decision(decision="clarify", citations=[])
    result = evidence.apply_sufficiency(
        decision, evidence.EvidenceAssessment("none", 0.9, "x")
    )
    assert result.decision == "clarify"
