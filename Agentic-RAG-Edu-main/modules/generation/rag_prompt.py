"""Citation-aware RAG prompt assembly for the generation benchmark.

The live :class:`~modules.generation.api_generator.APIGenerator` asks the model
to cite sources *by name* (``ماده ۲، تبصره ۱``).  That reads well for users but
is impossible to score automatically.  The generation **benchmark** instead
needs numeric ``[i]`` citations so :func:`evaluation.metrics.generation_metrics.parse_citations`
can map each citation back to a specific source chunk and measure citation
recall/precision against the gold nodes.

This module builds that numeric-citation prompt.  Two properties make the
mapping correct:

1. **Atomic chunk dropping** — a chunk is kept only if it fits *whole* in the
   token budget (same rule as ``APIGenerator``), so the model never reads half a
   clause.  :meth:`CitationPromptBuilder.build` returns the *kept* chunks so the
   caller scores citations against exactly what the model saw.
2. **Stable numbering** — the kept chunks are numbered ``[1] … [K]`` in the same
   order they appear in the prompt, which is the order the citation parser
   assumes (``[i]`` → ``kept[i-1]``).

The builder makes no model calls; prompt assembly and budget selection are fully
offline and unit-tested. The budget defaults are read from the shared
``prompt_contract.json`` (with built-in legacy fallbacks).
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from core.models.document import Chunk


#: Shared budget contract (PE-T12).  The release bundles this JSON at the repo
#: root; a standalone Kaggle copy falls back to the exact legacy defaults so its
#: behaviour is unchanged.
CONTRACT_PATH = Path(__file__).resolve().parents[3] / "prompt_contract.json"
LEGACY_MAX_CONTEXT_TOKENS = 2000
LEGACY_TOKEN_COUNTER_SPEC = {"kind": "floor", "chars_per_token": 4.0}


def _load_benchmark_budget() -> Tuple[int, Dict[str, Any], bool]:
    """Return ``(max_context_tokens, counter_spec, loaded_from_contract)``."""
    try:
        with CONTRACT_PATH.open("r", encoding="utf-8") as handle:
            contract = json.load(handle)
        entry = (contract.get("prompts") or {})["citation.benchmark"]
        max_context_tokens = int(entry["max_context_tokens"])
        counter_spec = dict(entry["token_counter"])
        if max_context_tokens <= 0:
            raise ValueError("max_context_tokens must be positive")
        if counter_spec.get("kind") not in ("ceil", "floor"):
            raise ValueError("unsupported token counter kind")
        if float(counter_spec.get("chars_per_token", 0)) <= 0:
            raise ValueError("chars_per_token must be positive")
        return max_context_tokens, counter_spec, True
    except (OSError, ValueError, TypeError, KeyError):
        return (
            LEGACY_MAX_CONTEXT_TOKENS,
            dict(LEGACY_TOKEN_COUNTER_SPEC),
            False,
        )


(
    BENCHMARK_MAX_CONTEXT_TOKENS,
    BENCHMARK_TOKEN_COUNTER_SPEC,
    BENCHMARK_CONTRACT_LOADED,
) = _load_benchmark_budget()

DEFAULT_MAX_CONTEXT_TOKENS = BENCHMARK_MAX_CONTEXT_TOKENS


def _make_token_counter(spec: Dict[str, Any]) -> Callable[[str], int]:
    kind = str(spec.get("kind", "floor"))
    ratio = max(0.5, float(spec.get("chars_per_token", 4.0)))

    if kind == "ceil":
        def _ceil(text: str) -> int:
            value = str(text or "")
            return max(1, math.ceil(len(value) / ratio)) if value else 0

        return _ceil

    def _floor(text: str) -> int:
        value = str(text or "")
        return max(1, int(len(value) // ratio)) if value else 0

    return _floor


_BENCHMARK_TOKEN_COUNTER = _make_token_counter(BENCHMARK_TOKEN_COUNTER_SPEC)


def _default_token_counter(text: str) -> int:
    """Cheap character heuristic, configured by the shared prompt contract."""
    return _BENCHMARK_TOKEN_COUNTER(text)


#: Display labels for the controlled ``status`` vocabulary.  Unknown values
#: are shown verbatim so a new status never disappears from the prompt.
_STATUS_LABELS = {
    "current": "جاری",
    "superseded": "منسوخ",
    "archived": "بایگانی‌شده",
}


def _clean_text(value: object) -> str:
    """Return a prompt-safe scalar string; drop ``None`` and ``-`` sentinels."""
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text in ("-", "None", "null") else text


def _positive_int(value: object) -> int:
    """Return a positive integer, or 0 for missing/invalid metadata."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


