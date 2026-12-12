from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from core.interfaces.base_chunker import BaseChunker
from core.interfaces.base_embedder import BaseEmbedder
from core.interfaces.base_generator import BaseGenerator
from core.interfaces.base_reranker import BaseReranker
from core.interfaces.base_retriever import BaseRetriever
from core.interfaces.base_vector_store import BaseVectorStore
from core.models.document import Chunk
from core.models.rag_answer import StreamedRAGAnswer
from modules.ingestion.ingestion_pipeline import IngestionPipeline
from utils.config_loader import get_nested, load_config
from utils.logger import get_logger_from_config


_ARTICLE_QUERY_RE = re.compile(r"ماده\s*([۰-۹0-9]+)")
_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def _article_number_from_question(question: str) -> Optional[int]:
    """Extract «ماده ۴۳» / «ماده 43» from a normalized Persian question."""
    match = _ARTICLE_QUERY_RE.search(question or "")
    if not match:
        return None
    try:
        return int(match.group(1).translate(_PERSIAN_DIGITS))
    except ValueError:
        return None


def _promote_article(chunks: list[Chunk], article_no: Optional[int]) -> list[Chunk]:
    """Stable-promote chunks with an exact article number.

    The cross-encoder sees ``chunk.text`` (which legally should not contain a
    synthetic title/article prefix).  A query like «ماده ۴۳ ...» can therefore
    retrieve the right chunk by BM25 but have it demoted by the reranker.  This
    narrow, explicit intent wins over a generic relevance score and keeps the
    cited excerpt untouched.
    """
    if not article_no:
        return chunks
    matching = [
        chunk for chunk in chunks
        if int(chunk.metadata.get("article_no") or 0) == article_no
    ]
    if not matching:
        return chunks
    matching_ids = {id(chunk) for chunk in matching}
    return matching + [chunk for chunk in chunks if id(chunk) not in matching_ids]


@dataclass
class StagedSearch:
    """Both retrieval stages of a single query, for two-stage evaluation.

    Attributes:
        first_stage: The retriever's ranked candidate pool **before** reranking
            (up to ``top_k * retrieval_top_k_multiplier`` chunks).  This is what
            the reranker is allowed to choose from — its recall is the ceiling
            the second stage can reach.
        final: The chunks returned to the caller **after** reranking, truncated
            to ``top_k``.  Identical to what :meth:`RAGOrchestrator.search`
            returns for the same query.
    """

    first_stage: list[Chunk]
    final: list[Chunk]


