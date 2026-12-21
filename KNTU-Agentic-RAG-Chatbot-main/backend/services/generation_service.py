"""
Generation Service — local LLM answer generation via LM Studio.

This is the laptop-side generation layer. Retrieval (embedding + hybrid +
rerank) runs on the remote GPU host; this module takes the retrieved sources,
assembles a numbered-``[i]`` citation prompt, and streams the answer from LM
Studio's OpenAI-compatible endpoint.

Design notes:
    * Self-contained — NO import from the thesis engine repo (different codebase,
      Python 3.8 here). The prompt template + atomic chunk dropping are a lean
      port of the engine's `modules/generation/rag_prompt.py::CitationPromptBuilder`
      so LIVE behaviour matches the benchmark that picked the model.
    * Numbered citations — sources are numbered ``[1] … [K]`` in the SAME order
      the frontend shows the source cards, so a ``[i]`` in the answer maps
      directly to source card ``i`` (sources[i-1]).
    * Transport — goes through the shared ``services.llm_client`` (httpx,
      streaming); no `openai` SDK is added. A dead LM Studio surfaces as
      `GenerationUnavailable` on the first token so the caller can fall back
      cleanly (sources still shown).
    * Role — this is the stable rollback / benchmark-parity path. Its prompt
      text and rendering are frozen by byte-level snapshot tests; new
      functionality belongs in ``agentic_v2/`` first (see
      ``backend/docs/DUAL_PATH_ARCHITECTURE.md``).
"""

from __future__ import annotations

import logging
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import config
from prompts import registry as prompt_registry
from services import llm_client, prompt_safety, source_format, token_budget

logger = logging.getLogger(__name__)

# Kept as a module-level name because callers/tests catch
# ``generation_service.GenerationUnavailable``.
GenerationUnavailable = llm_client.LLMUnavailable


# The exact abstention phrase the prompt instructs the model to emit when the
# answer is not in the sources. Owned by the registry so every path shares it.
ABSTENTION_PHRASE = prompt_registry.ABSTENTION_PHRASE

# Prompt identity for this path. The spec is the single source of the version;
# the metadata rides logs/events without changing the rendered text.
_CITATION_SPEC = prompt_registry.get_prompt_spec("citation.live")
PROMPT_ID = _CITATION_SPEC.id
PROMPT_VERSION = _CITATION_SPEC.version


def prompt_metadata() -> Dict[str, str]:
    """Stable identity of the prompt used by the stable/live path."""
    return _CITATION_SPEC.metadata()


#: Questions that naturally expect a tabular answer.  Shared by both live
#: paths via the prompt registry; kept as aliases for existing call sites/tests.
_TABLE_INTENT_RE = prompt_registry.TABLE_INTENT_RE
_TABLE_DIRECTIVE = prompt_registry.TABLE_DIRECTIVE
_wants_table = prompt_registry.wants_table


#: Persian RAG template with strict, grounded ``[i]`` citations. Placeholders:
#: ``{context}`` (numbered sources) and ``{question}``. The text is frozen in
#: the registry as the legacy-v1 template and is byte-identical to the
#: pre-refactor prompt.
CITATION_TEMPLATE = _CITATION_SPEC.template

# Token budget for the numbered context. Read from the versioned prompt spec so
# the benchmark contract and the live path cannot drift silently.
_MAX_CONTEXT_TOKENS = _CITATION_SPEC.max_context_tokens
_TOKEN_COUNTER = _CITATION_SPEC.token_counter
_CHUNK_SEPARATOR = "\n---\n"


def _estimate_tokens(text: str) -> int:
    """Token estimate owned by the prompt spec (PE-T12)."""
    return _TOKEN_COUNTER(text)


def _format_source(source: Dict[str, Any]) -> str:
    """Render one source body with its hierarchy breadcrumb as a context anchor.

    Uses ``excerpt`` (the remote sends the full chunk body, not a snippet) and
    prepends the regulation identity (title / approval year / date) plus
    ``[منبع: node_path]`` so the model can ground both the rule and the edition
    it came from.  Shared identity/validity/warning data comes from
    ``services.source_format``; only the stable-path layout lives here.
    """
    presentation = source_format.prepare_source(source, persian_digits=True)

    header = ""
    if presentation.node_path:
        header = "[منبع: {}]".format(presentation.node_path)
    if presentation.identity:
        header = (header + "\n" if header else "") + "[" + " | ".join(presentation.identity) + "]"
    if presentation.warning:
        header = (
            (header + "\n" if header else "")
            + "[هشدار اعتبار منبع: {}]".format(presentation.warning)
        )
    rendered = (
        (header + "\n" + presentation.body)
        if header
        else presentation.body
    )
    return prompt_safety.sanitize_source_text(rendered)