#: Persian RAG template instructing strict, grounded answers with ``[i]``
#: citations.  Placeholders: ``{context}`` (the numbered sources) and
#: ``{question}``.  Kept ASCII-free except the ``[i]`` digits the model mirrors.
DEFAULT_CITATION_TEMPLATE = (
    "تو دستیار هوشمند دانشگاه خواجه نصیر هستی. "
    "وظیفه تو پاسخ دقیق به سوال کاربر تنها بر اساس منابع شماره‌دار زیر است.\n\n"
    "[منابع]\n{context}\n\n"
    "[قوانین اکید]\n"
    "۱. فقط و فقط از منابع بالا برای پاسخ استفاده کن و از خودت چیزی نساز.\n"
    "۲. بعد از هر جمله، شماره منبعی که آن جمله از آن آمده را داخل کروشه بنویس، "
    "مثلا [۱] یا [۲]. اگر جمله‌ای از چند منبع است، همه را ذکر کن مثلا [۱][۳].\n"
    "۳. اگر پاسخ در منابع نیست، دقیقا بگو: "
    "«پاسخ این سوال در مستندات موجود یافت نشد.» و هیچ منبعی ذکر نکن.\n"
    "۴. اگر سربرگ منبع نام آیین‌نامه و سال تصویب دارد، آن را در متن پاسخ "
    "طبیعی ذکر کن. اگر منابع از سال‌های مختلف‌اند، پاسخ اصلی را بر اساس "
    "جدیدترین سال بده و در پایان نسخه(های) دیگر و سالشان را کوتاه ذکر کن. "
    "سال را داخل کروشه به‌عنوان شماره منبع ننویس.\n\n"
    "سوال کاربر: {question}\n"
    "پاسخ:"
)


