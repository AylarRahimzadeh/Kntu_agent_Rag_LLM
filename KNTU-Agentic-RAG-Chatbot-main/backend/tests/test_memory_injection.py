"""Memory injection tests — are saved student facts actually used in a turn?

The feature was only half-wired before:

  * ``routers/chat.py`` loaded the facts and passed them to
    ``rag_service.answer_events``;
  * the **mock** branch used them (prefix banner), but
  * the real path (retrieval + LLM) and the agentic v2 path **dropped them** —
    so a fact saved in the profile never reached the model.

These tests pin the wiring down without touching the network:

  1. ``generation_service.build_prompt`` renders the memory block;
  2. the stable pipeline forwards facts into ``stream_generate``;
  3. the v2 pipeline forwards them into ``build_policy_messages``;
  4. the v2 mock branch still surfaces them;
  5. empty values are filtered out of the prompt shape.

Run standalone (no pytest needed):

    python tests/test_memory_injection.py
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import generation_service  # noqa: E402
from services import rag_service  # noqa: E402

FACTS = {"مقطع": "کارشناسی", "دانشکده": "برق"}

_SOURCE = {
    "doc_name": "آیین‌نامه",
    "excerpt": "متن ماده یک.",
    "node_path": "آیین‌نامه > ماده ۱",
    "score": 1.0,
}


# ---------------------------------------------------------------------------
# 1) Prompt assembly
# ---------------------------------------------------------------------------

def test_generation_prompt_contains_memory():
    prompt, kept = generation_service.build_prompt(
        "چند واحد دارم؟", [_SOURCE], student_facts=FACTS
    )
    assert kept == 1
    assert "[حافظه دانشجو" in prompt
    assert "مقطع: کارشناسی" in prompt
    assert "دانشکده: برق" in prompt
    # The grounded template must still follow the memory block.
    assert prompt.index("[حافظه دانشجو") < prompt.index("[منابع]")


def test_generation_prompt_without_memory_is_unchanged():
    prompt, _ = generation_service.build_prompt("چند واحد دارم؟", [_SOURCE])
    assert "[حافظه دانشجو" not in prompt
    assert prompt.startswith("تو دستیار هوشمند دانشگاه")


def test_empty_fact_values_are_filtered():
    import agentic_v2.pipeline as v2

    facts = v2._facts_as_prompt_list({"مقطع": "کارشناسی", "رشته": "   ", "واحد": ""})
    assert facts == [{"key": "مقطع", "value": "کارشناسی", "source": "declared"}]
    assert v2._facts_as_prompt_list(None) is None
    assert v2._facts_as_prompt_list({}) is None


# ---------------------------------------------------------------------------
# 2) Stable pipeline (retrieval + generation)
# ---------------------------------------------------------------------------

def test_stable_pipeline_forwards_facts_to_generation():
    async def scenario():
        captured = {}

        async def fake_search(question, agent_mode, top_k=None, student_facts=None):
            return [dict(_SOURCE)], None, {
                "degree": None,
                "filters_applied": None,
                "filter_fallback": False,
            }

        async def fake_stream(question, sources, *, temperature, max_tokens,
                              student_facts=None, finish_state=None):
            captured["facts"] = student_facts
            captured["prompt_facts"] = student_facts
            yield "پاسخ آزمایشی"

        saved = (
            rag_service._agentic_v2_enabled,
            rag_service.rag_remote.is_enabled,
            rag_service._search_real,
            generation_service.stream_generate,
        )
        rag_service._agentic_v2_enabled = lambda: False
        rag_service.rag_remote.is_enabled = lambda: True
        rag_service._search_real = fake_search
        generation_service.stream_generate = fake_stream
        try:
            events = [
                event
                async for event in rag_service.answer_events(
                    "چند واحد دارم؟", 1, "rag", student_facts=dict(FACTS)
                )
            ]
        finally:
            (
                rag_service._agentic_v2_enabled,
                rag_service.rag_remote.is_enabled,
                rag_service._search_real,
                generation_service.stream_generate,
            ) = saved
        return captured, events

    captured, events = asyncio.run(scenario())
    assert captured["facts"] == FACTS, "facts did not reach the generation layer"
    assert any(kind == "final" for kind, _ in events)
    assert events[0][1]["mock"] is False


# ---------------------------------------------------------------------------
# 3) Agentic v2 pipeline
# ---------------------------------------------------------------------------

def test_v2_pipeline_forwards_facts_to_policy_prompt():
    import agentic_v2.pipeline as v2

    async def scenario():
        captured = {}

        async def fake_collect(question, history, student_facts=None):
            return {"sources": [dict(_SOURCE)], "condensed": "",
                    "fusion": "single", "pool_size": 1,
                    "retrieval": None}

        def fake_build(question, sources, history=None, summary="",
                       student_facts=None):
            captured["facts"] = student_facts
            return (
                [{"role": "system", "content": "sys"},
                 {"role": "user", "content": question}],
                1,
            )

        async def fake_stream(messages, **kwargs):
            yield "پاسخ بدون ارجاع"

        saved = (
            v2._load_history,
            v2.rag_remote.is_enabled,
            v2.collect_evidence,
            v2.pp.build_policy_messages,
            v2._stream_chat,
        )
        v2._load_history = lambda *a, **k: []
        v2.rag_remote.is_enabled = lambda: True
        v2.collect_evidence = fake_collect
        v2.pp.build_policy_messages = fake_build
        v2._stream_chat = fake_stream
        try:
            events = [
                event
                async for event in v2.answer_events(
                    "چند واحد دارم؟", 1, "multi", student_facts=dict(FACTS)
                )
            ]
        finally:
            (
                v2._load_history,
                v2.rag_remote.is_enabled,
                v2.collect_evidence,
                v2.pp.build_policy_messages,
                v2._stream_chat,
            ) = saved
        return captured, events

    captured, events = asyncio.run(scenario())
    assert captured["facts"] == [
        {"key": "مقطع", "value": "کارشناسی", "source": "declared"},
        {"key": "دانشکده", "value": "برق", "source": "declared"},
    ]
    assert any(kind == "final" for kind, _ in events)


def test_policy_prompt_renders_the_fact_lines():
    import agentic_v2.policy_prompt as pp

    messages, _ = pp.build_policy_messages(
        "سوال",
        [],
        student_facts=[{"key": "مقطع", "value": "کارشناسی", "source": "declared"}],
    )
    system = messages[0]["content"]
    assert "مقطع: کارشناسی" in system


# ---------------------------------------------------------------------------
# 4) v2 mock fallback
# ---------------------------------------------------------------------------

def test_v2_mock_surfaces_saved_memory():
    import agentic_v2.pipeline as v2

    async def scenario():
        saved = (
            v2._load_history,
            v2.rag_remote.is_enabled,
        )
        v2._load_history = lambda *a, **k: []
        v2.rag_remote.is_enabled = lambda: False
        try:
            return [
                event
                async for event in v2.answer_events(
                    "شرایط ثبت‌نام چیست؟", 1, "rag", student_facts=dict(FACTS)
                )
            ]
        finally:
            v2._load_history, v2.rag_remote.is_enabled = saved

    events = asyncio.run(scenario())
    answer = "".join(payload for kind, payload in events if kind == "token")
    assert "کارشناسی" in answer
    assert "برق" in answer
    assert events[0][1]["mock"] is True


def main() -> int:
    import traceback

    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in tests:
        try:
            fn()
            passed += 1
        except Exception:
            failed += 1
            print(f"FAIL {fn.__name__}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {len(tests)} total")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