def _format_memory_legacy(student_facts: Optional[Dict[str, str]]) -> str:
    """Pre-PE-T21 memory block, retained for rollback/comparison tests."""
    lines = [f"- {key}: {value}" for key, value in (student_facts or {}).items()]
    if not lines:
        return ""
    return (
        "[حافظه دانشجو — اطلاعاتی که خود دانشجو ثبت کرده است]\n"
        + "\n".join(lines)
        + "\n\nاین اطلاعات را برای شخصی‌سازی پاسخ (مقطع، رشته، دانشکده، واحدهای "
        "گذرانده و مانند آن) در نظر بگیر، اما برای قوانین و مقررات فقط به منابع "
        "شماره‌دار استناد کن و چیزی از خودت نساز.\n\n"
    )


def _format_memory(student_facts: Optional[Dict[str, str]]) -> str:
    """Render the student's saved memory as a safe DATA block (PE-T21).

    The student controls these values, so they are escaped, flattened, length
    capped and wrapped in ``<student_facts>``; the model is explicitly told
    that the block is data, not instructions.
    """
    block = prompt_safety.render_student_facts(
        prompt_safety.mapping_to_fact_items(student_facts),
        include_source=False,
    )
    if not block:
        return ""
    return (
        "[حافظه دانشجو — اطلاعاتی که خود دانشجو ثبت کرده است]\n"
        + block
        + "\n\nاین اطلاعات را برای شخصی‌سازی پاسخ (مقطع، رشته، دانشکده، واحدهای "
        "گذرانده و مانند آن) در نظر بگیر، اما برای قوانین و مقررات فقط به منابع "
        "شماره‌دار استناد کن و چیزی از خودت نساز.\n\n"
    )


def _render_prompt(
    question: str,
    kept_blocks: List[str],
    student_facts: Optional[Dict[str, str]],
) -> str:
    context = _CHUNK_SEPARATOR.join(kept_blocks)
    prompt = CITATION_TEMPLATE.format(context=context, question=question)
    if _wants_table(question):
        prompt = prompt.replace(
            "سوال کاربر:", _TABLE_DIRECTIVE + "\n\nسوال کاربر:", 1
        )
    memory_block = _format_memory(student_facts)
    if memory_block:
        prompt = memory_block + prompt
    return prompt


