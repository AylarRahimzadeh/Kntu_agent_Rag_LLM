from __future__ import annotations

import os
from typing import Any, Callable, Iterator, Optional

from core.interfaces.base_generator import BaseGenerator
from core.models.document import Chunk
from utils.config_loader import get_nested, load_config
from utils.logger import get_logger_from_config

# ── Optional openai import ──────────────────────────────────────────────────
# Guarded so the module imports cleanly even when the SDK is not installed
# (e.g. on a Kaggle session that only uses LocalHuggingFaceGenerator).
# A clear install hint is raised lazily at construction time.
try:
    from openai import OpenAI as _OpenAIClient
    _OPENAI_AVAILABLE = True
except ImportError:
    _OpenAIClient = None  # type: ignore[assignment,misc]
    _OPENAI_AVAILABLE = False


# Persian message yielded when the LLM call fails for any reason. The exact
# wording is part of the user-facing contract — do not paraphrase.
_FALLBACK_MESSAGE = (
    "ارتباط با هسته پردازشی (LLM) موقتاً قطع شده است. "
    "لطفاً منابع مرتبط را در پنل بررسی کنید."
)


def _default_token_counter(text: str) -> int:
    """Cheap len//4 heuristic — same fallback used across the project."""
    return max(1, len(text) // 4) if text else 0


class APIGenerator(BaseGenerator):
    """OpenAI-compatible streaming generator.

    Parent contract: ``core/interfaces/base_generator.py``

    Speaks the OpenAI Chat Completions protocol with ``stream=True``.
    Because the underlying SDK accepts a ``base_url`` override, the same
    class works against OpenAI, OpenRouter, Together, vLLM, or any other
    compatible endpoint — switching providers is a one-line change in
    ``settings.yaml → generation.api.base_url``.

    Responsibilities owned by this class (not the orchestrator):

    1. **Atomic chunk dropping.**  Iterate the retrieved chunks in rank
       order and keep a chunk only if it fits *whole* in the configured
       context budget.  The first chunk that overflows truncates the list
       — never mid-chunk — so the LLM never sees half a clause.
    2. **Prompt assembly.**  Apply the Persian template loaded from
       ``settings.yaml → generation.prompt_template``.  ``hierarchy_path``
       is prepended to every chunk as a context anchor so the LLM can cite
       the source by name.
    3. **Streaming.**  Yield content fragments as the API returns them so
       the orchestrator can forward tokens to the UI with low TTFT.
    4. **Graceful degradation.**  Any transport, auth, or stream-interruption
       error is logged and the user sees the localized fallback message —
       the iterator never raises.
    """

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(
        self,
        token_counter: Optional[Callable[[str], int]] = None,
        *,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        api_key_env: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        timeout: Optional[float] = None,
        max_context_tokens: Optional[int] = None,
        include_breadcrumbs: Optional[bool] = None,
        chunk_separator: Optional[str] = None,
        prompt_template: Optional[str] = None,
    ) -> None:
        """Initialise the generator from ``settings.yaml`` with overrides.

        Every argument is optional and falls back to the matching key in
        ``generation`` of the YAML config.  Passing an explicit value is
        useful for A/B tests (swap ``model`` between calls without
        touching the file) and for unit tests (inject a fake template).

        Args:
            token_counter:       Callable returning token cost of a string.
                Used only for atomic chunk dropping; accuracy beyond
                ``±10%`` is unnecessary.  Defaults to ``len // 4``.
            base_url:            OpenAI-compatible endpoint URL.
            model:               Model identifier sent to the endpoint.
            api_key_env:         Name of the environment variable holding
                the API key (NOT the key itself).
            max_tokens:          Maximum tokens the LLM may produce.
            temperature:         Sampling temperature; defaults to a low
                value (RAG answers should be faithful, not creative).
            timeout:             Per-request timeout in seconds.
            max_context_tokens:  Budget reserved for chunks inside the
                prompt; the system instructions and the question are
                counted *separately* and live in the model's headroom.
            include_breadcrumbs: When ``True``, prepend each chunk with
                ``[منبع: hierarchy_path]`` so the model can cite sources.
            chunk_separator:     Visual separator between successive
                chunks inside ``{context}``.
            prompt_template:     Python ``str.format`` template containing
                ``{context}`` and ``{question}`` placeholders.
        """
        cfg: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(cfg, __name__)

        if not _OPENAI_AVAILABLE:
            raise ImportError(
                "APIGenerator requires the 'openai' package. "
                "Install it with: pip install openai"
            )

        # ── connection ─────────────────────────────────────────────────
        self._base_url: str = base_url or get_nested(
            cfg, "generation", "api", "base_url",
            default="https://api.openai.com/v1",
        )
        self._model: str = model or get_nested(
            cfg, "generation", "api", "model", default="gpt-4o-mini",
        )
        env_key: str = api_key_env or get_nested(
            cfg, "generation", "api", "api_key_env",
            default="OPENAI_API_KEY",
        )

        # ── sampling ───────────────────────────────────────────────────
        self._max_tokens: int = (
            max_tokens if max_tokens is not None
            else get_nested(cfg, "generation", "api", "max_tokens", default=1024)
        )
        self._temperature: float = (
            temperature if temperature is not None
            else get_nested(cfg, "generation", "api", "temperature", default=0.1)
        )
        self._timeout: float = (
            timeout if timeout is not None
            else get_nested(cfg, "generation", "api", "timeout", default=30)
        )

        # ── prompt assembly ────────────────────────────────────────────
        self._max_context_tokens: int = (
            max_context_tokens if max_context_tokens is not None
            else get_nested(
                cfg, "generation", "prompt", "max_context_tokens", default=2000,
            )
        )
        # include_breadcrumbs is bool — can't use `or` (False would fall through).
        self._include_breadcrumbs: bool = (
            include_breadcrumbs if include_breadcrumbs is not None
            else get_nested(
                cfg, "generation", "prompt", "include_breadcrumbs", default=True,
            )
        )
        self._chunk_separator: str = chunk_separator or get_nested(
            cfg, "generation", "prompt", "chunk_separator", default="\n---\n",
        )
        self._prompt_template: str = prompt_template or get_nested(
            cfg, "generation", "prompt_template", default=_FALLBACK_PROMPT_TEMPLATE,
        )

        self._token_counter: Callable[[str], int] = (
            token_counter if token_counter is not None
            else _default_token_counter
        )

        # ── client ─────────────────────────────────────────────────────
        api_key = os.environ.get(env_key)
        if not api_key:
            # Do not fail construction — the fallback path in generate_stream
            # will surface a Persian error message at call time.  Logging at
            # WARNING is enough for the operator to spot misconfiguration.
            self._logger.warning(
                "APIGenerator: env var %s is unset. "
                "Calls will fall back to the user-visible error message.",
                env_key,
            )
        self._client = _OpenAIClient(
            api_key=api_key or "missing",
            base_url=self._base_url,
            timeout=self._timeout,
        )

        self._logger.debug(
            "APIGenerator ready. base_url=%s model=%s max_context_tokens=%d "
            "include_breadcrumbs=%s",
            self._base_url, self._model, self._max_context_tokens,
            self._include_breadcrumbs,
        )

    # ------------------------------------------------------------------
    # Public API — BaseGenerator contract
    # ------------------------------------------------------------------

    def generate_stream(
        self, question: str, chunks: list[Chunk]
    ) -> Iterator[str]:
        """Stream the LLM answer token-by-token.

        The full error envelope lives inside this method: the prompt
        assembly, the request creation, AND the event loop are each
        wrapped so a failure at any stage degrades to the localized
        fallback string instead of propagating.
        """
        # Prompt building can in principle raise (e.g. KeyError on a
        # malformed template).  Treat it identically to a network error.
        try:
            prompt = self._build_prompt(question, chunks)
        except Exception as exc:
            self._logger.error(
                "APIGenerator: prompt assembly failed. error=%s", exc,
            )
            yield _FALLBACK_MESSAGE
            return

        try:
            stream = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=self._max_tokens,
                temperature=self._temperature,
                stream=True,
            )
        except Exception as exc:
            self._logger.error(
                "APIGenerator: stream initialisation failed. model=%s error=%s",
                self._model, exc,
            )
            yield _FALLBACK_MESSAGE
            return

        try:
            for event in stream:
                # Some compatible providers occasionally emit events with no
                # choices (keep-alives, role-only deltas) — skip them silently.
                if not getattr(event, "choices", None):
                    continue
                delta = event.choices[0].delta
                token = getattr(delta, "content", None)
                if token:
                    yield token
        except Exception as exc:
            # The stream broke partway through.  We can't recover the partial
            # answer, but we can at least flag the failure to the user.
            self._logger.error(
                "APIGenerator: stream interrupted. model=%s error=%s",
                self._model, exc,
            )
            yield _FALLBACK_MESSAGE

    # ------------------------------------------------------------------
    # Prompt assembly
    # ------------------------------------------------------------------

    def _build_prompt(self, question: str, chunks: list[Chunk]) -> str:
        """Apply atomic dropping, format the kept chunks, fill the template."""
        kept = self._select_chunks_atomic(chunks)
        context = self._chunk_separator.join(self._format_one(c) for c in kept)
        self._logger.debug(
            "Prompt assembled. chunks_total=%d chunks_kept=%d",
            len(chunks), len(kept),
        )
        return self._prompt_template.format(context=context, question=question)

    def _select_chunks_atomic(self, chunks: list[Chunk]) -> list[Chunk]:
        """Keep a chunk only if its *whole* formatted form fits the budget.

        Stops at the first chunk that would overflow.  Subsequent chunks —
        even if individually smaller — are dropped to preserve rank order.
        This guarantees that no clause is split, so the LLM never reads a
        half-sentence.
        """
        budget = self._max_context_tokens
        used   = 0
        kept:  list[Chunk] = []
        for chunk in chunks:
            cost = self._token_counter(self._format_one(chunk))
            if used + cost > budget:
                break
            kept.append(chunk)
            used += cost
        return kept

    def _format_one(self, chunk: Chunk) -> str:
        """Render one chunk for inclusion in ``{context}``.

        With breadcrumbs enabled, prepends ``[منبع: …]`` so the LLM can
        cite the source by name (matches rule 3 in the prompt template).
        """
        body = chunk.text or ""
        if self._include_breadcrumbs and chunk.hierarchy_path:
            return f"[منبع: {chunk.hierarchy_path}]\n{body}"
        return body


# Last-resort template, used only when ``generation.prompt_template`` is
# missing from settings.yaml.  The canonical version lives in YAML so the
# instruction policy is editable without a code change.
_FALLBACK_PROMPT_TEMPLATE = (
    "تو دستیار هوشمند دانشگاه خواجه نصیر هستی. "
    "وظیفه تو پاسخ دقیق به سوالات بر اساس مستندات زیر است.\n\n"
    "[مستندات]\n{context}\n\n"
    "[قوانین اکید]\n"
    "۱. فقط و فقط از [مستندات] بالا برای پاسخ استفاده کن.\n"
    "۲. اگر پاسخ در مستندات نیست، دقیقاً بگو: "
    "«پاسخ این سوال در مستندات موجود یافت نشد.» و از خودت چیزی نساز.\n"
    "۳. در انتهای هر پاراگراف، نام منبع (مثلا: ماده ۲، تبصره ۱) را ذکر کن.\n\n"
    "سوال کاربر: {question}\n"
    "پاسخ:"
)
