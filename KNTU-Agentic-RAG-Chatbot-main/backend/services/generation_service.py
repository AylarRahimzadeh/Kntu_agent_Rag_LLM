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
    * Transport — uses httpx (already a dependency) with streaming; no `openai`
      SDK is added. A dead LM Studio surfaces as `GenerationUnavailable` on the
      first token so the caller can fall back cleanly (sources still shown).
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import httpx

import config

logger = logging.getLogger(__name__)


class GenerationUnavailable(RuntimeError):
    """Raised when LM Studio cannot be reached or the stream breaks."""


# The exact abstention phrase the prompt instructs the model to emit when the
# answer is not in the sources. Mirrors the engine benchmark prompt verbatim so
# the abstention metric carries over. Callers may reuse it for the zero-source
# short-circuit (skip the LLM entirely when retrieval found nothing).
ABSTENTION_PHRASE = "پاسخ این سوال در مستندات موجود یافت نشد."

# Prompt identity for this path. The version is deliberately a plain string
# (not a DB enum) so it can ride logs/events before the registry lands.
PROMPT_ID = "citation.live"
PROMPT_VERSION = "legacy-v1"


def prompt_metadata() -> Dict[str, str]:
    """Stable identity of the prompt used by the stable/live path."""
    return {"id": PROMPT_ID, "version": PROMPT_VERSION}

#: Questions that naturally expect a tabular answer.  Keep this narrow: the
#: directive is only an extra nudge, not a forced format for every answer.
_TABLE_INTENT_RE = re.compile(
    r"جدول|مقایسه|فهرست|چند\s*درس|چه\s*درس|دروس\s+(?:تخصصی|عمومی|اختیاری|انتخابی)|واحدها|مهلت"
)
_TABLE_DIRECTIVE = (
    "برای این پرسش، پاسخ را حتماً در قالب جدول Markdown بده؛ "
    "سرستون‌ها را با | بنویس و بعد از سرستون یک ردیف جداکننده مثل "
    "| --- | --- | قرار بده. جدول را داخل متن پاسخ بیاور، نه به‌صورت فهرست متنی."
)


def _wants_table(question: str) -> bool:
    return bool(_TABLE_INTENT_RE.search(question or ""))


#: Persian RAG template with strict, grounded ``[i]`` citations. Placeholders:
#: ``{context}`` (numbered sources) and ``{question}``. Verbatim copy of the
#: engine's DEFAULT_CITATION_TEMPLATE so live answers match the measured ones.
CITATION_TEMPLATE = (
    "تو دستیار هوشمند دانشگاه خواجه نصیر هستی. "
    "وظیفه تو پاسخ دقیق به سوال کاربر تنها بر اساس منابع شماره‌دار زیر است.\n\n"
    "[منابع]\n{context}\n\n"
    "[قوانین اکید]\n"
    "۱. فقط و فقط از منابع بالا برای پاسخ استفاده کن و از خودت چیزی نساز.\n"
    "۲. بعد از هر جمله، شماره منبعی که آن جمله از آن آمده را داخل کروشه بنویس، "
    "مثلا [۱] یا [۲]. اگر جمله‌ای از چند منبع است، همه را ذکر کن مثلا [۱][۳].\n"
    "۳. اگر پاسخ در منابع نیست، دقیقا بگو: "
    "«" + ABSTENTION_PHRASE + "» و هیچ منبعی ذکر نکن.\n"
    "۴. در متن پاسخ، نام آیین‌نامه و سال تصویب منبع را (اگر در سربرگ منبع آمده) "
    "به‌صورت طبیعی ذکر کن. اگر منابع از سال‌های مختلف‌اند، پاسخ اصلی را بر اساس "
    "جدیدترین سال بده و در پایان یک جمله کوتاه، نسخه(های) دیگر و سالشان را هم "
    "ذکر کن. سال را هرگز داخل کروشه به‌عنوان شماره منبع ننویس و از خودت سال نساز.\n"
    "۵. اگر پاسخ ماهیت جدولی دارد (مقایسه، فهرست دروس/واحدها/مهلت‌ها) یا منبع "
    "شامل جدول است، پاسخ را به‌صورت جدول Markdown با سرستون و ردیف جداکننده "
    "بساز و جدول را داخل متن پاسخ بگذار؛ آن را به فهرست متنی تبدیل نکن.\n\n"
    "سوال کاربر: {question}\n"
    "پاسخ:"
)