class RAGOrchestrator:
    """Central coordinator of the full RAG pipeline.

    All dependencies are injected via the constructor so that any module can
    be swapped without touching this class.  The two ingestion-side concerns
    (parsing + extraction + normalisation) are hidden behind ``IngestionPipeline``
    following the Facade pattern, keeping this class unaware of Markdown,
    Hazm, or hierarchy details.

    Indexing flow (index_document):
        1. Read raw Markdown file from disk.
        2. ``IngestionPipeline.run()`` → ``HierarchyTree``
        3. ``BaseChunker.chunk()``     → ``list[Chunk]``
        4. ``BaseEmbedder.embed_batch([c.vector_text …])`` → ``np.ndarray``
        5. Attach vectors to chunks; ``BaseVectorStore.add()`` persists both.

    Search flow (search):
        1. ``IngestionPipeline.normalize_text(question)`` — same normalisation
           as document text, so query and index share the same character space.
        2. ``BaseRetriever.retrieve()`` — hybrid BM25 + dense search.
        3. ``BaseReranker.rerank()``    — cross-encoder pass (if configured).
        4. Returns ranked ``list[Chunk]``.

    Chat flow (ask):
        1. Reuses :meth:`search` to obtain ranked chunks.
        2. ``BaseGenerator.generate_stream(question, chunks)`` — streams the
           Persian LLM answer token-by-token.
        3. Returns :class:`StreamedRAGAnswer` carrying both the live stream
           and the source chunks so the UI can render citations immediately.

    Typical usage::

        pipeline  = IngestionPipeline(token_estimator=tokenizer.count_tokens)
        chunker   = HierarchicalChunker(token_estimator=tokenizer.count_tokens)
        embedder  = ParsBERTEmbedder()
        store     = ChromaDBStore()
        retriever = HybridRetriever(store, embedder)

        orchestrator = RAGOrchestrator(
            ingestion_pipeline=pipeline,
            chunker=chunker,
            embedder=embedder,
            vector_store=store,
            retriever=retriever,
        )
        orchestrator.index_document("path/to/regulation.md")
        chunks = orchestrator.search("شرط فارغ‌التحصیلی چیست؟")
        answer = orchestrator.ask("شرط فارغ‌التحصیلی چیست؟")
        for token in answer.stream:
            print(token, end="", flush=True)

    Attributes:
        _ingestion: Facade wrapping Parser → Extractor → Normalizer.
        _chunker:   Splits a normalised ``HierarchyTree`` into ``Chunk`` objects.
        _embedder:  Converts ``Chunk.vector_text`` into dense vectors.
        _store:     Persists and retrieves embedded chunks.
        _retriever: Executes hybrid BM25 + dense retrieval.
        _reranker:  Optional cross-encoder reranking pass.
        _generator: Optional LLM backend for chat-style answers.  When
            ``None``, :meth:`ask` raises a clear error and callers must
            use :meth:`search` directly.
    """

    def __init__(
        self,
        ingestion_pipeline: IngestionPipeline,
        chunker: BaseChunker,
        embedder: BaseEmbedder,
        vector_store: BaseVectorStore,
        retriever: BaseRetriever,
        reranker: Optional[BaseReranker] = None,
        generator: Optional[BaseGenerator] = None,
    ) -> None:
        """Initialise the orchestrator via dependency injection.

        Args:
            ingestion_pipeline: Configured ``IngestionPipeline`` instance that
                handles Parse → Extract → Normalize for every document.
            chunker:      Splits a normalised ``HierarchyTree`` into chunks.
            embedder:     Produces dense vectors from ``Chunk.vector_text``.
            vector_store: Persists embedded chunks for retrieval.
            retriever:    Executes BM25 + dense search at query time.
            reranker:     Optional cross-encoder applied after initial retrieval.
            generator:    Optional LLM backend used by :meth:`ask`.  When
                omitted, the orchestrator still works in search-only mode.
        """
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        self._ingestion: IngestionPipeline       = ingestion_pipeline
        self._chunker:   BaseChunker             = chunker
        self._embedder:  BaseEmbedder            = embedder
        self._store:     BaseVectorStore         = vector_store
        self._retriever: BaseRetriever           = retriever
        self._reranker:  Optional[BaseReranker]  = reranker
        self._generator: Optional[BaseGenerator] = generator

        # When a reranker is present, retrieve this many candidates and let the
        # reranker narrow them to the caller-requested top_k.
        # Sourced from pipeline.retrieval_top_k_multiplier in settings.yaml.
        self._top_k_multiplier: int = get_nested(
            self._config, "pipeline", "retrieval_top_k_multiplier", default=4
        )

        self._logger.debug(
            "RAGOrchestrator ready. chunker=%s reranker=%s generator=%s "
            "top_k_multiplier=%d",
            type(self._chunker).__name__,
            type(self._reranker).__name__ if self._reranker else "None",
            type(self._generator).__name__ if self._generator else "None",
            self._top_k_multiplier,
        )

    # ------------------------------------------------------------------
    # Indexing
    # ------------------------------------------------------------------

    def index_document(self, source_path: str) -> None:
        """Load, process, embed, and index a single Markdown document.

        Steps:
            1. Read file from disk.
            2. ``IngestionPipeline.run()``   → ``HierarchyTree``
            3. ``BaseChunker.chunk()``        → ``list[Chunk]``
            4. ``BaseEmbedder.embed_batch()`` → ``np.ndarray`` (n, dim)
            5. Attach each vector to its chunk's ``embedding`` field.
            6. ``BaseVectorStore.add()``      → persist chunks + embeddings.

        Args:
            source_path: Absolute or relative path to a Markdown file.
        """
        raw_markdown: str = Path(source_path).read_text(encoding="utf-8")
        self.index_text(raw_markdown, source=source_path)

    @staticmethod
    def _regulation_metadata(metadata: dict | None) -> dict:
        """Keep only the recognised regulation metadata keys."""
        keys = (
            "regulation_title",
            "regulation_key",
            "regulation_year",
            "approval_date",
            "amendment_date",
            "issued_by",
            "is_current",
            "status",
            "effective_date",
            "valid_until",
            "parent_doc_id",
            "superseded_by",
            "amends",
            "supersedes",
            "calendar",
        )
        source = metadata or {}
        return {key: source[key] for key in keys if source.get(key) not in (None, "")}

    @staticmethod
    def _metadata_header(metadata: dict) -> str:
        """Short identity header embedded in the vector text (not in excerpts).

        Persian digits are used for the year/date so a year-qualified Persian
        query («آیین‌نامه ۱۴۰۳») also matches the BM25/dense identity header.
        """
        to_fa = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
        parts: list[str] = []
        if metadata.get("regulation_title"):
            parts.append(f"آیین‌نامه: {metadata['regulation_title']}")
        if metadata.get("regulation_year"):
            parts.append(f"سال تصویب: {str(metadata['regulation_year']).translate(to_fa)}")
        if metadata.get("approval_date"):
            parts.append(f"تاریخ تصویب: {str(metadata['approval_date']).translate(to_fa)}")
        return " | ".join(parts)

    def index_text(self, raw_markdown: str, *, source: str = "<text>") -> None:
        """Process, embed, and index raw Markdown text directly (no file).

        Identical to :meth:`index_document` but takes the Markdown content in
        memory, so callers that already have the text (e.g. a document uploaded
        over HTTP) don't need to stage a temp file on disk.

        Args:
            raw_markdown: Full Markdown content of one document.
            source:       Label used only for logging/provenance.
        """
        self._logger.info("Indexing document. source=%s", source)

        tree                      = self._ingestion.run(raw_markdown)
        chunks: list[Chunk]       = self._chunker.chunk(tree)

        # Propagate document-level regulation metadata (front-matter) to every
        # chunk so retrieval can cite «which regulation, which year».  The
        # identity header is added to vector_text only (used for embedding and
        # BM25) — not to the excerpt shown to the user.
        document_metadata = self._regulation_metadata(tree.metadata)
        identity_header = self._metadata_header(document_metadata)
        for chunk in chunks:
            chunk.metadata.update(document_metadata)
            if identity_header:
                base_vector = chunk.vector_text or chunk.text
                chunk.vector_text = f"[{identity_header}]\n{base_vector}"

        vector_texts: list[str]   = [c.vector_text or c.text for c in chunks]
        embeddings: np.ndarray    = self._embedder.embed_batch(vector_texts)

        for chunk, vector in zip(chunks, embeddings):
            chunk.embedding = vector

        self._store.add(chunks, embeddings)

        # Keep the BM25 sparse index in sync with the dense store.
        # No-op for retrievers that do not override BaseRetriever.add_chunks().
        self._retriever.add_chunks(chunks)

        self._logger.info(
            "Indexed %d chunks. doc_id=%s source=%s",
            len(chunks),
            tree.doc_id,
            source,
        )

    def index_batch(self, source_paths: list[str]) -> None:
        """Index multiple Markdown documents sequentially.

        Args:
            source_paths: List of file paths to index.
        """
        self._logger.info("Batch indexing %d documents.", len(source_paths))
        for path in source_paths:
            self.index_document(path)

    # ------------------------------------------------------------------
    # Search — retrieval-only path
    # ------------------------------------------------------------------

    def search(
        self,
        question: str,
        top_k: int = 5,
        retrieve_k: Optional[int] = None,
        filters: Optional[dict] = None,
        rerank: bool = True,
    ) -> list[Chunk]:
        """Retrieve the most relevant chunks for a Persian question.

        The question is normalised with the same Hazm pipeline used during
        indexing, so Arabic/Persian character variants and diacritics are
        unified before they reach the retriever.

        Steps:
            1. ``IngestionPipeline.normalize_text()`` — Hazm normalisation.
            2. ``BaseRetriever.retrieve()``            — BM25 + dense search.
            3. ``BaseReranker.rerank()``               — cross-encoder (if set).

        Args:
            question:   User question in Persian.
            top_k:      Maximum number of chunks to return (the final, post-rerank
                        count).
            retrieve_k: Explicit size of the candidate pool fed to the reranker.
                        When ``None`` (the standalone / evaluation default) the
                        pool is derived as ``top_k * retrieval_top_k_multiplier``.
                        Callers that own BOTH knobs independently — e.g. the
                        serving layer driven by the web app's separate
                        ``retrieval_top_k`` / ``rerank_top_k`` sliders — pass the
                        pool size here so the built-in multiplier does not
                        double-count it.
            filters: Optional metadata filter (Chroma-style ``where`` dict)
                applied to both dense and sparse retrieval before fusion.
            rerank: When ``False`` the cross-encoder pass is skipped and the
                hybrid retrieval ranking is returned (truncated to ``top_k``).
                Used by the dual-retrieval client, which batches one ``/rerank``
                over both arms instead of paying for two engine-side passes.

        Returns:
            Ranked list of ``Chunk`` objects, most relevant first.
        """
        # When a reranker is present, over-retrieve so the reranker has a
        # meaningful candidate pool to choose from.  Without this, reranking
        # the same top_k=5 chunks that retrieval already ranked would add
        # latency without improving result quality. An explicit ``retrieve_k``
        # overrides the multiplier (the caller already knows the pool size).
        rerank_on = bool(rerank) and self._reranker is not None
        if retrieve_k is not None:
            retrieve_k = max(int(retrieve_k), top_k)
        else:
            retrieve_k = (
                top_k * self._top_k_multiplier if rerank_on else top_k
            )

        self._logger.debug(
            "Search received. question=%r top_k=%d retrieve_k=%d reranker=%s",
            question, top_k, retrieve_k, self._reranker is not None,
        )

        normalized_question: str = self._ingestion.normalize_text(question)
        article_no = _article_number_from_question(normalized_question)
        candidates: list[Chunk]  = self._retriever.retrieve(
            normalized_question, top_k=retrieve_k, filters=filters
        )
        candidates = _promote_article(candidates, article_no)

        if rerank_on:
            candidates = self._reranker.rerank(normalized_question, candidates)
            # Promote before the final cut: an exact «ماده ۴۳» intent must not
            # be dropped merely because the cross-encoder placed it at rank 5.
            candidates = _promote_article(candidates, article_no)[:top_k]
        else:
            candidates = candidates[:top_k]

        self._logger.debug(
            "Search complete. retrieved=%d returned=%d",
            retrieve_k, len(candidates),
        )
        return candidates

    # ------------------------------------------------------------------
    # Two-stage search — exposes the pre-rerank pool for evaluation
    # ------------------------------------------------------------------

    def search_stages(
        self,
        question: str,
        top_k: int = 5,
        filters: Optional[dict] = None,
    ) -> StagedSearch:
        """Like :meth:`search`, but returns BOTH retrieval stages.

        Used by the evaluation harness to measure the division of labour
        between the two stages: the first stage's job is to pull every relevant
        chunk into the candidate pool (recall), while the reranker's job is to
        push the most relevant ones to the top (precision) without dropping
        recall.  ``final`` is exactly what :meth:`search` would return.

        Args:
            question: User question in Persian.
            top_k:    Number of chunks in the final (post-rerank) result.

        Returns:
            A :class:`StagedSearch` with ``first_stage`` (pre-rerank pool) and
            ``final`` (post-rerank top_k).
        """
        retrieve_k = (
            top_k * self._top_k_multiplier if self._reranker is not None else top_k
        )
        normalized_question: str = self._ingestion.normalize_text(question)
        article_no = _article_number_from_question(normalized_question)
        candidates: list[Chunk] = self._retriever.retrieve(
            normalized_question, top_k=retrieve_k, filters=filters
        )
        candidates = _promote_article(candidates, article_no)
        first_stage = list(candidates)

        if self._reranker is not None:
            final = self._reranker.rerank(normalized_question, candidates)
            final = _promote_article(final, article_no)[:top_k]
        else:
            final = candidates[:top_k]

        return StagedSearch(first_stage=first_stage, final=final)

    # ------------------------------------------------------------------
    # Ask — full chat path (search + generate)
    # ------------------------------------------------------------------

    def ask(self, question: str, top_k: int = 5) -> StreamedRAGAnswer:
        """Answer a Persian question with citations, streaming the response.

        Internally this is :meth:`search` followed by
        :meth:`BaseGenerator.generate_stream`.  The returned answer carries
        BOTH the live token stream AND the source chunks, so the UI can
        render the citation panel immediately while the answer is still
        being produced.

        The generator is responsible for atomic chunk dropping, prompt
        template assembly, and graceful degradation on LLM failures —
        the orchestrator stays agnostic of all three concerns.

        Args:
            question: User question in Persian.
            top_k:    Maximum number of chunks to retrieve and cite.

        Returns:
            A :class:`StreamedRAGAnswer` with ``.stream`` (iterator of text
            fragments) and ``.sources`` (full chunk list).

        Raises:
            RuntimeError: If no generator was injected at construction.
                Callers without a configured LLM should use :meth:`search`.
        """
        if self._generator is None:
            raise RuntimeError(
                "RAGOrchestrator.ask() requires a BaseGenerator. "
                "Inject one via the 'generator' constructor argument, "
                "or use search() for retrieval-only access."
            )

        self._logger.debug(
            "Ask received. question=%r top_k=%d generator=%s",
            question, top_k, type(self._generator).__name__,
        )

        chunks = self.search(question, top_k=top_k)
        # Re-normalise: the generator should see the same canonical question
        # form that the retriever scored against, so source citations and
        # answer phrasing stay aligned.
        normalized_question = self._ingestion.normalize_text(question)
        stream = self._generator.generate_stream(normalized_question, chunks)
        return StreamedRAGAnswer(stream=stream, sources=chunks)


