# -*- coding: utf-8 -*-
"""PE-T23: oversized-source handling and the final input-token hard cap."""
from __future__ import annotations

import config
from agentic_v2 import policy_prompt as pp
from services import generation_service as gs

HUGE_CHARS = 40000  # ~20,000 live tokens (2 chars/token), far above 6000
SMALL = {"excerpt": "متن کوتاه منبع دوم.", "node_path": "بخش ۱"}


def _stable_tokens(prompt: str) -> int:
    return gs._estimate_tokens(prompt)


def _policy_tokens(messages) -> int:
    return sum(pp._estimate_tokens(message.get("content") or "") for message in messages)


def test_stable_drops_oversized_first_source():
    prompt, kept = gs.build_prompt(
        "سوال", [{"excerpt": "م" * HUGE_CHARS, "node_path": "بخش بزرگ"}]
    )
    assert kept == 0
    assert "م" * 1000 not in prompt
    assert _stable_tokens(prompt) <= config.CHAT_MAX_INPUT_TOKENS


def test_stable_oversized_first_does_not_block_smaller_second():
    prompt, kept = gs.build_prompt(
        "سوال",
        [{"excerpt": "م" * HUGE_CHARS, "node_path": "بخش بزرگ"}, dict(SMALL)],
    )
    assert kept == 1
    assert "متن کوتاه منبع دوم." in prompt
    assert "[1]" in prompt
    assert "[2]" not in prompt


def test_policy_drops_oversized_first_source():
    messages, kept = pp.build_policy_messages(
        "سوال", [{"excerpt": "م" * HUGE_CHARS, "node_path": "بخش بزرگ"}]
    )
    assert kept == 0
    assert "م" * 1000 not in messages[0]["content"]
    assert _policy_tokens(messages) <= config.CHAT_MAX_INPUT_TOKENS


def test_policy_oversized_first_does_not_block_smaller_second():
    messages, kept = pp.build_policy_messages(
        "سوال",
        [{"excerpt": "م" * HUGE_CHARS, "node_path": "بخش بزرگ"}, dict(SMALL)],
    )
    assert kept == 1
    assert "SOURCE ID [1]\n" in messages[0]["content"]
    assert "SOURCE ID [2]\n" not in messages[0]["content"]


def test_stable_kept_sources_are_contiguous_after_drop():
    sources = [
        {"excerpt": "م" * HUGE_CHARS, "node_path": "بزرگ"},
        dict(SMALL),
        {"excerpt": "متن سوم.", "node_path": "بخش ۲"},
    ]
    prompt, kept = gs.build_prompt("سوال", sources)
    assert kept == 2
    assert "[1]" in prompt and "[2]" in prompt
    assert "[3]" not in prompt


def test_policy_kept_sources_are_contiguous_after_drop():
    sources = [
        {"excerpt": "م" * HUGE_CHARS, "node_path": "بزرگ"},
        dict(SMALL),
        {"excerpt": "متن سوم.", "node_path": "بخش ۲"},
    ]
    messages, kept = pp.build_policy_messages("سوال", sources)
    system = messages[0]["content"]
    assert kept == 2
    assert "SOURCE ID [1]\n" in system and "SOURCE ID [2]\n" in system
    assert "SOURCE ID [3]\n" not in system


def test_stable_hard_cap_with_huge_memory_and_question():
    facts = {"کلید{}".format(i): "م" * 2000 for i in range(20)}
    prompt, kept = gs.build_prompt(
        "س" * 2000,
        [{"excerpt": "م" * HUGE_CHARS, "node_path": "بزرگ"}],
        student_facts=facts,
    )
    assert kept == 0
    assert _stable_tokens(prompt) <= config.CHAT_MAX_INPUT_TOKENS


def test_policy_hard_cap_with_huge_history_facts_and_summary():
    history = [{"role": "user", "content": "ه" * 5000} for _ in range(30)]
    facts = [
        {"key": "k{}".format(i), "value": "م" * 1000, "source": "declared"}
        for i in range(20)
    ]
    messages, kept = pp.build_policy_messages(
        "س" * 2000,
        [{"excerpt": "م" * HUGE_CHARS, "node_path": "بزرگ"}],
        history=history,
        summary="خ" * 20000,
        student_facts=facts,
    )
    assert kept == 0
    assert _policy_tokens(messages) <= config.CHAT_MAX_INPUT_TOKENS


def test_policy_hard_cap_with_many_medium_sources():
    sources = [
        {"excerpt": "م" * 1000, "node_path": "بخش {}".format(i)}
        for i in range(50)
    ]
    messages, kept = pp.build_policy_messages("سوال", sources)
    assert kept <= len(sources)
    assert _policy_tokens(messages) <= config.CHAT_MAX_INPUT_TOKENS


def test_stable_hard_cap_honours_configured_limit(monkeypatch):
    monkeypatch.setattr(config, "CHAT_MAX_INPUT_TOKENS", 500)
    prompt, _ = gs.build_prompt(
        "س" * 2000,
        [{"excerpt": "م" * 1000, "node_path": "بخش"}],
        student_facts={"کلید": "م" * 1000},
    )
    assert _stable_tokens(prompt) <= 500


def test_policy_hard_cap_honours_configured_limit(monkeypatch):
    monkeypatch.setattr(config, "CHAT_MAX_INPUT_TOKENS", 500)
    messages, _ = pp.build_policy_messages(
        "س" * 2000,
        [{"excerpt": "م" * 1000, "node_path": "بخش"}],
        history=[{"role": "user", "content": "ه" * 2000}],
        student_facts=[{"key": "کلید", "value": "م" * 1000}],
    )
    assert _policy_tokens(messages) <= 500


def test_stable_table_directive_survives_budget_fix():
    prompt, kept = gs.build_prompt("جدول دروس تخصصی را بده", [dict(SMALL)])
    assert kept == 1
    assert "جدول Markdown" in prompt


def test_policy_table_directive_survives_budget_fix():
    messages, kept = pp.build_policy_messages("جدول دروس تخصصی را بده", [dict(SMALL)])
    assert kept == 1
    assert "جدول Markdown" in messages[0]["content"]


def test_empty_sources_stay_under_cap():
    stable_prompt, stable_kept = gs.build_prompt("سوال", [])
    policy_messages, policy_kept = pp.build_policy_messages("سوال", [])
    assert stable_kept == 0
    assert policy_kept == 0
    assert _stable_tokens(stable_prompt) <= config.CHAT_MAX_INPUT_TOKENS
    assert _policy_tokens(policy_messages) <= config.CHAT_MAX_INPUT_TOKENS