from services import token_budget

# Token budget for the numbered context. The retrieval engine returns only the
# final reranked sources (rerank_top_k, ~4 chunks of ≤512 tokens each), so a
# generous budget means atomic dropping practically never triggers — but it's
# kept for safety so the prompt can never overflow a small local model.
_MAX_CONTEXT_TOKENS = 6000
_CHUNK_SEPARATOR = "\n---\n"


def _estimate_tokens(text: str) -> int:
    """Conservative estimate shared with the chat token budget."""
    return token_budget.estimate_tokens(text)


def _to_fa(value: Any) -> str:
    return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def _format_source(source: Dict[str, Any]) -> str:
    """Render one source body with its hierarchy breadcrumb as a context anchor.

    Uses ``excerpt`` (the remote sends the full chunk body, not a snippet) and
    prepends the regulation identity (title / approval year / date) plus
    ``[منبع: node_path]`` so the model can ground both the rule and the edition
    it came from.
    """
    body = (source.get("excerpt") or "").strip()
    node_path = (source.get("node_path") or "").strip()
    identity: List[str] = []
    if source.get("regulation_title"):
        identity.append("آیین‌نامه: {}".format(source["regulation_title"]))
    if source.get("regulation_year"):
        identity.append("سال تصویب: {}".format(_to_fa(source["regulation_year"])))
    if source.get("approval_date"):
        identity.append("تاریخ تصویب: {}".format(_to_fa(source["approval_date"])))
    if source.get("issued_by"):
        identity.append("مرجع تصویب: {}".format(source["issued_by"]))

    header = ""
    if node_path:
        header = "[منبع: {}]".format(node_path)
    if identity:
        header = (header + "\n" if header else "") + "[" + " | ".join(identity) + "]"
    return (header + "\n" + body) if header else body


def _format_memory(student_facts: Optional[Dict[str, str]]) -> str:
    """Render the student's saved memory as a prompt block.

    Only *declared* facts are stored (the student entered them in the profile),
    so they are trusted personal context, not retrieved evidence — the model is
    told to use them for personalisation (level, major, campus, …) while still
    grounding every legal claim in the numbered sources.
    """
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


def build_prompt(
    question: str,
    sources: List[Dict[str, Any]],
    student_facts: Optional[Dict[str, str]] = None,
) -> Tuple[str, int]:
    """Assemble the numbered-citation prompt from retrieved sources.

    Returns ``(prompt, kept_count)`` where the kept sources are numbered
    ``[1] … [kept_count]`` in display order. Atomic dropping keeps a source only
    if its whole formatted body fits the remaining budget (never splits a
    clause), stopping at the first overflow.

    ``student_facts`` (the profile memory) is prepended as a separate block so
    the base citation template stays byte-identical to the benchmark prompt
    when no memory is stored.
    """
    kept_blocks: List[str] = []
    used = 0
    kept = 0
    for i, source in enumerate(sources, start=1):
        body = _format_source(source)
        cost = _estimate_tokens(body)
        if used + cost > _MAX_CONTEXT_TOKENS and kept_blocks:
            break
        kept_blocks.append("[{}] {}".format(i, body))
        used += cost
        kept = i
    context = _CHUNK_SEPARATOR.join(kept_blocks)
    prompt = CITATION_TEMPLATE.format(context=context, question=question)
    if _wants_table(question):
        prompt = prompt.replace(
            "سوال کاربر:", _TABLE_DIRECTIVE + "\n\nسوال کاربر:", 1
        )
    memory_block = _format_memory(student_facts)
    if memory_block:
        prompt = memory_block + prompt
    logger.info(
        "prompt.build prompt_id=%s prompt_version=%s kept=%d",
        PROMPT_ID,
        PROMPT_VERSION,
        kept,
    )
    return prompt, kept


def _payload(prompt: str, *, temperature: float, max_tokens: int, stream: bool) -> Dict[str, Any]:
    return {
        "model": config.LMSTUDIO_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": stream,
    }


