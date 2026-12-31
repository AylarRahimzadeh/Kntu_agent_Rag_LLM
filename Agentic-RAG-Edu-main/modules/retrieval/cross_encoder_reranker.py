from __future__ import annotations

import os
from pathlib import Path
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
        backend: Optional[str] = None,
        onnx_dir: Optional[str] = None,
    ) -> None:
        """Load the Cross-Encoder model (PyTorch or ONNX int8).

        All parameters default to values from ``settings.yaml → reranker.*``
        when ``None`` is passed.  The optional ONNX backend is selected via
        ``RERANK_BACKEND=onnx_int8`` + ``RERANK_ONNX_DIR=...`` (or the explicit
        constructor arguments).  Any ONNX load/validation error falls back to
        the original sentence-transformers PyTorch path.

        Raises:
            ImportError:  When fallback is needed and ``sentence-transformers``
                          is not installed.
            RuntimeError: When the model fails to load.
        """
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        # Resolve parameters: constructor argument → settings.yaml → hardcoded default
        self._model_name: str = model_name or get_nested(
            self._config, "reranker", "model_name",
            default="safora/reranker-xlm-roberta-large",
        )
        self._device: str = device or get_nested(
            self._config, "reranker", "device", default="cuda",
        )
        self._batch_size: int = batch_size or get_nested(
            self._config, "reranker", "batch_size", default=32,
        )
        env_batch = os.environ.get("RERANK_BATCH_SIZE", "").strip()
        if batch_size is None and env_batch:
            try:
                self._batch_size = max(1, int(env_batch))
            except ValueError:
                self._logger.warning(
                    "Ignoring invalid RERANK_BATCH_SIZE=%r", env_batch
                )
        self._batch_size = max(1, int(self._batch_size))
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

        self._backend_requested: str = (
            backend
            if backend is not None
            else os.environ.get("RERANK_BACKEND", "torch")
        ).strip().lower() or "torch"
        self._onnx_dir: str = (
            onnx_dir
            if onnx_dir is not None
            else os.environ.get("RERANK_ONNX_DIR", "")
        ).strip()
        self._backend: str = "torch"
        self._onnx_session: Any = None
        self._onnx_tokenizer: Any = None
        self._onnx_input_names: set[str] = set()
        self._model: Any = None

        if self._backend_requested in ("onnx", "onnx_int8", "onnx-int8"):
            try:
                self._load_onnx_backend()
            except Exception as exc:  # noqa: BLE001 — always fall back to torch
                self._logger.warning(
                    "ONNX reranker unavailable (%s) — falling back to PyTorch "
                    "CrossEncoder. requested=%s dir=%s",
                    exc, self._backend_requested, self._onnx_dir,
                )
                self._onnx_session = None
                self._onnx_tokenizer = None
                self._backend = "torch"

        if self._backend != "onnx_int8":
            self._load_torch_backend()

        self._logger.info(
            "CrossEncoderReranker ready. model=%s backend=%s batch_size=%d "
            "max_length=%d",
            self._model_name, self._backend, self._batch_size,
            self._max_length,
        )

    @property
    def backend(self) -> str:
        """Active backend name: ``onnx_int8`` or ``torch``."""
        return getattr(self, "_backend", "torch")

    def _load_torch_backend(self) -> None:
        """Load the original sentence-transformers CrossEncoder."""
        if not _ST_AVAILABLE:
            raise ImportError(
                "sentence-transformers is required for CrossEncoderReranker.\n"
                "Install it with:  pip install sentence-transformers"
            )
        self._logger.info(
            "Loading PyTorch CrossEncoder. model=%s device=%s batch_size=%d "
            "max_length=%d use_vector_text=%s trust_remote_code=%s",
            self._model_name, self._device, self._batch_size,
            self._max_length, self._use_vector_text, self._trust_remote_code,
        )
        # Pass trust_remote_code ONLY when requested.  Standard models
        # (safora / bge / ms-marco) then load exactly as before — so older
        # sentence-transformers builds that don't accept the kwarg are never
        # affected, and only the opt-in custom-code models (jina) require a
        # version new enough to support it.
        ce_kwargs: dict[str, Any] = {
            "device": self._device,
            "max_length": self._max_length,
        }
        if self._trust_remote_code:
            ce_kwargs["trust_remote_code"] = True
        self._model = _CrossEncoder(self._model_name, **ce_kwargs)
        self._backend = "torch"

    def _load_onnx_backend(self) -> None:
        """Load the dynamic-int8 ONNX session + tokenizer from local disk."""
        import onnxruntime as ort
        from transformers import AutoTokenizer

        if not self._onnx_dir:
            raise RuntimeError("RERANK_ONNX_DIR is empty")
        onnx_root = Path(self._onnx_dir)
        if not onnx_root.is_dir():
            raise FileNotFoundError(self._onnx_dir)
        expected_model = os.environ.get(
            "RERANK_ONNX_MODEL", "safora/reranker-xlm-roberta-large"
        ).strip()
        if expected_model and self._model_name != expected_model:
            raise RuntimeError(
                "ONNX artifacts are for %r, active model is %r"
                % (expected_model, self._model_name)
            )
        onnx_file = os.environ.get("RERANK_ONNX_FILE", "model_int8.onnx")
        model_path = onnx_root / onnx_file
        if not model_path.is_file():
            alt = onnx_root / "model.onnx"
            if alt.is_file():
                model_path = alt
            else:
                raise FileNotFoundError(str(model_path))

        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.intra_op_num_threads = max(
            1, int(os.environ.get("RERANK_ONNX_INTRA_OP_THREADS", "4"))
        )
        so.inter_op_num_threads = max(
            1, int(os.environ.get("RERANK_ONNX_INTER_OP_THREADS", "1"))
        )
        so.log_severity_level = 3
        session = ort.InferenceSession(
            str(model_path), sess_options=so, providers=["CPUExecutionProvider"]
        )
        tokenizer = AutoTokenizer.from_pretrained(
            str(onnx_root), local_files_only=True
        )
        input_names = {item.name for item in session.get_inputs()}
        if not {"input_ids", "attention_mask"}.issubset(input_names):
            raise RuntimeError(
                "ONNX model inputs missing input_ids/attention_mask: %s"
                % sorted(input_names)
            )
        self._onnx_session = session
        self._onnx_tokenizer = tokenizer
        self._onnx_input_names = input_names
        self._backend = "onnx_int8"
        self._logger.info(
            "Loading ONNX int8 reranker. path=%s model=%s threads=%d "
            "batch_size=%d max_length=%d",
            model_path, self._model_name, so.intra_op_num_threads,
            self._batch_size, self._max_length,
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
        raw cross-encoder score of each against ``query``. Scores are in the
        same [0, 1] sigmoid scale as :attr:`SCORE_KEY` (safora / BGE already
        apply sigmoid inside ``CrossEncoder.predict``; the ONNX path applies
        the identical sigmoid explicitly so ranking and display scores stay
        comparable).

        Returns an empty list if scoring fails (mirrors ``_score_pairs``).
        """
        if not passages:
            return []
        try:
            return self._predict_pairs(
                [(query, p or "") for p in passages]
            )
        except Exception as exc:  # noqa: BLE001 — a scoring failure must not crash serving
            if not getattr(self, "_score_warn_fired", False):
                self._logger.warning("score_texts() failed: %s", exc)
                self._score_warn_fired = True
            return []

    # ── Private helpers ──────────────────────────────────────────────────────

    def _predict_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        """Dispatch batched (query, passage) scoring to the active backend."""
        if not pairs:
            return []
        batch_size = max(1, int(getattr(self, "_batch_size", 32) or 32))
        if getattr(self, "_backend", "torch") == "onnx_int8":
            try:
                return self._predict_onnx_pairs(pairs, batch_size)
            except Exception as exc:  # noqa: BLE001 — runtime fallback to torch
                self._logger.warning(
                    "ONNX reranker scoring failed (%s) — falling back to "
                    "PyTorch for this and subsequent calls.", exc,
                )
                try:
                    self._load_torch_backend()
                except Exception as load_exc:  # noqa: BLE001
                    self._logger.warning(
                        "PyTorch fallback load failed: %s", load_exc
                    )
                    raise exc
        return self._predict_torch_pairs(pairs, batch_size)

    def _predict_torch_pairs(
        self, pairs: list[tuple[str, str]], batch_size: int
    ) -> list[float]:
        scores: list[float] = []
        for i in range(0, len(pairs), batch_size):
            batch = pairs[i: i + batch_size]
            batch_scores = self._model.predict(batch)
            scores.extend(float(s) for s in batch_scores)
        return scores

    def _predict_onnx_pairs(
        self, pairs: list[tuple[str, str]], batch_size: int
    ) -> list[float]:
        """Run dynamic-int8 ONNX inference in batches with sigmoid output."""
        import numpy as np

        max_length = max(1, int(getattr(self, "_max_length", 512) or 512))
        input_names = set(getattr(self, "_onnx_input_names", set()) or set())
        # Sort pairs by rough length so each batch pads similar-length inputs
        # (on long Persian passages this cuts padding waste substantially),
        # then write scores back to the caller's original order.
        order = sorted(
            range(len(pairs)),
            key=lambda idx: len(pairs[idx][0]) + len(pairs[idx][1]),
        )
        scores = [0.0] * len(pairs)
        for start in range(0, len(order), batch_size):
            indices = order[start: start + batch_size]
            batch = [pairs[idx] for idx in indices]
            queries = [pair[0] for pair in batch]
            passages = [pair[1] for pair in batch]
            encoded = self._onnx_tokenizer(
                queries,
                passages,
                padding=True,
                truncation=True,
                max_length=max_length,
                return_tensors="np",
            )
            feeds: dict[str, Any] = {}
            for name in input_names:
                if name in encoded:
                    feeds[name] = np.asarray(encoded[name], dtype=np.int64)
                elif name == "token_type_ids":
                    feeds[name] = np.zeros(
                        np.asarray(encoded["input_ids"]).shape, dtype=np.int64
                    )
            outputs = self._onnx_session.run(None, feeds)
            logits = np.asarray(outputs[0], dtype=np.float64).reshape(-1)
            clipped = np.clip(logits, -60.0, 60.0)
            probs = 1.0 / (1.0 + np.exp(-clipped))
            for idx, prob in zip(indices, probs):
                scores[idx] = float(prob)
        return scores

    def _score_pairs(self, query: str, chunks: list[Chunk]) -> list[float]:
        """Compute a relevance score for every (query, chunk) pair.

        Builds input pairs according to ``_use_vector_text``, then scores them
        in batches of ``_batch_size`` via the active backend (ONNX int8 with
        PyTorch fallback, or the original sentence-transformers CrossEncoder).

        Both backends return sigmoid probabilities in [0, 1] for single-label
        models (safora / BAAI), so ``_display_score`` and ranking are unchanged.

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
        try:
            return self._predict_pairs(pairs)
        except Exception as exc:  # pylint: disable=broad-except
            if not getattr(self, "_score_warn_fired", False):
                self._logger.warning(
                    "CrossEncoderReranker: scoring failed — returning "
                    "candidates in original retrieval order. error=%s", exc,
                )
                self._score_warn_fired = True
            return []
