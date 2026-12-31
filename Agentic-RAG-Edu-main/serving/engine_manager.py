"""EngineManager — owns the live RAGOrchestrator and switches models safely.

Responsibilities:
    * Build the full retrieval stack (ingestion + chunker + embedder + Chroma
      store + hybrid retriever + reranker) for a given settings dict.
    * Serve `search` by mapping the engine's `Chunk` objects into the web app's
      source-card shape.
    * Apply settings changes the way the architecture demands:
        - embedding model change  → rebuild into THAT model's own Chroma
          collection (re-index if empty); vectors of different models are not
          comparable, so each gets an isolated collection.
        - reranker / weights / top_k change → cheap in-place swap, NO re-index.
    * Never crash on a bad switch: a rebuild is *construct-then-swap*, so if the
      new model fails to load the previous engine stays live and the error is
      reported. VRAM of the old engine is freed only after a successful swap.

Thread-safety: a single re-entrant lock serialises rebuilds against searches —
adequate for the demo's low concurrency and enough to keep a search from
observing a half-built engine.
"""

from __future__ import annotations

import gc
import logging
import math
import os
import re
import shutil
import stat
import threading
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from serving.registry import EMBEDDERS, RERANKERS, EmbedderSpec, RerankerSpec
from utils.rwlock import ReadWriteLock

logger = logging.getLogger("rag_service.engine")

#: Metadata key the reranker writes its raw score under.
#: Must match ``CrossEncoderReranker.SCORE_KEY``.
_RERANK_SCORE_KEY = "rerank_score"

#: Settings that change how documents are split → existing vectors become stale,
#: so a change to any of these rebuilds the chunker AND implies a re-index.
_CHUNK_KEYS = (
    "chunking_strategy", "chunking_mode",
    "max_chunk_tokens", "min_chunk_tokens", "overlap_tokens",
)


def _empty_cuda_cache() -> None:
    """Best-effort VRAM release (no-op off-GPU)."""
    try:
        import torch
        torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001 — best effort
        pass


