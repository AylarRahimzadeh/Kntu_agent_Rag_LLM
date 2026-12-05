"""Tests for modules.generation.thinking (strip / split reasoning traces).

Pure-function tests — no model, no GPU.  Covers the Qwen ``<think>`` form, the
Gemma ``<|think|>`` form, multi-block answers, truncated/unpaired tags, the
no-thinking passthrough, and that a ``[i]`` citation living only in the thinking
trace is removed (the whole reason this step exists).
"""
from __future__ import annotations

from modules.generation.thinking import split_thinking, strip_thinking


def test_strips_qwen_think_block():
    raw = "<think>\nLet me reason about article 2.\n</think>\n\nپاسخ نهایی [۱]."
    assert strip_thinking(raw) == "پاسخ نهایی [۱]."


def test_strips_gemma_pipe_think_block():
    raw = "<|think|>internal reasoning<|/think|>The answer [2]."
    assert strip_thinking(raw) == "The answer [2]."


def test_split_returns_thinking_and_answer():
    raw = "<think>reasoning here</think>final answer"
    thinking, answer = split_thinking(raw)
    assert thinking == "reasoning here"
    assert answer == "final answer"


def test_no_thinking_is_passthrough():
    raw = "یک پاسخ ساده بدون تفکر [۳]."
    assert strip_thinking(raw) == raw
    thinking, answer = split_thinking(raw)
    assert thinking == ""
    assert answer == raw


def test_multiple_blocks_all_removed():
    raw = "<think>a</think>X<think>b</think>Y"
    thinking, answer = split_thinking(raw)
    assert answer == "XY"
    assert "a" in thinking and "b" in thinking


def test_citation_inside_thinking_is_dropped():
    # A [9] that only appears in the reasoning must NOT survive to the parser.
    raw = "<think>maybe cite [9] here</think>پاسخ مستند است [۱]."
    answer = strip_thinking(raw)
    assert "[9]" not in answer
    assert "[۱]" in answer


def test_unpaired_open_tag_token_removed():
    # Truncated thinking: opening tag with no close — at least the stray token
    # must be cleaned so it never reaches the judge.
    raw = "<think> partial answer with no close"
    answer = strip_thinking(raw)
    assert "<think>" not in answer


def test_empty_input():
    assert strip_thinking("") == ""
    assert split_thinking("") == ("", "")


# -- Harmony / channel format (Gemma 4, gpt-oss) ------------------------------

def test_harmony_final_channel_is_the_answer():
    raw = ("<|channel|>analysis<|message|>reasoning about article 2 [9]<|end|>"
           "<|channel|>final<|message|>پاسخ نهایی [۱].")
    thinking, answer = split_thinking(raw)
    assert answer == "پاسخ نهایی [۱]."
    assert "reasoning about article 2" in thinking
    # a [9] living only in the analysis channel must not reach the parser
    assert "[9]" not in answer


def test_harmony_final_channel_with_return_token():
    raw = ("<|channel|>analysis<|message|>think<|end|>"
           "<|channel|>final<|message|>clean answer<|return|>")
    thinking, answer = split_thinking(raw)
    assert answer == "clean answer"          # answer must be perfectly clean
    assert "think" in thinking               # reasoning retained as cost signal


def test_harmony_without_final_channel_yields_empty_answer():
    # Truncated mid-reasoning: no final channel ⇒ nothing clean to surface, and
    # raw reasoning must NOT leak to the judge.
    raw = "<|channel|>analysis<|message|>still thinking, no answer yet"
    thinking, answer = split_thinking(raw)
    assert answer == ""
    assert "still thinking" in thinking


def test_harmony_gemma_asymmetric_thought_channel():
    # Gemma 4's real shape (skip_special_tokens=False): an asymmetric thought
    # channel `<|channel>thought … <channel|>` then the Persian answer.
    raw = ("<|channel>thought\nThinking Process: scan source [9] for the rule"
           "\n<channel|>پاسخ نهایی بر اساس منبع است [۱].<end_of_turn>")
    thinking, answer = split_thinking(raw)
    assert answer == "پاسخ نهایی بر اساس منبع است [۱]."
    assert "Thinking Process" in thinking
    # the [9] that lived only in reasoning must not reach the citation parser
    assert "[9]" not in answer


def test_harmony_gemma_strips_turn_and_label_tokens():
    raw = ("<|channel>thought\nreasoning\n<channel|>\nfinal answer here"
           "<end_of_turn><eos>")
    thinking, answer = split_thinking(raw)
    assert answer == "final answer here"
    assert "reasoning" in thinking


if __name__ == "__main__":  # standalone runner (pytest not required)
    import io
    import sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")
    passed = failed = 0
    for name in [n for n in dir() if n.startswith("test_")]:
        try:
            globals()[name]()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as e:  # noqa: BLE001
            print(f"  FAIL  {name}: {e!r}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