# ---------------------------------------------------------------------------
# Factory helper
# ---------------------------------------------------------------------------

def build_chunker(
    max_chunk_tokens: int,
    token_estimator: Callable[[str], int],
) -> BaseChunker:
    """Instantiate the correct chunker based on ``chunking.strategy`` in settings.yaml.

    Switching between chunkers requires only a YAML change — no Python edits:

    .. code-block:: yaml

        chunking:
          strategy: "adaptive"      # ← Post-Order DFS (new)
          # strategy: "hierarchical"  # ← Pre-Order DFS (legacy)
          # strategy: "fixed"         # ← naive fixed-size baseline (RQ1 ablation only)

    Args:
        max_chunk_tokens: Hard token ceiling per chunk.  In the full pipeline
            this should be ``tokenizer.model_max_length - 2`` so the ceiling
            tracks the active embedding model automatically.
        token_estimator: Callable ``(text: str) -> int`` used for token
            counting inside the chunker.  Pass ``tokenizer.count_tokens``.

    Returns:
        A ``BaseChunker`` instance configured from settings.yaml.
    """
    cfg      = load_config()
    strategy = cfg.get("chunking", {}).get("strategy", "hierarchical")

    if strategy == "adaptive":
        from modules.chunking.adaptive_hierarchical_chunker import (
            AdaptiveHierarchicalChunker,
        )
        return AdaptiveHierarchicalChunker(
            max_chunk_tokens=max_chunk_tokens,
            token_estimator=token_estimator,
        )

    if strategy == "adaptive_no_l1":
        from modules.chunking.adaptive_hierarchical_chunker import AdaptiveNoL1Chunker
        return AdaptiveNoL1Chunker(
            max_chunk_tokens=max_chunk_tokens,
            token_estimator=token_estimator,
        )

    if strategy == "adaptive_no_l2":
        from modules.chunking.adaptive_hierarchical_chunker import AdaptiveNoL2Chunker
        return AdaptiveNoL2Chunker(
            max_chunk_tokens=max_chunk_tokens,
            token_estimator=token_estimator,
        )

    if strategy == "adaptive_no_l3":
        from modules.chunking.adaptive_hierarchical_chunker import AdaptiveNoL3Chunker
        return AdaptiveNoL3Chunker(
            max_chunk_tokens=max_chunk_tokens,
            token_estimator=token_estimator,
        )

    if strategy == "adaptive_no_laws":
        from modules.chunking.adaptive_hierarchical_chunker import AdaptiveNoLawsChunker
        return AdaptiveNoLawsChunker(
            max_chunk_tokens=max_chunk_tokens,
            token_estimator=token_estimator,
        )

    if strategy == "recursive":
        from modules.chunking.recursive_chunker import RecursiveChunker
        chunk_cfg = cfg.get("chunking", {})
        return RecursiveChunker(
            max_chunk_tokens=max_chunk_tokens,
            overlap_tokens=int(chunk_cfg.get("overlap_tokens", 64)),
            token_estimator=token_estimator,
        )

    if strategy in ("header", "header_with_breadcrumb"):
        from modules.chunking.header_chunker import HeaderChunker
        chunk_cfg = cfg.get("chunking", {})
        return HeaderChunker(
            max_chunk_tokens=max_chunk_tokens,
            overlap_tokens=int(chunk_cfg.get("overlap_tokens", 64)),
            with_breadcrumb=True,
            token_estimator=token_estimator,
        )

    if strategy == "header_without_breadcrumb":
        from modules.chunking.header_chunker import HeaderChunker
        chunk_cfg = cfg.get("chunking", {})
        return HeaderChunker(
            max_chunk_tokens=max_chunk_tokens,
            overlap_tokens=int(chunk_cfg.get("overlap_tokens", 64)),
            with_breadcrumb=False,
            token_estimator=token_estimator,
        )

    if strategy == "fixed":
        # Naive, structure-blind fixed-size baseline — used only for the RQ1
        # ablation (evaluation/sweep.py), never as a live serving strategy.
        from modules.chunking.fixed_size_chunker import FixedSizeChunker

        chunk_cfg = cfg.get("chunking", {})
        return FixedSizeChunker(
            max_chunk_tokens=max_chunk_tokens,
            overlap_tokens=int(chunk_cfg.get("overlap_tokens", 64)),
            token_estimator=token_estimator,
        )

    # Default: legacy pre-order DFS chunker.
    from modules.chunking.hierarchical_chunker import HierarchicalChunker

    chunk_cfg = cfg.get("chunking", {})
    return HierarchicalChunker(
        max_chunk_tokens=max_chunk_tokens,
        overlap_tokens=int(chunk_cfg.get("overlap_tokens", 64)),
        min_chunk_tokens=int(chunk_cfg.get("min_chunk_tokens", 32)),
        token_estimator=token_estimator,
    )


