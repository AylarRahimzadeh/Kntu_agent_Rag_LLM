# -*- coding: utf-8 -*-
"""#3: conservative token estimate, boundary-safe hard caps, provider usage."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from agentic_v2 import policy_prompt as pp  # noqa: E402
from services import generation_service as gs  # noqa: E402
from services import llm_client  # noqa: E402
from services import token_budget  # noqa: E402


def test_live_ratio_has_safety_margin_and_is_shared():
    assert config.TOKEN_ESTIMATE_CHARS_PER_TOKEN == 1.6
    assert pp._TOKEN_COUNTER.chars_per_token == 1.6
    assert gs._TOKEN_COUNTER.chars_per_token == 1.6


def test_trim_text_to_budget_cuts_on_word_boundary():
    counter = lambda value: token_budget.estimate_tokens(value)
    text = " ".join("کلمه{}".format(i) for i in range(500))
    trimmed = token_budget.trim_text_to_budget(text, 30, counter)
    assert trimmed
    assert counter(trimmed) <= 30
    assert text.startswith(trimmed)
    # The cut must not leave a half word from the source text.
    assert trimmed.split()[-1] in text.split()
    assert not text[len(trimmed):].startswith("لمه")


def test_stable_hard_cap_does_not_split_words():
    prompt = " ".join("واژه{}".format(i) for i in range(2000))
    capped = gs._hard_cap_text(prompt, 50)
    assert gs._estimate_tokens(capped) <= 50
    assert capped.split()[-1] in prompt.split()


def test_policy_hard_cap_does_not_split_words():
    system = " ".join("واژه{}".format(i) for i in range(2000))
    capped = pp._hard_cap_system(system, "سؤال", 50)
    assert pp._estimate_tokens(capped) + pp._estimate_tokens("سؤال") <= 50
    assert capped.split()[-1] in system.split()


def test_question_truncation_does_not_split_words():
    question = " ".join("پرسش{}".format(i) for i in range(1000))
    trimmed_question, prompt = gs._truncate_question_to_fit(question, 900)
    assert trimmed_question
    assert gs._estimate_tokens(prompt) <= 900
    assert trimmed_question.split()[-1] in question.split()


def test_usage_payload_prefers_provider_counts():
    state = {"usage": {"prompt_tokens": 123, "completion_tokens": 45}}
    usage = token_budget.usage_payload(
        state, prompt_estimate=999, answer="پاسخ", model="gemma-4-e4b"
    )
    assert usage == {
        "prompt_tokens": 123,
        "completion_tokens": 45,
        "model": "gemma-4-e4b",
        "estimated": False,
    }


def test_usage_payload_falls_back_when_usage_missing():
    usage = token_budget.usage_payload(
        {}, prompt_estimate=10, answer="abcdefgh", model="gemma-4-e4b"
    )
    assert usage["prompt_tokens"] == 10
    assert usage["completion_tokens"] == token_budget.estimate_tokens("abcdefgh")
    assert usage["estimated"] is True


def test_llm_client_records_provider_usage(monkeypatch):
    class _Response:
        status_code = 200

        def json(self):
            return {
                "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
            }

    class _Client:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, *a, **k):
            return _Response()

    monkeypatch.setattr(llm_client.httpx, "AsyncClient", _Client)
    state = {}
    asyncio.run(
        llm_client.chat(
            [{"role": "user", "content": "x"}],
            temperature=0,
            max_tokens=10,
            finish_state=state,
        )
    )
    assert state["usage"] == {
        "prompt_tokens": 11,
        "completion_tokens": 7,
        "total_tokens": 18,
    }
    assert state["finish_reason"] == "stop"
