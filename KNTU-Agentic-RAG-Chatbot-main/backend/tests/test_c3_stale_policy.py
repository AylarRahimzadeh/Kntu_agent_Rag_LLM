# -*- coding: utf-8 -*-
"""C3: stale/superseded evidence gate + disclaimers.

Deterministic post-generation enforcement (no LLM):
- only stale/expired cited sources → decline;
- mixed sources → prepend a stale warning;
- sensitive topics → append a hand-off disclaimer.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agentic_v2 import policy_decision as pd  # noqa: E402

CURRENT = {
    "doc_name": "آیین‌نامه جاری",
    "excerpt": "حداکثر ۱۸ واحد.",
    "node_path": "ماده ۹",
    "status": "current",
    "valid_until": "2099-12-31",
}
STALE = {
    "doc_name": "آیین‌نامه قدیمی",
    "excerpt": "حداکثر ۱۴ واحد.",
    "node_path": "ماده ۱۴",
    "status": "superseded",
    "valid_until": "2020-01-01",
}


def _decision(**overrides):
    payload = {
        "decision": "answer",
        "answer_markdown": "حداکثر ۱۸ واحد است. [1]",
        "citations": [1],
        "confidence": 0.9,
    }
    payload.update(overrides)
    return pd.PolicyDecision(**payload)


def test_only_stale_sources_decline():
    result = pd.enforce_policy_decision(
        _decision(answer_markdown="حداکثر ۱۴ واحد است. [1]"), [STALE]
    )
    assert result.decision == "decline"
    assert result.citations == []
    assert "only_stale_sources" in result.risk_flags
    assert pd.STALE_ONLY_MESSAGE in result.answer_markdown


def test_mixed_sources_get_a_stale_disclaimer():
    result = pd.enforce_policy_decision(
        _decision(answer_markdown="هر دو مورد است. [1][2]", citations=[1, 2]),
        [CURRENT, STALE],
    )
    assert result.decision == "answer"
    assert result.answer_markdown.startswith(pd.STALE_DISCLAIMER)
    assert "stale_disclaimer_added" in result.repairs


def test_sensitive_topic_gets_a_disclaimer():
    result = pd.enforce_policy_decision(
        _decision(answer_markdown="طبق ماده ۹ ... [1]"),
        [CURRENT],
        question="شرایط شکایت از رأی کمیته انضباطی چیست؟",
    )
    assert result.answer_markdown.rstrip().endswith(pd.SENSITIVE_DISCLAIMER)
    assert "sensitive_disclaimer_added" in result.repairs


def test_clean_answer_is_untouched():
    result = pd.enforce_policy_decision(
        _decision(answer_markdown="حداکثر ۱۸ واحد است. [1]"),
        [CURRENT],
        question="حداکثر واحد هر نیمسال چقدر است؟",
    )
    assert result.decision == "answer"
    assert result.answer_markdown == "حداکثر ۱۸ واحد است. [1]"
    assert "stale_disclaimer_added" not in result.repairs
    assert "sensitive_disclaimer_added" not in result.repairs


def test_stale_flag_survives_for_telemetry():
    result = pd.enforce_policy_decision(
        _decision(answer_markdown="حداکثر ۱۴ واحد است. [1]"), [STALE]
    )
    assert "stale_source" in result.risk_flags