def build_generator(
    token_counter: Optional[Callable[[str], int]] = None,
) -> Optional[BaseGenerator]:
    """Instantiate the configured generator backend, or ``None`` if disabled.

    Switching backends is a single ``settings.yaml`` line:

    .. code-block:: yaml

        generation:
          backend: "api"      # ← OpenAI-compatible streaming (default)
          # backend: "local"  # ← Local HuggingFace (next sprint)
          # backend: null     # ← search-only mode

    Args:
        token_counter: Optional token-cost callable used by the generator
            for atomic chunk dropping.  Inject ``tokenizer.count_tokens``
            for accuracy aligned with the embedding model; omit for the
            ``len // 4`` fallback.

    Returns:
        A ``BaseGenerator`` instance, or ``None`` when ``generation.backend``
        is null/missing.  ``None`` is a valid value that disables
        :meth:`RAGOrchestrator.ask` while leaving :meth:`search` intact.
    """
    cfg     = load_config()
    backend = get_nested(cfg, "generation", "backend", default=None)

    if backend in (None, "", "null", "none"):
        return None

    if backend == "api":
        from modules.generation.api_generator import APIGenerator
        return APIGenerator(token_counter=token_counter)

    if backend == "local":
        from modules.generation.local_hf_generator import LocalHuggingFaceGenerator
        return LocalHuggingFaceGenerator(token_counter=token_counter)

    raise ValueError(
        f"Unknown generation.backend: {backend!r}. "
        "Expected one of: 'api', 'local', null."
    )