def _headers() -> Dict[str, str]:
    """Request headers for the generation endpoint.

    The ``ngrok-skip-browser-warning`` header is harmless for a local LM Studio
    but essential when the endpoint is a free-ngrok tunnel (otherwise ngrok
    injects an HTML interstitial that breaks the SSE/JSON parse). A bearer token
    is added when the remote generation server is started with ``--api_key``.
    """
    headers = {"ngrok-skip-browser-warning": "true"}
    if config.LMSTUDIO_API_KEY:
        headers["Authorization"] = "Bearer {}".format(config.LMSTUDIO_API_KEY)
    return headers


async def stream_generate(
    question: str,
    sources: List[Dict[str, Any]],
    *,
    temperature: float,
    max_tokens: int,
    student_facts: Optional[Dict[str, str]] = None,
) -> AsyncIterator[str]:
    """Stream the answer token-by-token from LM Studio.

    Yields successive content fragments. Raises :class:`GenerationUnavailable`
    if LM Studio is unreachable (the connection is attempted on the first
    iteration, before any token, so the caller can fall back cleanly).
    """
    prompt, _ = build_prompt(question, sources, student_facts=student_facts)
    payload = _payload(prompt, temperature=temperature, max_tokens=max_tokens, stream=True)
    url = config.LMSTUDIO_BASE_URL + "/chat/completions"
    try:
        async with httpx.AsyncClient(timeout=config.LMSTUDIO_TIMEOUT) as client:
            async with client.stream("POST", url, json=payload, headers=_headers()) as resp:
                if resp.status_code != 200:
                    await resp.aread()
                    raise GenerationUnavailable(
                        "LM Studio returned HTTP {}".format(resp.status_code)
                    )
                async for line in resp.aiter_lines():
                    line = line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[len("data:"):].strip()
                    if data == "[DONE]":
                        return
                    try:
                        obj = json.loads(data)
                    except ValueError:
                        continue
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    # Only take visible content; ignore any reasoning_content a
                    # thinking model might emit (the chosen model is thinking-off).
                    token = (choices[0].get("delta") or {}).get("content")
                    if token:
                        yield token
    except httpx.HTTPError as exc:
        logger.warning("LM Studio stream failed. url=%s error=%s", url, exc)
        raise GenerationUnavailable("LM Studio unreachable: {}".format(exc)) from exc


async def generate_nonstream(
    question: str,
    sources: List[Dict[str, Any]],
    *,
    temperature: float,
    max_tokens: int,
    student_facts: Optional[Dict[str, str]] = None,
) -> str:
    """One non-streaming completion.

    The streaming endpoint can return an empty body under concurrent SSE
    connections on some LM Studio/ngrok setups. The non-streaming path is
    reliable and is used by `POST /api/chat/query` and as the fallback when a
    stream ends without a single token.
    """
    prompt, _ = build_prompt(question, sources, student_facts=student_facts)
    payload = _payload(
        prompt, temperature=temperature, max_tokens=max_tokens, stream=False
    )
    url = config.LMSTUDIO_BASE_URL + "/chat/completions"
    try:
        async with httpx.AsyncClient(timeout=config.LMSTUDIO_TIMEOUT) as client:
            response = await client.post(url, json=payload, headers=_headers())
            if response.status_code != 200:
                await response.aread()
                raise GenerationUnavailable(
                    "LM Studio returned HTTP {}".format(response.status_code)
                )
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("LM Studio non-stream failed. url=%s error=%s", url, exc)
        raise GenerationUnavailable("LM Studio unreachable: {}".format(exc)) from exc

    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    return (message.get("content") or "").strip()


async def generate(
    question: str,
    sources: List[Dict[str, Any]],
    *,
    temperature: float,
    max_tokens: int,
    student_facts: Optional[Dict[str, str]] = None,
) -> str:
    """Collect the full answer (drains :func:`stream_generate`)."""
    parts: List[str] = []
    async for token in stream_generate(
        question,
        sources,
        temperature=temperature,
        max_tokens=max_tokens,
        student_facts=student_facts,
    ):
        parts.append(token)
    return "".join(parts)