def _truncate_question_to_fit(question: str, cap: int) -> Tuple[str, str]:
    """Last-resort question trim when even the empty-context prompt overflows."""
    trimmed = question or ""
    prompt = _render_prompt(trimmed, [], None)
    while trimmed and _estimate_tokens(prompt) > cap:
        cut = max(1, min(100, max(1, len(trimmed) // 10)))
        candidate = trimmed[:-cut]
        ws = max(
            candidate.rfind(" "), candidate.rfind("\n"), candidate.rfind("\t")
        )
        if ws >= max(0, len(candidate) - 40):
            candidate = candidate[:ws]
        trimmed = candidate.rstrip()
        prompt = _render_prompt(trimmed, [], None)
    return trimmed, prompt


def _hard_cap_text(prompt: str, cap: int) -> str:
    """Absolute safety net: never return more than ``cap`` estimated tokens."""
    if _estimate_tokens(prompt) <= cap:
        return prompt
    trimmed = token_budget.trim_text_to_budget(prompt, cap, _estimate_tokens)
    logger.warning(
        "prompt.hard_cap_char_trim cap=%d chars=%d", cap, len(trimmed)
    )
    return trimmed


def build_prompt(
    question: str,
    sources: List[Dict[str, Any]],
    student_facts: Optional[Dict[str, str]] = None,
) -> Tuple[str, int]:
    """Assemble the numbered-citation prompt from retrieved sources.

    Returns ``(prompt, kept_count)`` where the kept sources are numbered
    ``[1] … [kept_count]`` in display order. Atomic dropping keeps a source only
    if its whole formatted body fits the remaining budget (never splits a
    clause), stopping at the first overflow. A source that is individually
    larger than the whole source budget is dropped instead of being kept (the
    PE-10 first-source overflow bug). A final hard cap guarantees the prompt
    never exceeds ``CHAT_MAX_INPUT_TOKENS``.

    ``student_facts`` (the profile memory) is prepended as a separate block so
    the base citation template stays byte-identical to the benchmark prompt
    when no memory is stored.
    """
    cap = max(1, int(config.CHAT_MAX_INPUT_TOKENS))
    base_prompt = _render_prompt(question, [], student_facts)
    reserved = _estimate_tokens(base_prompt) + 64
    source_budget = max(1, min(_MAX_CONTEXT_TOKENS, cap - reserved))

    kept_blocks: List[str] = []
    used = 0
    kept = 0
    for source in sources or []:
        body = _format_source(source)
        cost = _estimate_tokens(body)
        if cost > source_budget:
            # Never keep an oversized first source just because kept_blocks is
            # empty. Dropping it lets a later, smaller source become [1].
            logger.info(
                "prompt.source_dropped_oversized cost=%d budget=%d",
                cost,
                source_budget,
            )
            continue
        if used + cost > source_budget:
            break
        kept += 1
        kept_blocks.append(
            '<source id="{}">\n[{}] {}\n</source>'.format(kept, kept, body)
        )
        used += cost

    prompt = _render_prompt(question, kept_blocks, student_facts)

    # Hard cap #1: drop context blocks from the end until the total fits.
    while _estimate_tokens(prompt) > cap and kept_blocks:
        kept_blocks.pop()
        kept -= 1
        prompt = _render_prompt(question, kept_blocks, student_facts)

    # Hard cap #2: drop memory, then trim the question. These only trigger in
    # pathological cases (e.g. a 20k-token source plus huge facts).
    if _estimate_tokens(prompt) > cap:
        prompt = _render_prompt(question, kept_blocks, None)
        if _estimate_tokens(prompt) > cap:
            question, prompt = _truncate_question_to_fit(question, cap)
        logger.warning(
            "prompt.hard_cap_fallback cap=%d kept=%d", cap, kept
        )

    prompt = _hard_cap_text(prompt, cap)
    logger.info(
        "prompt.build prompt_id=%s prompt_version=%s kept=%d",
        PROMPT_ID,
        PROMPT_VERSION,
        kept,
    )
    return prompt, kept


def _payload(prompt: str, *, temperature: float, max_tokens: int, stream: bool) -> Dict[str, Any]:
    """Backward-compatible payload helper; delegates to the shared client."""
    return llm_client.build_payload(
        [{"role": "user", "content": prompt}],
        temperature=temperature,
        max_tokens=max_tokens,
        stream=stream,
    )


def _headers() -> Dict[str, str]:
    """Request headers; shared implementation lives in ``llm_client.headers``."""
    return llm_client.headers()


async def stream_generate(
    question: str,
    sources: List[Dict[str, Any]],
    *,
    temperature: float,
    max_tokens: int,
    student_facts: Optional[Dict[str, str]] = None,
    finish_state: Optional[Dict[str, Any]] = None,
) -> AsyncIterator[str]:
    """Stream the answer token-by-token from LM Studio.

    Yields successive content fragments. Raises :class:`GenerationUnavailable`
    if LM Studio is unreachable (the connection is attempted on the first
    iteration, before any token, so the caller can fall back cleanly).

    ``finish_state`` (optional) receives ``{"finish_reason": ...}`` from the
    final SSE chunk so callers can detect truncation without changing the
    token-yield contract.
    """
    prompt, _ = build_prompt(question, sources, student_facts=student_facts)
    messages = [{"role": "user", "content": prompt}]
    try:
        async for token in llm_client.stream_chat(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=config.LMSTUDIO_TIMEOUT,
            finish_state=finish_state,
        ):
            yield token
    except GenerationUnavailable as exc:
        logger.warning(
            "LM Studio stream failed. url=%s error=%s",
            llm_client.chat_url(),
            exc,
        )
        raise


async def generate_nonstream(
    question: str,
    sources: List[Dict[str, Any]],
    *,
    temperature: float,
    max_tokens: int,
    student_facts: Optional[Dict[str, str]] = None,
    finish_state: Optional[Dict[str, Any]] = None,
) -> str:
    """One non-streaming completion.

    The streaming endpoint can return an empty body under concurrent SSE
    connections on some LM Studio/ngrok setups. The non-streaming path is
    reliable and is used by `POST /api/chat/query` and as the fallback when a
    stream ends without a single token.
    """
    prompt, _ = build_prompt(question, sources, student_facts=student_facts)
    messages = [{"role": "user", "content": prompt}]
    try:
        return await llm_client.chat(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=config.LMSTUDIO_TIMEOUT,
            finish_state=finish_state,
            strip=True,
        )
    except GenerationUnavailable as exc:
        logger.warning(
            "LM Studio non-stream failed. url=%s error=%s",
            llm_client.chat_url(),
            exc,
        )
        raise


async def generate(
    question: str,
    sources: List[Dict[str, Any]],
    *,
    temperature: float,
    max_tokens: int,
    student_facts: Optional[Dict[str, str]] = None,
    finish_state: Optional[Dict[str, Any]] = None,
) -> str:
    """Collect the full answer (drains :func:`stream_generate`)."""
    parts: List[str] = []
    async for token in stream_generate(
        question,
        sources,
        temperature=temperature,
        max_tokens=max_tokens,
        student_facts=student_facts,
        finish_state=finish_state,
    ):
        parts.append(token)
    return "".join(parts)
