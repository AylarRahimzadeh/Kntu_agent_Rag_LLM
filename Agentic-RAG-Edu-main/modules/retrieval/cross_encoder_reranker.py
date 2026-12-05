from __future__ import annotations

import math
from typing import Any, Optional

from core.interfaces.base_reranker import BaseReranker
from core.models.document import Chunk
from utils.config_loader import get_nested, load_config
from utils.logger import get_logger_from_config

# ── Optional sentence-transformers import ────────────────────────────────────
# Guarded so that the class can be imported without the library installed;
# ImportError is raised lazily at construction time with a clear install hint.
try:
    from sentence_transformers import CrossEncoder as _CrossEncoder
    _ST_AVAILABLE = True
except ImportError:
    _CrossEncoder = None  # type: ignore[assignment,misc]
    _ST_AVAILABLE = False


class CrossEncoderReranker(BaseReranker):
    """Re-ranker backed by a Cross-Encoder model via sentence-transformers.

    Parent contract: ``core/interfaces/base_reranker.py``

    Unlike a Bi-Encoder (which embeds query and document independently),
    a Cross-Encoder receives the concatenated (query, document) pair as a
    single input and outputs a scalar relevance score via joint cross-attention.
    This mechanism is significantly more accurate than cosine similarity alone,
    at the cost of higher inference latency — which is why it is applied only
    to the small candidate pool produced by HybridRetriever.

    Usage pattern in the pipeline:
        1. ``HybridRetriever.retrieve()`` produces a candidate pool
           (e.g. top-20 when ``retrieval_top_k_multiplier=4``).
        2. ``CrossEncoderReranker.rerank()`` scores every (query, candidate) pair.
        3. ``RAGOrchestrator`` slices the result to the caller's ``top_k``.

    Model selection
    ~~~~~~~~~~~~~~~
    The model is loaded from ``settings.yaml → reranker.model_name``.
    Any HuggingFace cross-encoder compatible with ``sentence_transformers``
    can be used.  Two validated options for Persian:

    * ``safora/reranker-xlm-roberta-large`` — fine-tuned on PersianSciQA
      (IranDoc scientific abstracts) with Hard-Negative Mining.  Max effective
      length: 512 tokens.  Best accuracy on Persian academic/administrative
      texts.  (default)
    * ``BAAI/bge-reranker-v2-m3`` — multilingual, highest NDCG@10 on
      MIRACL-fa.  Max effective length: 512 tokens (fine-tuned at that
      length despite the underlying model supporting 8 192 positions).

    Switching between models requires only a one-line change in
    ``settings.yaml → reranker.model_name``.

    Text selection
    ~~~~~~~~~~~~~~
    ``settings.yaml → reranker.use_vector_text`` controls which chunk field
    is fed to the model:

    * ``false`` (default): ``chunk.text`` — pure semantic content without
      breadcrumb noise.  Recommended for accurate relevance scoring.
    * ``true``:  ``chunk.vector_text`` — includes the breadcrumb prefix
      (e.g. ``"آیین‌نامه > ماده ۳: …"``).  Useful for A/B testing whether
      hierarchical context improves reranking quality.
      Falls back to ``chunk.text`` when ``vector_text`` is ``None``.

    Attributes:
        _model:            Loaded ``CrossEncoder`` instance.
        _model_name:       HuggingFace repo ID of the active model.
        _batch_size:       (query, chunk) pairs processed per forward pass.
        _max_length:       Token cap per (query, document) pair.
        _use_vector_text:  Whether to prefer ``chunk.vector_text`` over ``chunk.text``.
        _score_warn_fired: One-time flag — fires the first time scoring fails.
    """

    #: Metadata key under which :meth:`rerank` records each chunk's raw
    #: cross-encoder relevance score.  Raw (un-normalised) so downstream
    #: consumers can apply the model-appropriate transform — safora / bge are
    #: already sigmoid [0, 1]; ms-marco models emit logits.  Additive: it never
    #: affects retrieval/eval, which read other metadata fields.
    SCORE_KEY: str = "rerank_score"

    def __init__(
        self,
        model_name: Optional[str] = None,
        device: Optional[str] = None,
        batch_size: Optional[int] = None,
        max_length: Optional[int] = None,
        use_vector_text: Optional[bool] = None,
        trust_remote_code: Optional[bool] = None,
    ) -> None:
        """Load the Cross-Encoder model from HuggingFace.

        All parameters default to values from ``settings.yaml → reranker.*``
        when ``None`` is passed, so zero-argument construction reads the full
        configuration automatically.

        Args:
            model_name:      HuggingFace repo ID.  Overrides
                             ``reranker.model_name`` in settings.
            device:          Compute device — ``'cuda'`` or ``'cpu'``.
                             Overrides ``reranker.device`` in settings.
            batch_size:      (query, chunk) pairs per forward pass.
                             Overrides ``reranker.batch_size`` in settings.
            max_length:      Maximum tokens per input pair.
                             Overrides ``reranker.max_length`` in settings.
            use_vector_text: If ``True``, use ``chunk.vector_text`` (breadcrumb +
                             text) instead of ``chunk.text``.  Overrides
                             ``reranker.use_vector_text`` in settings.
            trust_remote_code: Allow loading a model that ships custom modelling
                             code (required by e.g.
                             ``jinaai/jina-reranker-v2-base-multilingual``).
                             Overrides ``reranker.trust_remote_code`` in settings;
                             default ``False`` so standard models are unaffected.

        Raises:
            ImportError:  When ``sentence-transformers`` is not installed.
            RuntimeError: When the model fails to load from HuggingFace.
        """
        if not _ST_AVAILABLE:
            raise ImportError(
                "sentence-transformers is required for CrossEncoderReranker.\n"
                "Install it with:  pip install sentence-transformers"
            )

        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        # Resolve parameters: constructor argument → settings.yaml → hardcoded default
        self._model_name: str = model_name or get_nested(
            self._config, "reranker", "model_name",
            default="safora/reranker-xlm-roberta-large",
        )
        _device: str = device or get_nested(
            self._config, "reranker", "device", default="cuda",
        )
        self._batch_size: int = batch_size or get_nested(
            self._config, "reranker", "batch_size", default=32,
        )
        self._max_length: int = max_length or get_nested(
            self._config, "reranker", "max_length", default=512,
        )
        # use_vector_text is a bool — cannot use `or` (False is falsy).
        # Explicit None-check preserves the user's False default correctly.
        self._use_vector_text: bool = (
            use_vector_text
            if use_vector_text is not None
            else get_nested(
                self._config, "reranker", "use_vector_text", default=False,
            )
        )
        # trust_remote_code is a bool — same None-check pattern as use_vector_text.
        self._trust_remote_code: bool = (
            trust_remote_code
            if trust_remote_code is not None
            else get_nested(
                self._config, "reranker", "trust_remote_code", default=False,
            )
        )

        # Fires the first time _score_pairs() catches an exception,
        # then stays True so subsequent failures are silent.
        self._score_warn_fired: bool = False

        self._logger.info(
            "Loading CrossEncoder. model=%s device=%s batch_size=%d "
            "max_length=%d use_vector_text=%s trust_remote_code=%s",
            self._model_name, _device, self._batch_size,
            self._max_length, self._use_vector_text, self._trust_remote_code,
        )

        # Pass trust_remote_code ONLY when requested.  Standard models
        # (safora / bge / ms-marco) then load exactly as before — so older
        # sentence-transformers builds that don't accept the kwarg are never
        # affected, and only the opt-in custom-code models (jina) require a
        # version new enough to support it.
        ce_kwargs: dict[str, Any] = {
            "device": _device,
            "max_length": self._max_length,
        }
        if self._trust_remote_code:
            ce_kwargs["trust_remote_code"] = True

        self._model: _CrossEncoder = _CrossEncoder(self._model_name, **ce_kwargs)

        self._logger.info(
            "CrossEncoderReranker ready. model=%s", self._model_name,
        )

    # ── Public contract (BaseReranker) ───────────────────────────────────────

    def rerank(self, query: str, chunks: list[Chunk]) -> list[Chunk]:
        """Re-rank candidate chunks by cross-encoder relevance score.

        Scores every ``(query, chunk)`` pair in batches, then returns the
        full list sorted by descending relevance.  The caller
        (``RAGOrchestrator``) is responsible for the final ``[:top_k]`` slice.

        Args:
            query:  Pre-normalised Persian question (Hazm-normalised upstream).
            chunks: Candidate pool from ``HybridRetriever`` (typically 20).

        Returns:
            The same chunks sorted from most to least relevant.
            Returns the input list in its original order if it is empty or
            if scoring fails (one-time WARNING is logged on first failure).
        """
        if not chunks:
            return chunks

        self._logger.debug(
            "rerank() called. model=%s candidates=%d use_vector_text=%s",
            self._model_name, len(chunks), self._use_vector_text,
        )

        scores = self._score_pairs(query, chunks)
        if not scores:
            # _score_pairs already logged the warning; return unsorted so
            # the caller still gets results rather than an empty list.
            return chunks

        ranked = sorted(
            zip(chunks, scores),
            key=lambda pair: pair[1],
            reverse=True,
        )

        # Record the raw relevance score on each chunk so callers (e.g. the
        # serving layer's source cards) can surface it.  Stored raw; the
        # consumer applies the model-appropriate display transform.
        for chunk, score in ranked:
            chunk.metadata[self.SCORE_KEY] = float(score)

        self._logger.debug(
            "rerank() done. candidates=%d top_score=%.4f bottom_score=%.4f",
            len(ranked), ranked[0][1], ranked[-1][1],
        )

        return [chunk for chunk, _score in ranked]

    def score_texts(self, query: str, passages: list[str]) -> list[float]:
        """Score raw (query, passage) text pairs — no Chunk objects required.

        Serving-layer helper for the ``POST /rerank`` route (agentic dual
        retrieval): the client sends the deduped candidate texts and gets the
        raw cross-encoder score of each against ``query``. Scores are RAW
        (same convention as :attr:`SCORE_KEY`) — the caller applies the
        model-appropriate display transform (sigmoid/clamp).

        Returns an empty list if scoring fails (mirrors ``_score_pairs``).
        """
        if not passages:
            return []
        try:
            scores = self._model.predict(
                [(query, p or "") for p in passages],
                batch_size=self._batch_size,
                show_progress_bar=False,
            )
            return [float(s) for s in scores]
        except Exception as exc:  # noqa: BLE001 — a scoring failure must not crash serving
            if not self._score_warn_fired:
                self._logger.warning("score_texts() failed: %s", exc)
                self._score_warn_fired = True
            return []

    # ── Private helpers ──────────────────────────────────────────────────────

    def _score_pairs(self, query: str, chunks: list[Chunk]) -> list[float]:
        """Compute a relevance score for every (query, chunk) pair.

        Builds input pairs according to ``_use_vector_text``, then calls
        ``CrossEncoder.predict()`` in batches of ``_batch_size`` to bound
        VRAM usage on the T4.

        ``sentence_transformers.CrossEncoder`` applies sigmoid automatically
        when the model config has ``num_labels=1`` (as both safora and BAAI do),
        so scores are already in the [0, 1] range on return.

        Args:
            query:  Pre-normalised Persian question.
            chunks: Candidate chunks to score.

        Returns:
            Float scores parallel to ``chunks`` (higher = more relevant).
            Empty list on any exception (scoring failure).
        """
        pairs = [
            (
                query,
                (chunk.vector_text or chunk.text)
                if self._use_vector_text
                else chunk.text,
            )
            for chunk in chunks
        ]

        all_scores: list[float] = []
        num_batches = math.ceil(len(pairs) / self._batch_size)

        try:
            for i in range(num_batches):
                batch = pairs[i * self._batch_size: (i + 1) * self._batch_size]
                batch_scores = self._model.predict(batch)
                all_scores.extend(float(s) for s in batch_scores)

        except Exception as exc:  # pylint: disable=broad-except
            if not self._score_warn_fired:
                self._logger.warning(
                    "CrossEncoderReranker: scoring failed — returning "
                    "candidates in original retrieval order. error=%s", exc,
                )
                self._score_warn_fired = True
            return []

        return all_scores