class CitationPromptBuilder:
    """Build a numbered ``[i]``-citation RAG prompt from retrieved chunks.

    Attributes mirror the ``generation.prompt`` block in ``settings.yaml`` so
    the benchmark and the live pipeline stay configured the same way.
    """

    def __init__(
        self,
        *,
        template: str = DEFAULT_CITATION_TEMPLATE,
        max_context_tokens: int = DEFAULT_MAX_CONTEXT_TOKENS,
        include_breadcrumbs: bool = True,
        chunk_separator: str = "\n---\n",
        token_counter: Optional[Callable[[str], int]] = None,
    ) -> None:
        """Configure the builder.

        Args:
            template:            ``str.format`` template with ``{context}`` and
                ``{question}`` placeholders.
            max_context_tokens:  Token budget for the kept chunks (the system
                instructions and question live in the model's headroom). The
                default comes from the shared ``prompt_contract.json``.
            include_breadcrumbs: Prepend ``[منبع: hierarchy_path]`` to each chunk
                so the model can ground its answer by section name.
            chunk_separator:     Visual separator between successive sources.
            token_counter:       ``(text) -> int`` token estimator for atomic
                dropping; defaults to the contract-configured legacy heuristic.
        """
        self._template = template
        self._max_context_tokens = max_context_tokens
        self._include_breadcrumbs = include_breadcrumbs
        self._chunk_separator = chunk_separator
        self._token_counter = token_counter or _default_token_counter

    # ------------------------------------------------------------------

    def select_chunks_atomic(self, chunks: list[Chunk]) -> list[Chunk]:
        """Keep chunks (in rank order) whose *whole* body fits the budget.

        Stops at the first chunk that would overflow; later chunks are dropped
        even if individually smaller, preserving rank order and never splitting
        a clause.  Note the cost is measured on the chunk body **without** the
        ``[i]`` prefix — the few extra prefix tokens are negligible and keeping
        the cost numbering-independent makes the budget deterministic.
        """
        budget = self._max_context_tokens
        used = 0
        kept: list[Chunk] = []
        for chunk in chunks:
            cost = self._token_counter(self._format_body(chunk))
            if used + cost > budget:
                break
            kept.append(chunk)
            used += cost
        return kept

    def format_numbered_context(self, kept: list[Chunk]) -> str:
        """Render kept chunks as ``[1] … [K]`` numbered sources."""
        blocks = []
        for i, chunk in enumerate(kept, start=1):
            blocks.append(f"[{i}] {self._format_body(chunk)}")
        return self._chunk_separator.join(blocks)

    def build(
        self, question: str, chunks: list[Chunk]
    ) -> tuple[str, list[Chunk]]:
        """Assemble the prompt and return it with the chunks actually shown.

        Returns:
            ``(prompt, kept_chunks)`` — ``kept_chunks[i-1]`` is the source the
            model's ``[i]`` citation refers to.
        """
        kept = self.select_chunks_atomic(chunks)
        context = self.format_numbered_context(kept)
        prompt = self._template.format(context=context, question=question)
        return prompt, kept

    # ------------------------------------------------------------------

    def _format_body(self, chunk: Chunk) -> str:
        """Chunk text, prefixed with a compact citation header.

        The header carries only the fields the model needs to cite a source:
        document identity, article/note/clause, page, status and effective
        date.  Bulky audit fields (``text_original``, ``corrections``,
        ``clauses``, ``dates``) are deliberately never read here, so they can
        not leak into the prompt even if a caller passes them.
        """
        body = chunk.text or ""
        # ``SimpleNamespace`` chunks in older unit tests may omit metadata.
        meta = getattr(chunk, "metadata", None) or {}

        identity: list[str] = []
        title = _clean_text(meta.get("regulation_title") or meta.get("title"))
        year = _positive_int(meta.get("regulation_year") or meta.get("year"))
        approval_date = _clean_text(meta.get("approval_date"))
        article_no = _positive_int(meta.get("article_no"))
        note_no = _positive_int(meta.get("note_no"))
        clause_no = _positive_int(meta.get("clause_no"))
        page = _positive_int(meta.get("page"))
        status = _clean_text(meta.get("status"))
        amendment_date = _clean_text(meta.get("amendment_date"))
        effective_date = _clean_text(meta.get("effective_date"))
        valid_until = _clean_text(meta.get("valid_until"))
        parent_doc_id = _clean_text(meta.get("parent_doc_id"))
        topic = _clean_text(meta.get("topic"))

        if title:
            identity.append(f"سند: {title}")
        if year:
            identity.append(f"سال: {year}")
        if approval_date:
            identity.append(f"تصویب: {approval_date}")
        if article_no:
            identity.append(f"ماده: {article_no}")
        if note_no:
            identity.append(f"تبصره: {note_no}")
        if clause_no:
            identity.append(f"بند: {clause_no}")
        if page:
            identity.append(f"صفحه: {page}")
        if status:
            identity.append(f"وضعیت: {_STATUS_LABELS.get(status, status)}")
        if amendment_date:
            identity.append(f"اصلاحیه: {amendment_date}")
        if effective_date:
            identity.append(f"اجرا: {effective_date}")
        if valid_until:
            identity.append(f"اعتبار تا: {valid_until}")
        if parent_doc_id:
            identity.append(f"سند والد: {parent_doc_id}")
        # Topic is useful but optional; include it only while the header stays
        # compact.  240 characters is far below one retrieved chunk's budget.
        if topic and len(" | ".join(identity)) <= 240:
            identity.append(f"موضوع: {topic}")

        prefix = ""
        if identity:
            prefix += "[" + " | ".join(identity) + "]\n"
        if self._include_breadcrumbs and chunk.hierarchy_path:
            prefix += f"[منبع: {chunk.hierarchy_path}]\n"
        return prefix + body