def _ensure_writable(path: Path) -> None:
    """Best-effort: re-add the write bit across a directory tree.

    Kaggle restores a persisted ``/kaggle/working`` from a previous session with
    read-only (444) permissions. ChromaDB's SQLite then raises
    "attempt to write a readonly database" on every index/delete even though the
    filesystem itself is writable. Re-adding the write bit fixes it without
    wiping the index.
    """
    if not path.exists():
        return
    for p in [path, *path.rglob("*")]:
        try:
            p.chmod(p.stat().st_mode | stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
        except OSError:
            pass


class EngineManager:
    """Holds and rebuilds the active retrieval engine behind a lock."""

    def __init__(
        self,
        *,
        docs_dir: Optional[str],
        work_dir: str,
        device: str = "cuda",
        batch_size: int = 32,
        default_settings: Dict[str, Any],
        seed_index: bool = True,
        phase3_chunks_path: Optional[str] = None,
    ) -> None:
        # D1: searches are read-only; only index/settings mutations are
        # exclusive.  RAG_MAX_CONCURRENT_SEARCHES bounds GPU pressure.
        self._lock = ReadWriteLock(
            max_readers=int(os.environ.get("RAG_MAX_CONCURRENT_SEARCHES", "4"))
        )
        # Fresh id per process — lets the web app detect a Kaggle restart (the
        # engine's in-memory settings reset to defaults on restart) and re-push
        # its persisted settings so the student chat always reflects the panel.
        self._boot_id = uuid.uuid4().hex
        self._device = device
        self._batch = batch_size
        # When False, the seed corpus (docs_dir) is NOT auto-indexed on startup —
        # the collection starts empty and is populated only by admin uploads
        # (the live-demo flow). docs_dir is still used for doc-name mapping and
        # the explicit POST /index rebuild.
        self._seed_index = seed_index
        # Build id for the frozen Phase-3 corpus (env-configurable for the v3
        # table build; defaults to the historical phase3-v1).
        self._build_id = os.environ.get("RAG_BUILD_ID", "phase3-v1")
        self._phase3_chunks_path = Path(phase3_chunks_path) if phase3_chunks_path else None
        self._docs_dir = Path(docs_dir) if docs_dir else None
        self._work_dir = Path(work_dir)
        self._work_dir.mkdir(parents=True, exist_ok=True)
        # The staged-uploads dir is obsolete (documents are indexed straight from
        # memory now); drop any leftover from older runs so it never accumulates.
        shutil.rmtree(self._work_dir / "uploads", ignore_errors=True)

        # Active engine refs (populated by build()).
        self._settings: Dict[str, Any] = dict(default_settings)
        self._orch: Any = None
        self._embedder: Any = None
        self._store: Any = None
        self._retriever: Any = None
        self._reranker: Any = None
        self._reranker_score_type: str = "prob"   # set on each (re)build
        self._doc_names: Dict[str, str] = {}

        # Caches keyed by HF id so repeated switches don't reload from scratch.
        self._reranker_cache: Dict[str, Any] = {}
        self._tokenizer_cache: Dict[str, Any] = {}

        self.build(self._settings, reindex_if_empty=True)

    # ------------------------------------------------------------------
    # Small helpers
    # ------------------------------------------------------------------

    def collection_for(self, embedding_model: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "_", (embedding_model or "").lower()).strip("_")
        return f"persian_rag__{slug}"

    def _bm25_path(self, embedding_model: str) -> str:
        return str(self._work_dir / f"bm25__{self.collection_for(embedding_model)}.pkl")

    def _cand_pool(self, settings: Dict[str, Any]) -> int:
        """Per-engine PULL depth for dense/sparse before fusion.

        Kept generous (a healthy floor + a multiple of the admin's
        ``retrieval_top_k``) so RRF fuses deep lists. This is the *pull* depth,
        NOT the pool handed to the reranker — that final pool is exactly
        ``retrieval_top_k`` and is applied as the fused cut in :meth:`search`.
        """
        return max(40, int(settings.get("retrieval_top_k", 8)) * 4)

    def _get_tokenizer(self, model_name: str, trust_remote_code: bool) -> Any:
        if model_name not in self._tokenizer_cache:
            from transformers import AutoTokenizer
            self._tokenizer_cache[model_name] = AutoTokenizer.from_pretrained(
                model_name, trust_remote_code=trust_remote_code,
            )
        return self._tokenizer_cache[model_name]

    def _token_counter(self, model_name: str, trust_remote_code: bool) -> Callable[[str], int]:
        tok = self._get_tokenizer(model_name, trust_remote_code)

        def count_tokens(text: str) -> int:
            if not text:
                return 0
            return len(tok.encode(text, add_special_tokens=False))

        return count_tokens

    def _max_chunk_tokens(self, settings: Dict[str, Any], spec: EmbedderSpec) -> int:
        """Respect the admin's cap but never exceed the model's context − 2."""
        tok = self._get_tokenizer(spec.model_name, spec.trust_remote_code)
        raw = tok.model_max_length
        model_cap = (raw if raw and raw <= 100_000 else 512) - 2
        requested = int(settings.get("max_chunk_tokens", 512))
        return max(64, min(requested, model_cap))

    def _build_chunker(
        self, settings: Dict[str, Any], max_tokens: int,
        count_tokens: Callable[[str], int],
    ) -> Any:
        """Build the chunker from the web-app settings (mode / max / min / overlap).

        These take precedence over config/settings.yaml so the admin panel
        actually drives chunking.
        """
        mode = settings.get("chunking_mode", "auto")
        strategy = settings.get("chunking_strategy", "adaptive")

        if strategy == "hierarchical":
            # Legacy chunker has no auto mode → resolve min/overlap here.
            if mode == "manual":
                min_tok = int(settings.get("min_chunk_tokens") or 384)
                overlap = int(settings.get("overlap_tokens") or 64)
            else:
                min_tok = min(int(max_tokens * 0.75), 400)
                overlap = min(int(max_tokens * 0.12), 64)
            from modules.chunking.hierarchical_chunker import HierarchicalChunker
            return HierarchicalChunker(
                max_chunk_tokens=max_tokens, overlap_tokens=overlap,
                min_chunk_tokens=min_tok, token_estimator=count_tokens,
            )

        # default / "adaptive" / "semantic"(not yet) → adaptive. Pass the panel's
        # choices as an override; the chunker does the auto vs manual maths.
        override = {
            "max_chunk_tokens": max_tokens,
            "mode": mode,
            "min_chunk_tokens": settings.get("min_chunk_tokens"),
            "overlap_tokens": settings.get("overlap_tokens"),
        }
        from modules.chunking.adaptive_hierarchical_chunker import (
            AdaptiveHierarchicalChunker,
        )
        return AdaptiveHierarchicalChunker(
            max_chunk_tokens=max_tokens, token_estimator=count_tokens,
            config_override=override,
        )

    def _score_type_for(self, settings: Dict[str, Any]) -> str:
        """Output scale of the active reranker (from the registry), 'prob' default."""
        if not settings.get("rerank_enabled", True):
            return "prob"
        spec = RERANKERS.get(settings.get("reranker_model"))
        return spec.score_type if spec else "prob"

    def _get_reranker(self, spec: Optional[RerankerSpec]) -> Any:
        """Built reranker (cached). Returns None if disabled or load fails."""
        if spec is None:
            return None
        if spec.model_name not in self._reranker_cache:
            try:
                logger.info("Loading reranker %s ...", spec.model_name)
                self._reranker_cache[spec.model_name] = spec.build(self._device)
            except Exception as exc:  # noqa: BLE001 — a bad model must not crash search
                logger.warning("Reranker %s failed to load — disabling rerank. err=%s",
                               spec.model_name, exc)
                self._reranker_cache[spec.model_name] = None
        return self._reranker_cache[spec.model_name]

    def _list_docs(self) -> List[Path]:
        if not self._docs_dir or not self._docs_dir.exists():
            return []
        docs = sorted(self._docs_dir.glob("*.md")) or sorted(self._docs_dir.rglob("*.md"))
        return docs

    def _build_doc_names(self, docs: List[Path]) -> Dict[str, str]:
        """Map content-hash doc_id → original filename for source cards."""
        from modules.ingestion.markdown_parser import PersianMarkdownParser
        parser = PersianMarkdownParser()
        names: Dict[str, str] = {}
        for path in docs:
            try:
                doc = parser.parse(path.read_text(encoding="utf-8"))
                title = str((doc.metadata or {}).get("regulation_title") or "").strip()
                names[doc.doc_id] = title or path.name
            except Exception as exc:  # noqa: BLE001 — naming is best-effort
                logger.debug("doc-name map: skipped %s (%s)", path.name, exc)
        return names

    # ------------------------------------------------------------------
    # Build (construct-then-swap)
    # ------------------------------------------------------------------

    def build(self, settings: Dict[str, Any], *, reindex_if_empty: bool = True) -> None:
        """Construct a fresh engine for ``settings`` and swap it in atomically.

        On any failure the previously active engine is left untouched.
        """
        emb_model = settings.get("embedding_model")
        espec = EMBEDDERS.get(emb_model)
        if espec is None:
            raise ValueError(f"unknown embedding model: {emb_model!r}")

        from modules.ingestion.ingestion_pipeline import IngestionPipeline
        from modules.vector_store.chroma_store import ChromaDBStore
        from modules.retrieval.hybrid_retriever import HybridRetriever
        from pipeline.rag_orchestrator import RAGOrchestrator

        count_tokens = self._token_counter(espec.model_name, espec.trust_remote_code)
        max_tokens = self._max_chunk_tokens(settings, espec)
        chunker = self._build_chunker(settings, max_tokens, count_tokens)
        embedder = espec.build(self._device, self._batch)

        # Heal read-only files a restored Kaggle session may have left behind,
        # BEFORE ChromaDB opens its SQLite connection.
        _ensure_writable(self._work_dir)

        collection = self.collection_for(emb_model)
        store = ChromaDBStore(
            collection_name=collection,
            persist_directory=str(self._work_dir / "chroma_db"),
            recreate_if_exists=False,          # reuse a model's index across restarts
            model_name=espec.model_name,
            token_estimator=count_tokens,
        )

        cand_pool = self._cand_pool(settings)
        retriever = HybridRetriever(
            embedder=embedder, vector_store=store,
            dense_weight=float(settings.get("dense_weight", 0.5)),
            sparse_weight=float(settings.get("sparse_weight", 0.5)),
            top_k_dense=cand_pool, top_k_sparse=cand_pool,
            rrf_k=int(settings.get("rrf_k", 60)),
            bm25_index_path=self._bm25_path(emb_model),
        )

        reranker = None
        if settings.get("rerank_enabled", True):
            reranker = self._get_reranker(RERANKERS.get(settings.get("reranker_model")))

        orch = RAGOrchestrator(
            ingestion_pipeline=IngestionPipeline(token_estimator=count_tokens),
            chunker=chunker, embedder=embedder, vector_store=store,
            retriever=retriever, reranker=reranker,
        )

        # Index this model's collection if it's empty (first time for this model).
        docs = self._list_docs()
        doc_names = self._build_doc_names(docs) if docs else {}
        if reindex_if_empty and store.count() == 0:
            if self._phase3_chunks_path and self._phase3_chunks_path.exists():
                # Phase-3 corpus takes precedence over the legacy docs_dir seed:
                # chunk ids/article/page metadata must survive every restart.
                from serving.phase3_indexer import Phase3Indexer

                logger.info(
                    "Collection %s empty — seeding Phase-3 chunks from %s ...",
                    collection, self._phase3_chunks_path,
                )
                indexer = Phase3Indexer(
                    store, retriever, embedder,
                    batch_size=self._batch,
                    normalize_text=orch._ingestion.normalize_text,
                )
                records = indexer.load_records(self._phase3_chunks_path)
                result = indexer.index_records(
                    records, build_id=self._build_id, replace_all=False,
                )
                logger.info(
                    "Phase-3 seed complete: %s chunks=%s bm25=%s",
                    collection, result.get("indexed_chunks"), result.get("bm25_count"),
                )
            elif self._seed_index and docs:
                logger.info("Collection %s empty — indexing %d seed documents with %s ...",
                            collection, len(docs), espec.model_name)
                orch.index_batch([str(p) for p in docs])
                logger.info("Indexed %d chunks into %s.", store.count(), collection)
            else:
                logger.info("Collection %s empty and seed indexing disabled — "
                            "waiting for admin uploads.", collection)

        # ── Atomic swap: only now do we touch the live refs ────────────────
        old_refs = (self._orch, self._embedder, self._store, self._retriever)
        self._orch = orch
        self._embedder = embedder
        self._store = store
        self._retriever = retriever
        self._reranker = reranker
        self._reranker_score_type = self._score_type_for(settings)
        self._doc_names = doc_names
        self._settings = dict(settings)

        # Free the previous engine's embedder/store now that nothing points to it.
        # (Rerankers live in the cache and are intentionally kept warm.)
        del old_refs
        gc.collect()
        _empty_cuda_cache()

    def _apply_light(self, settings: Dict[str, Any]) -> None:
        """Apply a no-re-index change: reranker swap, weights, top_k."""
        # Reranker on/off/swap
        reranker = None
        if settings.get("rerank_enabled", True):
            reranker = self._get_reranker(RERANKERS.get(settings.get("reranker_model")))
        self._reranker = reranker
        self._reranker_score_type = self._score_type_for(settings)
        self._orch._reranker = reranker  # noqa: SLF001 — same codebase, intentional

        # RRF weights (mutating the live retriever avoids a rebuild)
        self._retriever._dense_weight = float(settings.get("dense_weight", 0.5))   # noqa: SLF001
        self._retriever._sparse_weight = float(settings.get("sparse_weight", 0.5))  # noqa: SLF001

        # retrieval_top_k drives the per-engine pull depth — keep it live so a
        # bigger Top-K actually deepens the candidate pool without a rebuild.
        pull = self._cand_pool(settings)
        self._retriever._top_k_dense = pull    # noqa: SLF001
        self._retriever._top_k_sparse = pull   # noqa: SLF001

        self._settings = dict(settings)

    def _rebuild_chunker(self, settings: Dict[str, Any]) -> None:
        """Rebuild the live orchestrator's chunker from the chunking settings.

        Chunking only affects INDEX time, so swapping the chunker in place is
        enough for new uploads / a subsequent re-index to honour the change;
        already-stored vectors keep their old segmentation until re-indexed.
        """
        espec = EMBEDDERS[settings["embedding_model"]]
        count_tokens = self._token_counter(espec.model_name, espec.trust_remote_code)
        max_tokens = self._max_chunk_tokens(settings, espec)
        self._orch._chunker = self._build_chunker(settings, max_tokens, count_tokens)  # noqa: SLF001
        logger.info("Chunker rebuilt from settings (mode=%s strategy=%s max=%d).",
                    settings.get("chunking_mode"), settings.get("chunking_strategy"),
                    max_tokens)

    # ------------------------------------------------------------------
    # Public API used by the FastAPI routes
    # ------------------------------------------------------------------

    def update_settings(self, new: Dict[str, Any]) -> Dict[str, Any]:
        """Merge + apply settings. Returns {settings, requires_reindex, collection}."""
        with self._lock.write():
            prev = dict(self._settings)
            merged = dict(prev)
            merged.update({k: v for k, v in (new or {}).items() if v is not None})
            emb_changed = merged.get("embedding_model") != prev.get("embedding_model")
            chunk_changed = any(merged.get(k) != prev.get(k) for k in _CHUNK_KEYS)

            try:
                if emb_changed:
                    # build() reconstructs the chunker from `merged` already.
                    self.build(merged, reindex_if_empty=True)
                else:
                    self._apply_light(merged)
                    # Chunking changed but the model didn't → swap the chunker in
                    # place so new uploads / re-index use the new segmentation.
                    if chunk_changed:
                        self._rebuild_chunker(merged)
            except Exception:
                logger.exception("Settings rebuild failed — keeping previous engine.")
                self._settings = prev  # ensure state reflects the still-live engine
                raise

            return {
                # A chunking change leaves stored vectors stale, so it requires a
                # re-index just like an embedding-model switch does.
                "settings": dict(self._settings),
                "requires_reindex": emb_changed or chunk_changed,
                "collection": self.collection_for(self._settings["embedding_model"]),
            }

    def reset_settings(self, defaults: Dict[str, Any]) -> Dict[str, Any]:
        return self.update_settings(dict(defaults))

    def get_settings(self) -> Dict[str, Any]:
        with self._lock.read():
            return dict(self._settings)

    def _display_score(self, raw: float) -> float:
        """Map a raw reranker score into the [0, 1] the source-card bar expects.

        ``prob`` models (safora / bge) are already calibrated probabilities →
        clamp; ``logit`` models (ms-marco minilm) → sigmoid.
        """
        if self._reranker_score_type == "logit":
            return round(1.0 / (1.0 + math.exp(-raw)), 3)
        return round(min(1.0, max(0.0, raw)), 3)

    def _to_source(
        self, chunk: Any, rank: int, *, reranked: Optional[bool] = None
    ) -> Dict[str, Any]:
        meta = getattr(chunk, "metadata", None) or {}
        raw = meta.get(_RERANK_SCORE_KEY)
        if reranked is None:
            reranked = self._reranker is not None
        if reranked and raw is not None:
            # Real cross-encoder relevance score, normalised per the model's scale.
            score = self._display_score(float(raw))
        else:
            # No reranker (or score missing): fall back to a rank-derived value.
            # The ordering is still the real hybrid/retrieval ranking.
            score = round(max(0.05, 1.0 - 0.06 * rank), 3)
        # Send the FULL chunk body (the actual cited passage). Chunks are bounded
        # by max_chunk_tokens, so this is small; the UI shows a preview and lets
        # the reader expand. The 4000-char ceiling is just a pathological guard.
        text = (getattr(chunk, "text", "") or "")[:4000]
        title = str(meta.get("regulation_title") or "").strip()
        year = int(meta.get("regulation_year") or 0)
        doc_name = title or self._doc_names.get(chunk.doc_id, chunk.doc_id)
        return {
            "doc_name": doc_name,
            "excerpt": text,
            "node_path": getattr(chunk, "hierarchy_path", "") or "",
            "score": score,
            "retriever": "rerank" if reranked else "hybrid",
            # Stable identity for client-side dedup across dual-retrieval lists.
            "chunk_id": getattr(chunk, "chunk_id", None),
            "doc_id": getattr(chunk, "doc_id", None),
            # Regulation identity/validity metadata (front-matter).
            "regulation_title": title or None,
            "regulation_key": str(meta.get("regulation_key") or "").strip() or None,
            "regulation_year": year or None,
            "approval_date": str(meta.get("approval_date") or "").strip() or None,
            "amendment_date": str(meta.get("amendment_date") or "").strip() or None,
            "issued_by": str(meta.get("issued_by") or "").strip() or None,
            "is_current": bool(meta.get("is_current", True)),
            # Phase-3 knowledge-base metadata (None/0 when absent on an older
            # engine build, so the frontend can keep its optional rendering).
            "image_url": str(meta.get("image_url") or "").strip() or None,
            "page": int(meta.get("page") or 0) or None,
            "article_no": int(meta.get("article_no") or 0) or None,
            "note_no": int(meta.get("note_no") or 0) or None,
            "chunk_kind": str(meta.get("chunk_kind") or "").strip() or None,
            "topic": str(meta.get("topic") or "").strip() or None,
            "doc_type": str(meta.get("doc_type") or "").strip() or None,
            "status": str(meta.get("status") or "").strip() or None,
            "effective_date": str(meta.get("effective_date") or "").strip() or None,
            "valid_until": str(meta.get("valid_until") or "").strip() or None,
            "parent_doc_id": str(meta.get("parent_doc_id") or "").strip() or None,
            "superseded_by": str(meta.get("superseded_by") or "").strip() or None,
            "calendar": str(meta.get("calendar") or "jalali"),
            "degree": list(meta.get("degree") or []),
            "year_label": str(meta.get("year_label") or "").strip() or None,
            # Node-coverage manifest (decoded by ChromaDBStore) — lets the
            # client-side no-regression harness score retrieval at NODE level
            # against resolved_gold without engine-side eval runs.
            "covered_node_ids": list(meta.get("covered_node_ids") or []),
        }

    def search(
        self,
        question: str,
        top_k: Optional[int] = None,
        agent_mode: str = "rag",
        filters: Optional[Dict[str, Any]] = None,
        rerank: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Retrieve ranked sources. Returns {sources, agent_steps}.

        Two-knob contract — matches the web-app sliders exactly:
            retrieval_top_k → size of the candidate pool the reranker sees
            rerank_top_k    → how many the reranker keeps (the final result)
        When reranking is off, ``retrieval_top_k`` is the final count directly.
        The pool is passed explicitly so the orchestrator's internal ×N
        multiplier does not double-count the admin's Top-K.

        ``rerank=None`` (default) follows the admin setting. ``rerank=False``
        skips the engine-side cross-encoder for THIS call so the agentic client
        can run one batched ``/rerank`` over both retrieval arms instead of two
        per-arm passes (D1). The returned pool is then ``top_k``/``retrieval_k``
        hybrid candidates, which is exactly what the client re-ranks.
        """
        with self._lock.read():
            configured = bool(self._settings.get("rerank_enabled", True))
            rerank_on = configured if rerank is None else bool(rerank)
            rerank_on = rerank_on and self._reranker is not None
            retrieval_k = max(1, int(self._settings.get("retrieval_top_k", 8)))
            if rerank_on:
                final_k = top_k or max(1, int(self._settings.get("rerank_top_k", 5)))
            else:
                final_k = top_k or retrieval_k
            final_k = max(1, final_k)
            # Reranker chooses `final_k` out of a pool of `retrieval_k` (never
            # fewer than the final count).
            pool = max(retrieval_k, final_k) if rerank_on else final_k
            chunks = self._orch.search(
                question, top_k=final_k, retrieve_k=pool, filters=filters,
                rerank=rerank_on,
            )
            sources = [
                self._to_source(c, i, reranked=rerank_on)
                for i, c in enumerate(chunks)
            ]
        return {
            "sources": sources,
            "agent_steps": None,
            "boot_id": self._boot_id,
            "filters_applied": filters,
            "filter_fallback": False,
            "reranked": rerank_on,
        }

    def rerank(self, queries: List[str], passages: List[str]) -> Dict[str, Any]:
        """Cross-score every (query, passage) pair with the ACTIVE reranker.

        Serves the web app's agentic dual retrieval (anchored cross-reranking):
        the client sends the deduped candidate texts plus BOTH query forms (raw
        and condensed) in ONE batched call and receives the full score matrix.
        Scores are normalised to [0, 1] via the model's display transform
        (sigmoid for logit models, clamp for prob models) so they are directly
        comparable and UI-ready.

        Returns ``{"scores": [[...per-passage...] per query], "model": name}``.
        Raises ``ValueError`` when reranking is disabled (client falls back to
        rank fusion — this must be VISIBLE, so it is logged loudly here too).
        """
        with self._lock.read():
            if self._reranker is None:
                logger.warning(
                    "POST /rerank requested but NO reranker is active "
                    "(rerank_enabled=off?) — client will fall back to rank fusion."
                )
                raise ValueError("no active reranker (rerank_enabled is off)")
            matrix: List[List[float]] = []
            for q in queries or []:
                raw_scores = self._reranker.score_texts(q, passages or [])
                if not raw_scores:
                    logger.warning(
                        "Reranker scoring failed for a /rerank query — "
                        "client will fall back to rank fusion."
                    )
                    raise ValueError("reranker scoring failed")
                matrix.append([self._display_score(s) for s in raw_scores])
            return {
                "scores": matrix,
                "model": self._settings.get("reranker_model"),
                "backend": getattr(self._reranker, "backend", "torch"),
                "boot_id": self._boot_id,
            }

    def reindex(self) -> Dict[str, Any]:
        """Force a fresh index of the current embedding model's collection.

        Phase-3 safety: when a frozen chunk corpus is configured, this route
        rebuilds *that* corpus (never the legacy ``docs_dir``).  If a Phase-3
        collection exists but no chunk file is configured, the route refuses
        instead of silently destroying 1,861 chunks with a re-chunked seed.
        """
        with self._lock.write():
            emb_model = self._settings["embedding_model"]

            if self._phase3_chunks_path and self._phase3_chunks_path.exists():
                from serving.phase3_indexer import Phase3Indexer

                logger.info("Reindexing Phase-3 corpus from %s", self._phase3_chunks_path)
                self._store.reset()
                self._retriever.rebuild([])
                indexer = Phase3Indexer(
                    self._store, self._retriever, self._embedder,
                    batch_size=self._batch,
                    normalize_text=self._orch._ingestion.normalize_text,
                )
                records = indexer.load_records(self._phase3_chunks_path)
                result = indexer.index_records(
                    records, build_id=self._build_id, replace_all=False,
                )
                return {
                    "indexed_chunks": result["indexed_chunks"],
                    "documents": len({r.get("doc_id") for r in records}),
                    "collection": self.collection_for(emb_model),
                    "build_id": result.get("build_id"),
                }

            phase3_existing = self._store.count_filtered({"corpus": "phase3"})
            if phase3_existing:
                raise RuntimeError(
                    "Phase-3 corpus is present but RAG_PHASE3_CHUNKS is not set; "
                    "refusing to rebuild from the legacy docs_dir. Configure the "
                    "frozen chunks.jsonl path or use POST /chunks with replace_all."
                )

            from modules.vector_store.chroma_store import ChromaDBStore
            docs = self._list_docs()
            if not docs:
                return {"indexed_chunks": self._store.count(), "documents": 0,
                        "note": "no documents found in docs_dir"}
            # Drop + rebuild this model's collection, then re-index.
            espec = EMBEDDERS[emb_model]
            count_tokens = self._token_counter(espec.model_name, espec.trust_remote_code)
            self._store = ChromaDBStore(
                collection_name=self.collection_for(emb_model),
                persist_directory=str(self._work_dir / "chroma_db"),
                recreate_if_exists=True, model_name=espec.model_name,
                token_estimator=count_tokens,
            )
            # Rewire orchestrator + retriever to the fresh store, then index.
            self._retriever._vector_store = self._store          # noqa: SLF001
            self._orch._store = self._store                      # noqa: SLF001
            # Clear stale BM25 so add_chunks repopulates cleanly.
            bm25 = Path(self._bm25_path(emb_model))
            if bm25.exists():
                bm25.unlink()
            self._retriever._bm25 = None                          # noqa: SLF001
            self._retriever._bm25_corpus = []                     # noqa: SLF001
            self._retriever._bm25_chunks = []                     # noqa: SLF001
            self._retriever._indexed_doc_ids = set()              # noqa: SLF001
            self._doc_names = self._build_doc_names(docs)
            self._orch.index_batch([str(p) for p in docs])
            return {"indexed_chunks": self._store.count(), "documents": len(docs),
                    "collection": self.collection_for(emb_model)}

    def index_chunks(
        self,
        records: List[Dict[str, Any]],
        *,
        build_id: str = "phase3-v1",
        replace_all: bool = True,
        finalize: bool = True,
    ) -> Dict[str, Any]:
        """Index pre-chunked Phase-3 records through the active embedder.

        This is the serving-layer entry point behind ``POST /chunks``.  It is
        idempotent by ``chunk_id`` and rebuilds BM25 from exactly the stored
        rows, so repeating a build never duplicates records.
        """
        with self._lock.write():
            from serving.phase3_indexer import Phase3Indexer

            if not records:
                raise ValueError("empty chunk batch")
            indexer = Phase3Indexer(
                self._store, self._retriever, self._embedder,
                batch_size=self._batch,
                normalize_text=self._orch._ingestion.normalize_text,
            )
            if finalize:
                result = indexer.index_records(
                    records, build_id=build_id, replace_all=replace_all,
                )
            else:
                indexed = indexer.upsert_batch(
                    records, build_id=build_id, replace_all=replace_all,
                )
                result = {
                    "build_id": build_id,
                    "upserted_chunks": indexed,
                    "indexed_chunks": self._store.count_filtered(
                        {"build_id": build_id}
                    ),
                    "chroma_count": self._store.count(),
                    "bm25_count": len(
                        getattr(self._retriever, "_bm25_chunks", []) or []
                    ),
                }
            return {
                **result,
                "embedding_model": self._settings.get("embedding_model"),
                "collection": self.collection_for(
                    self._settings.get("embedding_model", "")
                ),
            }

    def chunks_status(self, build_id: Optional[str] = None) -> Dict[str, Any]:
        """Report Chroma/BM25 counts and the active Phase-3 build id."""
        with self._lock.read():
            # ChromaDB accepts only one top-level `where` key, so the build
            # filter has to be an explicit `$and`.  Passing a 2-key dict raised
            # ValueError, which the old `except: pass` turned into a silent
            # `phase3_count=0` even for a healthy index.
            phase3_filter: Dict[str, Any] = {"corpus": "phase3"}
            if build_id:
                phase3_filter = {
                    "$and": [{"corpus": "phase3"}, {"build_id": build_id}]
                }
            phase3_count = 0
            corpus_count = 0
            try:
                phase3_count = self._store.count_filtered(phase3_filter)
                corpus_count = self._store.count_filtered({"corpus": "phase3"})
            except Exception as exc:  # noqa: BLE001 — status must never crash health
                logger.warning("chunks_status count failed: %s", exc)
            return {
                "embedding_model": self._settings.get("embedding_model"),
                "collection": self.collection_for(
                    self._settings.get("embedding_model", "")
                ),
                "chroma_count": self._store.count(),
                "phase3_count": phase3_count,
                "corpus_count": corpus_count,
                "bm25_count": len(getattr(self._retriever, "_bm25_chunks", []) or []),
                "build_id": build_id,
                "boot_id": self._boot_id,
            }

    # ------------------------------------------------------------------
    # Single-document management (admin uploads from the web app)
    # ------------------------------------------------------------------

    def _remove_doc_everywhere(self, doc_id: str) -> int:
        """Drop a document from both the vector store and the BM25 index."""
        removed = 0
        try:
            removed = self._store.delete_by_doc_id(doc_id)
        except Exception as exc:  # noqa: BLE001 — best-effort, keep going
            logger.warning("vector-store delete failed for doc_id=%s: %s", doc_id, exc)
        try:
            self._retriever.remove_doc(doc_id)            # noqa: SLF001 not needed (public)
        except Exception as exc:  # noqa: BLE001
            logger.warning("BM25 remove failed for doc_id=%s: %s", doc_id, exc)
        return removed

    def add_document(self, name: str, content: str) -> Dict[str, Any]:
        """Index (or re-index) one uploaded markdown document into the active collection.

        The content-hash ``doc_id`` is computed up front and any existing chunks
        for it are dropped first, so re-uploading the same document is a clean
        re-index rather than a duplicate.

        Args:
            name:    Original filename, shown on source cards.
            content: Raw markdown text of the document.

        Returns:
            ``{doc_id, name, indexed_chunks}`` (indexed_chunks = collection total).
        """
        with self._lock.write():
            # A frozen Phase-3 corpus must not be polluted by a re-chunked
            # upload (different ids, missing article/page metadata).  The
            # ingestion wizard is still available before the corpus is built.
            allow_uploads = os.environ.get("RAG_ALLOW_UPLOADS", "0").strip().lower() in (
                "1", "true", "yes", "on",
            )
            if not allow_uploads and self._store.count_filtered({"corpus": "phase3"}) > 0:
                raise RuntimeError(
                    "Phase-3 corpus is frozen; admin uploads are disabled while "
                    "POST /chunks owns the collection. Set RAG_ALLOW_UPLOADS=1 "
                    "to override intentionally."
                )
            from modules.ingestion.markdown_parser import PersianMarkdownParser
            doc_id = PersianMarkdownParser().parse(content).doc_id

            # Idempotent: clear any previous version of this doc first.
            self._remove_doc_everywhere(doc_id)

            # Index straight from memory — no temp file on disk, so nothing to
            # orphan when the document is later deleted.
            self._orch.index_text(content, source=f"upload:{name}")
            self._doc_names[doc_id] = name
            logger.info("Indexed uploaded document name=%s doc_id=%s", name, doc_id)
            return {"doc_id": doc_id, "name": name, "indexed_chunks": self._store.count()}

    def delete_document(self, doc_id: str) -> Dict[str, Any]:
        """Remove one document's chunks from the active collection."""
        with self._lock.write():
            allow_uploads = os.environ.get("RAG_ALLOW_UPLOADS", "0").strip().lower() in (
                "1", "true", "yes", "on",
            )
            if not allow_uploads and self._store.count_filtered(
                {"doc_id": doc_id, "corpus": "phase3"}
            ) > 0:
                raise RuntimeError(
                    "Phase-3 corpus is frozen; deleting individual Phase-3 "
                    "documents is disabled. Set RAG_ALLOW_UPLOADS=1 to override."
                )
            removed = self._remove_doc_everywhere(doc_id)
            self._doc_names.pop(doc_id, None)
            return {"doc_id": doc_id, "removed_chunks": removed,
                    "indexed_chunks": self._store.count()}

    def health(self) -> Dict[str, Any]:
        """Liveness probe — deliberately lock-free (D1).

        Health used to take the same lock as ``search``, so a single 1.2 s
        search starved it and the load test measured a 2 s p99. Chroma counts
        are cheap and thread-safe; a concurrent rebuild only makes them raise,
        which is handled here.
        """
        try:
            count = self._store.count()
            phase3_count = self._store.count_filtered({"corpus": "phase3"})
        except Exception:  # noqa: BLE001
            count = None
            phase3_count = None
        s = self._settings
        return {
            "status": "ok",
            "boot_id": self._boot_id,
            "embedding_model": s.get("embedding_model"),
            "reranker_model": s.get("reranker_model") if self._reranker else None,
            "reranker_backend": (
                getattr(self._reranker, "backend", "torch")
                if self._reranker else None
            ),
            "collection": self.collection_for(s.get("embedding_model", "")),
            "indexed_chunks": count,
            "phase3_chunks": phase3_count,
            "bm25_chunks": len(getattr(self._retriever, "_bm25_chunks", []) or []),
            "device": self._device,
            # Deployment marker: lets the laptop confirm which engine build is
            # actually live after a Kaggle redeploy.
            "code_rev": "2026-12-12-d1",
            "max_concurrent_searches": int(
                os.environ.get("RAG_MAX_CONCURRENT_SEARCHES", "4")
            ),
            "docs_dir": str(self._docs_dir) if self._docs_dir else None,
            "phase3_chunks_path": (
                str(self._phase3_chunks_path) if self._phase3_chunks_path else None
            ),
        }
