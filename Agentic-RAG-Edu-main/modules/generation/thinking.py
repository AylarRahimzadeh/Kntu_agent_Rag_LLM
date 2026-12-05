"""Strip "thinking" traces from reasoning-model output.

Several of the generation-benchmark models emit a private chain-of-thought
*before* the user-facing answer.  Two conventions occur:

* **Symmetric tags** — ``<think> … </think>`` (Qwen family).
* **Harmony channels** — Gemma 4 (and gpt-oss) wrap reasoning and the answer in
  asymmetric ``<|channel|>analysis<|message|> … <|end|>`` /
  ``<|channel|>final<|message|> …`` markers (the ``<|think|>`` token in the
  *prompt* merely switches this on).

When such a model runs in the generation benchmark, **only the final answer must
reach the downstream consumers** — the ``[i]`` citation parser and the OpenAI
judge.  Otherwise the judge scores the reasoning, and stray ``[i]`` mentioned
inside the thinking pollutes the citation metric.

This module is the single, model-agnostic cleaning step.  It is intentionally
pure (no model, no I/O) so it is exercised entirely offline.

Two safety nets work together in the benchmark:

1. The generator asks the model to *not* think (``enable_thinking=False`` in the
   chat template) for the "thinking-off" variants.
2. :func:`strip_thinking` runs on **every** answer regardless — so even if a
   model ignores the template flag, or a "thinking-on" variant is being scored,
   the judge still sees a clean answer.

:func:`split_thinking` additionally returns the removed reasoning so the sweep
can report how many characters of thinking each variant produced (a cost/latency
signal for the thesis).
"""
from __future__ import annotations

import re
from typing import Sequence

#: Paired open/close markers, tried in order.  Add a model's convention here and
#: every caller benefits — nothing else needs to change.
DEFAULT_TAG_PAIRS: tuple[tuple[str, str], ...] = (
    ("<think>", "</think>"),
    ("<|think|>", "<|/think|>"),
    ("<think>", "<|/think|>"),      # tolerate a mismatched pair
)

#: Lone special tokens to delete if any survive the paired-block removal (an
#: opening tag whose close was truncated, a stray channel marker, or a Gemma 4
#: turn/eos token that ``skip_special_tokens=False`` decoding left in place).
DEFAULT_STRAY_TOKENS: tuple[str, ...] = (
    "<think>", "</think>", "<|think|>", "<|/think|>",
    "<|channel|>", "<|channel>", "<channel|>",
    "<|message|>", "<|start|>", "<|end|>", "<|return|>",
    "<start_of_turn>", "<end_of_turn>", "<bos>", "<eos>", "<pad>",
)

# Harmony channel markers as Gemma 4 actually emits them once decoded with
# ``skip_special_tokens=False``.  The reasoning lives in a ``thought``/
# ``analysis`` channel and the user-facing answer is whatever follows the
# channel *close*.  HF's docs render the pipes inconsistently
# (``<|channel>thought`` open, ``<channel|>`` close, vs the symmetric
# ``<|channel|>``), so both forms are matched tolerantly.
#: Opens the reasoning channel: a channel marker immediately labelled
#: ``thought``/``analysis`` (the label leaks as plain text when stripped).
_THOUGHT_OPEN_RE = re.compile(
    r"<\|?\s*channel\s*\|?>\s*(?:thought|analysis)\b",
    flags=re.IGNORECASE,
)
#: Separates reasoning from the answer: a channel marker (the asymmetric
#: ``<channel|>`` close or a new ``<|channel|>final``) or a bare ``<|end|>``.
_THOUGHT_CLOSE_RE = re.compile(
    r"<\s*\|?\s*/?\s*channel\s*\|?>|<\|end\|>",
    flags=re.IGNORECASE,
)


def _split_harmony(text: str) -> "tuple[str, str] | None":
    """Cleave a harmony/channel-formatted output into ``(thinking, answer)``.

    Returns ``None`` when ``text`` shows no channel markup, so the caller falls
    back to the ``<think>…</think>`` tag logic.  Otherwise the reasoning is the
    ``thought``/``analysis`` channel and the answer is whatever follows the
    channel close.  If the channel is opened but never closed (truncated mid
    reasoning) the answer is left empty rather than leaking raw reasoning to the
    judge.
    """
    if "channel" not in text.lower() and "<|message|>" not in text.lower():
        return None
    m_open = _THOUGHT_OPEN_RE.search(text)
    rest = text[m_open.end():] if m_open else text
    m_close = _THOUGHT_CLOSE_RE.search(rest)
    if m_close:
        thinking = rest[:m_close.start()]
        answer = rest[m_close.end():]
    else:
        # Opened a reasoning channel but never closed it ⇒ no clean answer.
        thinking, answer = rest, ""
    # Symmetric harmony puts the answer text after a final ``<|message|>``
    # (this also drops the bare ``final`` channel label that precedes it).
    if "<|message|>" in answer:
        answer = answer.rsplit("<|message|>", 1)[-1]
    return thinking, answer


def split_thinking(
    text: str,
    *,
    tag_pairs: Sequence[tuple[str, str]] = DEFAULT_TAG_PAIRS,
    stray_tokens: Sequence[str] = DEFAULT_STRAY_TOKENS,
) -> tuple[str, str]:
    """Separate a model answer into ``(thinking, answer)``.

    The thinking part is the concatenation of every ``open … close`` block
    found (in document order); the answer is what remains once those blocks and
    any leftover stray tokens are removed and the result is stripped.

    Args:
        text:         Raw model output.
        tag_pairs:    Open/close marker pairs to treat as thinking blocks.
        stray_tokens: Lone tokens to delete from the answer if they survive.

    Returns:
        ``(thinking, answer)``.  ``thinking`` is ``""`` when no block matched.
    """
    if not text:
        return "", ""

    # Harmony/channel format (Gemma 4, gpt-oss) first — its delimiters are not
    # symmetric open/close tags, so the tag-pair loop below cannot handle them.
    harmony = _split_harmony(text)
    if harmony is not None:
        thinking, answer = harmony
        for token in stray_tokens:              # scrub any leftover control tokens
            thinking = thinking.replace(token, "")
            answer = answer.replace(token, "")
        return thinking.strip(), answer.strip()

    thinking_parts: list[str] = []
    answer = text

    for open_tag, close_tag in tag_pairs:
        pattern = re.compile(
            re.escape(open_tag) + r"(.*?)" + re.escape(close_tag),
            flags=re.DOTALL | re.IGNORECASE,
        )

        def _collect(match: "re.Match[str]") -> str:
            thinking_parts.append(match.group(1))
            return ""

        answer = pattern.sub(_collect, answer)

    # Remove any lone markers that were left behind (truncated / unpaired).
    for token in stray_tokens:
        answer = answer.replace(token, "")

    return "\n".join(p.strip() for p in thinking_parts).strip(), answer.strip()


def strip_thinking(
    text: str,
    *,
    tag_pairs: Sequence[tuple[str, str]] = DEFAULT_TAG_PAIRS,
    stray_tokens: Sequence[str] = DEFAULT_STRAY_TOKENS,
) -> str:
    """Return ``text`` with its thinking blocks removed (the answer only).

    Thin wrapper over :func:`split_thinking` for the common case where the
    reasoning is not needed.
    """
    _, answer = split_thinking(text, tag_pairs=tag_pairs, stray_tokens=stray_tokens)
    return answer
