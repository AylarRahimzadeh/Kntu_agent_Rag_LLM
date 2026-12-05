from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any, Optional

import numpy as np

from core.interfaces.base_embedder import BaseEmbedder
from core.interfaces.base_retriever import BaseRetriever
from core.interfaces.base_vector_store import BaseVectorStore
from core.models.document import Chunk
from modules.retrieval import metadata_filter
from utils.config_loader import get_nested, load_config
from utils.logger import get_logger_from_config

# ── Optional hazm import ─────────────────────────────────────────────────────
# WordTokenizer is purely rule/pattern-based — no pycrfsuite/CRF dependency.
# Import directly from submodule to avoid triggering hazm.__init__,
# which loads CRF-dependent classes and fails on Python 3.12.
try:
    from hazm.word_tokenizer import WordTokenizer as _HazmWordTokenizer
    _HAZM_AVAILABLE = True
except ImportError:
    _HAZM_AVAILABLE = False

# ── Optional rank-bm25 import ────────────────────────────────────────────────
try:
    from rank_bm25 import BM25Okapi as _BM25Okapi
    _BM25_AVAILABLE = True
except ImportError:
    _BM25_AVAILABLE = False

_BM25_INDEX_FILENAME = "bm25_index.pkl"


class HybridRetriever(BaseRetriever):
    """Retriever that fuses dense (semantic) and sparse (keyword) search results.

    Parent contract: ``core/interfaces/base_retriever.py``

    Two retrieval signals are combined:
        Dense  — cosine similarity between query and chunk embeddings (ChromaDB).
        Sparse — BM25 keyword overlap between query and chunk text (rank-bm25).

    Fusion strategy: Weighted Reciprocal Rank Fusion (RRF).
        For each candidate chunk the RRF score is:

            score(chunk) = dense_weight  / (rrf_k + rank_dense)
                         + sparse_weight / (rrf_k + rank_sparse)

        A chunk absent from one list contributes 0 from that list — it is
        not penalised, but cannot benefit from a signal it lacks.  Chunks
        present in both lists naturally accumulate higher scores.

    BM25 index lifecycle
    ~~~~~~~~~~~~~~~~~~~~
    The BM25 index is NOT populated automatically on construction.  The
    caller (``RAGOrchestrator``) must invoke ``add_chunks()`` immediately
    after every ``BaseVectorStore.add()`` call so that both stores remain
    in sync.  The corpus is rebuilt on each call — for ~350 chunks this
    takes < 10 ms and avoids the complexity of incremental updates.

    Persistence
    ~~~~~~~~~~~
    The BM25 corpus and chunk list are serialised as a pickle to
    ``<paths.vector_store_dir>/bm25_index.pkl`` after every ``add_chunks()``
    call.  On construction the file is loaded if present, making the
    retriever immediately usable across process restarts without re-indexing.

    Only the raw corpus (``list[list[str]]``) and the parallel chunk list
    are pickled — not the ``BM25Okapi`` object itself.  The index is
    rebuilt in memory from the corpus on load, which is more portable
    across rank-bm25 versions.

    Tokenisation
    ~~~~~~~~~~~~
    ``hazm.WordTokenizer(join_verb_parts=False)`` is used when available
    to respect ZWNJ and Persian compound-word boundaries.  Falls back to
    ``str.split()`` on Python 3.12 environments where hazm's import
    chain raises ``ImportError`` due to missing pycrfsuite.

    Normalisation is handled upstream by ``IngestionPipeline.normalize_text``
    before the query reaches this class.  Do NOT normalise again here (DRY).

    Attributes:
        _embedder:        Active embedding model for dense query encoding.
        _vector_store:    Populated vector store for the dense search pass.
        _dense_weight:    Weight applied to the dense RRF term.
        _sparse_weight:   Weight applied to the sparse RRF term.
        _top_k_dense:     Candidate pool size for the dense retrieval pass.
        _top_k_sparse:    Candidate pool size for the BM25 retrieval pass.
        _rrf_k:           RRF smoothing constant (default 60).
        _bm25_index_path: Absolute path to the BM25 pickle file.
        _word_tokenizer:  Hazm WordTokenizer instance, or ``None`` if unavailable.
        _bm25_corpus:     Tokenised texts parallel to ``_bm25_chunks``.
        _bm25_chunks:     Chunk objects in corpus order (row index → Chunk).
        _bm25:            In-memory BM25Okapi index; ``None`` when corpus is empty.
    """

    def __init__(
        self,
        embedder: BaseEmbedder,
        vector_store: BaseVectorStore,
        dense_weight: float = 0.6,
        sparse_weight: float = 0.4,
        top_k_dense: int = 10,
        top_k_sparse: int = 10,
        rrf_k: int = 60,
        bm25_index_path: Optional[str] = None,
    ) -> None:
        """Initialise the hybrid retriever and load any existing BM25 index.

        Args:
            embedder:         Active embedding model for query encoding.
            vector_store:     Populated ``BaseVectorStore`` for the dense pass.
            dense_weight:     Contribution weight of the dense ranking in RRF.
                              Combined with ``sparse_weight`` in the formula
                              ``score = dense_weight/(k+r_d) + sparse_weight/(k+r_s)``.
            sparse_weight:    Contribution weight of the BM25 ranking in RRF.
            top_k_dense:      Candidate pool size for the dense retrieval pass.
                              Typically ``pipeline.top_k * retrieval_top_k_multiplier``.
            top_k_sparse:     Candidate pool size for BM25 retrieval.
            rrf_k:            RRF smoothing constant (Cormack et al. 2009
                              recommend 60; smaller values amplify top-rank gaps).
            bm25_index_path:  Absolute or relative path to the BM25 pickle file.
                              Defaults to ``<paths.vector_store_dir>/bm25_index.pkl``
                              as configured in ``settings.yaml``.
        """
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        self._embedder: BaseEmbedder = embedder
        self._vector_store: BaseVectorStore = vector_store
        self._dense_weight: float = dense_weight
        self._sparse_weight: float = sparse_weight
        self._top_k_dense: int = top_k_dense
        self._top_k_sparse: int = top_k_sparse
        self._rrf_k: int = rrf_k

        # ── BM25 pickle path ─────────────────────────────────────────────────
        if bm25_index_path is not None:
            self._bm25_index_path = Path(bm25_index_path)
        else:
            store_dir: str = get_nested(
                self._config, "paths", "vector_store_dir",
                default="/kaggle/working/vector_store",
            )
            self._bm25_index_path = Path(store_dir) / _BM25_INDEX_FILENAME

        # ── Persian word tokeniser ───────────────────────────────────────────
        self._word_tokenizer: Any = None
        if _HAZM_AVAILABLE:
            self._word_tokenizer = _HazmWordTokenizer(join_verb_parts=False)
        else:
            self._logger.warning(
                "hazm not available — BM25 tokenisation falls back to "
                "whitespace split.  Install hazm==0.9.2 for full Persian "
                "tokenisation quality."
            )

        # ── In-memory BM25 state ─────────────────────────────────────────────
        self._bm25_corpus: list[list[str]] = []
        self._bm25_chunks: list[Chunk] = []
        self._bm25: Any = None  # BM25Okapi when corpus is non-empty

        # Suppresses repeated fallback warnings after the first occurrence.
        # Set to True once the "using split() instead of hazm" warning fires.
        self._tokenize_fallback_warned: bool = False

        # One-time flags that fire when a search engine is bypassed or fails.
        # Ensures the operator sees exactly one "single-engine mode" warning
        # per instance lifetime rather than one warning per query call.
        self._dense_fallback_warned: bool = False
        self._sparse_fallback_warned: bool = False

        # Tracks doc_ids already present in the BM25 corpus so that calling
        # add_chunks() with the same document twice does not create duplicate
        # BM25 entries (ChromaDB is idempotent via chunk_id upsert; BM25 is not).
        # Populated from _bm25_chunks on _load_bm25() so it survives restarts.
        self._indexed_doc_ids: set[str] = set()

        loaded = self._load_bm25()

        self._logger.debug(
            "HybridRetriever ready. dense_weight=%.2f sparse_weight=%.2f "
            "rrf_k=%d corpus_size=%d bm25_loaded_from_disk=%s",
            self._dense_weight,
            self._sparse_weight,
            self._rrf_k,
            len(self._bm25_chunks),
            loaded,
        )

    # ── Public contract (BaseRetriever + extension) ──────────────────────────

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        filters: Optional[dict] = None,
    ) -> list[Chunk]:
        """Retrieve the most relevant chunks for a Persian query.

        Executes both dense and sparse searches, then merges their ranked
        lists via Weighted RRF and returns the top ``top_k`` results.

        The query must be pre-normalised by the caller (e.g. via
        ``IngestionPipeline.normalize_text``).  Normalising again inside
        this method would violate DRY — ``RAGOrchestrator`` owns that step.

        Args:
            query:  Pre-normalised Persian question (Hazm-normalised text).
            top_k:  Maximum number of chunks to return.
            filters: Optional Chroma-style metadata filter.  The dense arm
                passes it to the vector store; the sparse arm applies the
                same predicate in Python before truncating to ``top_k``.

        Returns:
            RRF-ranked ``list[Chunk]``, most relevant first.
            May be shorter than ``top_k`` when the combined candidate pool
            contains fewer distinct chunks.
        """
        self._logger.debug(
            "retrieve() query=%r top_k=%d filters=%s", query, top_k, filters
        )

        dense_results = self._dense_search(query, self._top_k_dense, filters)
        sparse_results = self._sparse_search(query, self._top_k_sparse, filters)

        fused = self._reciprocal_rank_fusion(
            dense_results, sparse_results, k=self._rrf_k
        )

        self._logger.debug(
            "retrieve() done. dense_candidates=%d sparse_candidates=%d "
            "fused=%d returning=%d",
            len(dense_results),
            len(sparse_results),
            len(fused),
            min(top_k, len(fused)),
        )

        return fused[:top_k]

    def add_chunks(self, chunks: list[Chunk]) -> None:
        """Register new chunks in the BM25 index and persist the index to disk.

        This method must be called by ``RAGOrchestrator.index_document()``
        immediately after ``BaseVectorStore.add()`` to keep the BM25 corpus
        in sync with the dense store.

        Each call appends the new chunks to the existing corpus and rebuilds
        the ``BM25Okapi`` index from scratch.  This is intentional: rank-bm25
        does not support incremental updates, and for ~350 chunks a full
        rebuild takes < 10 ms.

        Args:
            chunks: Newly indexed chunks to register.  Each chunk's
                    ``vector_text`` is preferred over ``text`` for BM25
                    indexing because the breadcrumb prefix (e.g.
                    ``"آیین‌نامه > ماده ۳:"`` ) enriches keyword coverage.
                    Falls back to ``text`` when ``vector_text`` is ``None``.

        Raises:
            ImportError: When ``rank-bm25`` is not installed.
        """
        if not _BM25_AVAILABLE:
            raise ImportError(
                "rank-bm25 is required for BM25 indexing.\n"
                "Install it with:  pip install rank-bm25"
            )

        if not chunks:
            return

        # Deduplicate at doc level: BM25 is not idempotent (unlike ChromaDB).
        # Chunks whose doc_id is already indexed are dropped silently except
        # for a one-time warning so the Kaggle console stays clean.
        new_chunks = [c for c in chunks if c.doc_id not in self._indexed_doc_ids]
        skipped = len(chunks) - len(new_chunks)
        if skipped:
            skipped_ids = sorted({c.doc_id for c in chunks
                                   if c.doc_id in self._indexed_doc_ids})
            self._logger.warning(
                "BM25 deduplication: skipping %d chunk(s) from already-indexed "
                "doc(s). doc_ids=%s",
                skipped,
                skipped_ids,
            )

        if not new_chunks:
            return

        for chunk in new_chunks:
            source_text = chunk.vector_text if chunk.vector_text else chunk.text
            self._bm25_corpus.append(self._tokenize(source_text))
            self._bm25_chunks.append(chunk)

        self._indexed_doc_ids.update(c.doc_id for c in new_chunks)

        # Rebuild the full index — fast enough for our corpus size
        self._bm25 = _BM25Okapi(self._bm25_corpus)
        self._persist_bm25()

        self._logger.info(
            "BM25 index updated. added=%d skipped=%d corpus_total=%d",
            len(new_chunks),
            skipped,
            len(self._bm25_chunks),
        )

    def rebuild(self, chunks: list[Chunk]) -> None:
        """Replace the whole BM25 corpus with ``chunks`` and persist it.

        Unlike :meth:`add_chunks`, this method is a full, idempotent reset.
        ``add_chunks`` intentionally skips documents already present (the
        historical ingestion flow re-sends whole docs), which would silently
        leave a stale BM25 corpus after a Phase-3 rebuild.  The Phase-3
        indexer/finalize path must use this method so both stores contain
        exactly the same 1,861 records.
        """
        if not _BM25_AVAILABLE:
            raise ImportError(
                "rank-bm25 is required for BM25 indexing.\n"
                "Install it with:  pip install rank-bm25"
            )

        self._bm25_chunks = list(chunks)
        self._bm25_corpus = [
            self._tokenize(chunk.vector_text or chunk.text)
            for chunk in self._bm25_chunks
        ]
        self._indexed_doc_ids = {chunk.doc_id for chunk in self._bm25_chunks}
        self._bm25 = (
            _BM25Okapi(self._bm25_corpus)
            if self._bm25_corpus and _BM25_AVAILABLE
            else None
        )
        self._persist_bm25()
        self._logger.info(
            "BM25 index rebuilt from scratch. chunks=%d unique_docs=%d",
            len(self._bm25_chunks),
            len(self._indexed_doc_ids),
        )

    def remove_doc(self, doc_id: str) -> int:
        """Drop a document's chunks from the BM25 index and persist.

        The mirror of :meth:`add_chunks`, used when an admin deletes or
        re-indexes a single document.  Filters the corpus + chunk list by
        ``doc_id``, rebuilds the in-memory ``BM25Okapi`` from what remains, and
        re-persists the pickle so the change survives a restart.

        Args:
            doc_id: Document id whose chunks should be removed.

        Returns:
            Number of chunks removed (0 if the document was not indexed).
        """
        if doc_id not in self._indexed_doc_ids:
            return 0

        kept = [
            (chunk, tokens)
            for chunk, tokens in zip(self._bm25_chunks, self._bm25_corpus)
            if chunk.doc_id != doc_id
        ]
        removed = len(self._bm25_chunks) - len(kept)

        self._bm25_chunks = [chunk for chunk, _ in kept]
        self._bm25_corpus = [tokens for _, tokens in kept]
        self._indexed_doc_ids.discard(doc_id)

        # Rebuild the index from the surviving corpus (None when empty).
        self._bm25 = (
            _BM25Okapi(self._bm25_corpus)
            if self._bm25_corpus and _BM25_AVAILABLE
            else None
        )
        self._persist_bm25()

        self._logger.info(
            "BM25 index: removed %d chunk(s) for doc_id=%s corpus_total=%d",
            removed, doc_id, len(self._bm25_chunks),
        )
        return removed

    # ── Private retrieval helpers ────────────────────────────────────────────

    def _dense_search(
        self,
        query: str,
        top_k: int,
        filters: Optional[dict] = None,
    ) -> list[tuple[Chunk, float]]:
        """Encode the query and run a dense similarity search.

        Args:
            query: Pre-normalised Persian question.
            top_k: Number of candidates to retrieve from the vector store.
            filters: Optional ChromaDB ``where`` dict.

        Returns:
            List of ``(Chunk, similarity_score)`` sorted descending by score.
            Returns an empty list on any error so that the pipeline degrades
            gracefully to sparse-only retrieval.
        """
        try:
            query_vec: np.ndarray = self._embedder.embed(query)
            return self._vector_store.search(query_vec, top_k=top_k, filters=filters)
        except Exception as exc:  # pylint: disable=broad-except
            if not self._dense_fallback_warned:
                self._logger.warning(
                    "HybridRetriever: dense search failed — operating in "
                    "sparse-only mode for this instance. error=%s", exc,
                )
                self._dense_fallback_warned = True
            return []

    def _sparse_search(
        self,
        query: str,
        top_k: int,
        filters: Optional[dict] = None,
    ) -> list[tuple[Chunk, float]]:
        """Tokenise the query and run a BM25 keyword search.

        Only chunks with a strictly positive BM25 score are returned; chunks
        that share no vocabulary with the query contribute nothing to RRF
        and would only add noise.

        Args:
            query: Pre-normalised Persian question.
            top_k: Maximum number of candidates to retrieve.
            filters: Optional Chroma-style metadata filter.  When supplied,
                the whole score array is scanned (not just the first
                ``top_k`` rows) so a filtered candidate deep in the ranking
                is not lost.

        Returns:
            List of ``(Chunk, bm25_score)`` sorted descending by score,
            containing only entries with ``score > 0``.
            Returns an empty list when the BM25 index is empty, the query
            produces no tokens, or scoring raises an exception.
        """
        if self._bm25 is None:
            if not self._sparse_fallback_warned:
                self._logger.warning(
                    "HybridRetriever: BM25 index is empty — sparse search "
                    "bypassed. Call add_chunks() after indexing documents."
                )
                self._sparse_fallback_warned = True
            return []

        tokens = self._tokenize(query)
        if not tokens:
            return []

        try:
            scores: np.ndarray = self._bm25.get_scores(tokens)
        except Exception as exc:  # pylint: disable=broad-except
            if not self._sparse_fallback_warned:
                self._logger.warning(
                    "HybridRetriever: BM25 scoring failed — operating in "
                    "dense-only mode for this instance. error=%s", exc,
                )
                self._sparse_fallback_warned = True
            return []

        # Sort descending; short-circuit as soon as scores reach zero.
        sorted_indices = np.argsort(scores)[::-1]
        results: list[tuple[Chunk, float]] = []
        for idx in sorted_indices:
            score = float(scores[idx])
            if score <= 0.0:
                break
            chunk = self._bm25_chunks[int(idx)]
            if filters and not metadata_filter.matches(chunk.metadata, filters):
                continue
            results.append((chunk, score))
            if len(results) >= top_k:
                break

        return results

    def _reciprocal_rank_fusion(
        self,
        dense_results: list[tuple[Chunk, float]],
        sparse_results: list[tuple[Chunk, float]],
        k: int = 60,
    ) -> list[Chunk]:
        """Merge dense and sparse candidate lists using Weighted RRF.

        Formula::

            score(chunk) = dense_weight  / (k + rank_dense)
                         + sparse_weight / (k + rank_sparse)

        A chunk absent from one list contributes 0 from that list, not a
        negative weight.  Chunks that appear in both lists accumulate
        contributions from both signals and naturally rank higher.

        Args:
            dense_results:  Ranked candidates from ``_dense_search``.
            sparse_results: Ranked candidates from ``_sparse_search``.
            k:              RRF smoothing constant.  Larger values flatten
                            rank differences; smaller values sharpen them.

        Returns:
            De-duplicated list of ``Chunk`` objects sorted by descending
            RRF score.  All chunks from both input lists appear exactly once.
        """
        rrf_scores: dict[str, float] = {}
        chunk_map: dict[str, Chunk] = {}

        for rank, (chunk, _score) in enumerate(dense_results):
            rrf_scores[chunk.chunk_id] = (
                rrf_scores.get(chunk.chunk_id, 0.0)
                + self._dense_weight / (k + rank)
            )
            chunk_map[chunk.chunk_id] = chunk

        for rank, (chunk, _score) in enumerate(sparse_results):
            rrf_scores[chunk.chunk_id] = (
                rrf_scores.get(chunk.chunk_id, 0.0)
                + self._sparse_weight / (k + rank)
            )
            chunk_map[chunk.chunk_id] = chunk

        sorted_ids = sorted(
            rrf_scores, key=lambda cid: rrf_scores[cid], reverse=True
        )
        return [chunk_map[cid] for cid in sorted_ids]

    # ── BM25 tokenisation ────────────────────────────────────────────────────

    def _tokenize(self, text: str) -> list[str]:
        """Tokenise Persian text into a word list for BM25.

        Delegates to ``hazm.WordTokenizer(join_verb_parts=False)`` when
        available to correctly handle ZWNJ-separated compound words.  Falls
        back to ``str.split()`` (whitespace) when hazm is unavailable.

        Args:
            text: Normalised Persian string (Hazm-normalised at pipeline level).

        Returns:
            List of token strings.  Empty list for blank or empty input.
        """
        if not text or not text.strip():
            return []

        if self._word_tokenizer is not None:
            try:
                return self._word_tokenizer.tokenize(text)
            except Exception as exc:  # pylint: disable=broad-except
                self._logger.warning(
                    "HybridRetriever: hazm WordTokenizer raised an exception — "
                    "falling back to whitespace split() for this call. error=%s", exc
                )
                return text.split()

        # word_tokenizer is None (hazm not installed) — warn once to avoid console spam
        if not self._tokenize_fallback_warned:
            self._logger.warning(
                "HybridRetriever: Hazm WordTokenizer not found. "
                "Falling back to basic whitespace split for BM25."
            )
            self._tokenize_fallback_warned = True
        return text.split()

    # ── BM25 persistence ────────────────────────────────────────────────────

    def _persist_bm25(self) -> None:
        """Serialise the BM25 corpus and chunk list to disk as a pickle.

        The ``BM25Okapi`` object is intentionally NOT pickled — only the raw
        corpus (``list[list[str]]``) and chunk list are stored.  The index
        is rebuilt from the corpus on ``_load_bm25()``, which avoids
        compatibility issues across rank-bm25 versions.

        Errors during write are logged but do not interrupt the pipeline;
        the in-memory index remains valid even if persistence fails.
        """
        self._bm25_index_path.parent.mkdir(parents=True, exist_ok=True)

        payload: dict[str, Any] = {
            "corpus": self._bm25_corpus,
            "chunks": self._bm25_chunks,
        }
        try:
            with self._bm25_index_path.open("wb") as fh:
                pickle.dump(payload, fh, protocol=pickle.HIGHEST_PROTOCOL)
            self._logger.debug(
                "BM25 index persisted. path=%s size_kb=%.1f",
                self._bm25_index_path,
                self._bm25_index_path.stat().st_size / 1024,
            )
        except OSError as exc:
            self._logger.error(
                "Failed to persist BM25 index — in-memory index still valid. "
                "path=%s error=%s",
                self._bm25_index_path,
                exc,
            )

    def _load_bm25(self) -> bool:
        """Load BM25 corpus and chunks from the pickle file if it exists.

        Rebuilds the in-memory ``BM25Okapi`` index from the stored corpus so
        that queries can be served immediately after construction without
        requiring the caller to re-index all documents.

        Returns:
            ``True`` if the index was loaded and rebuilt successfully.
            ``False`` if the file does not exist or loading failed (in which
            case the retriever starts with an empty corpus).
        """
        if not self._bm25_index_path.exists():
            self._logger.debug(
                "No BM25 index on disk — starting with empty corpus. "
                "path=%s",
                self._bm25_index_path,
            )
            return False

        try:
            with self._bm25_index_path.open("rb") as fh:
                payload: dict[str, Any] = pickle.load(fh)

            self._bm25_corpus = payload.get("corpus", [])
            self._bm25_chunks = payload.get("chunks", [])

            if self._bm25_corpus and _BM25_AVAILABLE:
                self._bm25 = _BM25Okapi(self._bm25_corpus)

            # Reconstruct the deduplication set from the loaded chunks so that
            # add_chunks() correctly skips any doc that was already persisted.
            self._indexed_doc_ids = {chunk.doc_id for chunk in self._bm25_chunks}

            self._logger.info(
                "BM25 index loaded from disk. path=%s corpus_size=%d unique_docs=%d",
                self._bm25_index_path,
                len(self._bm25_chunks),
                len(self._indexed_doc_ids),
            )
            return True

        except Exception as exc:  # pylint: disable=broad-except
            self._logger.error(
                "Failed to load BM25 index — starting with empty corpus. "
                "path=%s error=%s",
                self._bm25_index_path,
                exc,
            )
            self._bm25_corpus = []
            self._bm25_chunks = []
            self._bm25 = None
            return False
