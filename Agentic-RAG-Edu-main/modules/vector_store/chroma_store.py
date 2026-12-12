from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import numpy as np
import chromadb

from core.interfaces.base_vector_store import BaseVectorStore
from core.models.document import Chunk
from utils.config_loader import load_config
from utils.logger import get_logger_from_config


class ChromaDBStore(BaseVectorStore):
    """Vector store backed by ChromaDB with automatic disk persistence.

    Parent contract: ``core/interfaces/base_vector_store.py``

    Design decisions
    ~~~~~~~~~~~~~~~~
    * **PersistentClient** — auto-flushes to disk on every write; no manual
      ``persist()`` call is needed.  The ``persist()`` method is kept as a
      no-op for interface compatibility only.
    * **upsert** — all writes are idempotent.  Re-running a pipeline with
      the same chunk IDs updates existing vectors instead of erroring.
    * **recreate_if_exists** — when ``True``, the collection is dropped and
      rebuilt from scratch.  Required when switching embedding models because
      vectors from different model spaces are not comparable.
    * **token_count in metadata** — stored alongside each chunk so the web
      debugger can display accurate BERT-based counts without re-running the
      tokenizer.
    * **export_json** — serialises the collection to a JSON file consumed by
      the React chunk inspector (``Project 1``).

    Metadata schema (per chunk)
    ~~~~~~~~~~~~~~~~~~~~~~~~~~~
    ::

        doc_id          str   — source document identifier
        hierarchy_path  str   — breadcrumb ("Root > Fasl > Maadeh > Band")
        level           int   — depth in the hierarchy tree (0 = root)
        node_id         str   — originating LegalNode id (empty if unknown)
        node_type       str   — e.g. "SECTION", "SUBSECTION"
        part            int   — 1-based part index (overflow splits)
        total_parts     int   — total parts for this node (1 = not split)
        vector_text     str   — breadcrumb + ":\\n" + text (the embedded string)
        token_count     int   — BERT subword count of vector_text
        covered_node_ids   str — JSON-encoded list[str]: every source LegalNode
                                 id whose content is materially present in the
                                 chunk, across all merge forms (single /
                                 horizontal / vertical / combined).  Decoded
                                 back to a Python list on ``search``.
        covered_node_paths str — JSON-encoded list[str]: breadcrumb of each
                                 covered node, aligned index-for-index with
                                 ``covered_node_ids``.

    .. note::
       ChromaDB metadata values must be scalar (str/int/float/bool).  The two
       ``covered_node_*`` fields are list-valued, so they are JSON-encoded on
       write (:meth:`_encode_list_fields`) and JSON-decoded on read
       (:meth:`_decode_list_fields`).  This is the bridge the evaluation
       harness relies on to map a gold node onto the chunk(s) containing it.

    Attributes:
        _collection_name:  ChromaDB collection name.
        _model_name:       Embedding model ID (stored in collection metadata).
        _token_fn:         Callable for computing token counts.
        _client:           ChromaDB persistent client.
        _collection:       Active ChromaDB collection.
    """

    #: Metadata fields whose values are Python lists.  ChromaDB rejects
    #: non-scalar metadata, so these are JSON-encoded on write and decoded on
    #: read.  Single source of truth for both directions — add a field here and
    #: both ``_encode_list_fields`` and ``_decode_list_fields`` pick it up.
    _LIST_FIELDS: tuple[str, ...] = (
        "covered_node_ids",
        "covered_node_paths",
        # Phase 3 knowledge-base fields.  These stay list-valued in the Chunk
        # API and are stored as JSON strings because ChromaDB is scalar-only.
        "degree",
        "keywords",
        "cross_refs",
        "audience",
    )

    #: Phase-3 scalar metadata written by the chunk indexer.  Defaults keep
    #: older chunks (adaptive-ingestion pipeline) readable: a missing field
    #: becomes a neutral scalar instead of raising or disappearing from search.
    _PHASE3_SCALAR_DEFAULTS: dict[str, Any] = {
        "degree_primary": "",
        "degree_all": False,
        "degree_bachelor": False,
        "degree_master": False,
        "degree_doctorate": False,
        "doc_type": "",
        "year": 0,
        "year_label": "",
        "topic": "",
        "status": "current",
        "article_no": 0,
        "note_no": 0,
        "clause_no": 0,
        "page": 0,
        "image_url": "",
        "quality": "",
        "chunk_kind": "",
        "title": "",
        "approval_date": "",
        "amendment_date": "",
        "approving_body": "",
        "content_mode": "text",
        "source_path": "",
        "build_id": "",
        "corpus": "",
        "token_estimate": 0,
        "track": "",
        "effective_date": "",
        "valid_until": "",
        "parent_doc_id": "",
        "superseded_by": "",
        "calendar": "jalali",
        # Phase-7 structural/provenance fields (chunks_v2).  Defaults keep v1
        # collections readable without a re-index.
        "scope": "",
        "article_node_id": "",
        "semantic_unit_id": "",
        "prev_id": "",
        "next_id": "",
        "clause_count": 0,
        "has_corrections": False,
        "correction_count": 0,
        "source_sha256": "",
        "metadata_status": "",
    }

    def __init__(
        self,
        collection_name: str = "persian_rag",
        persist_directory: str = "/kaggle/working/vector_store/chroma_db",
        distance_metric: str = "cosine",
        recreate_if_exists: bool = False,
        model_name: str = "",
        token_estimator: Optional[Callable[[str], int]] = None,
    ) -> None:
        """Initialise the ChromaDB client and obtain/create the collection.

        Args:
            collection_name:    Name of the ChromaDB collection.
            persist_directory:  Directory for ChromaDB data files.  Must be
                                writable — use ``/kaggle/working/`` on Kaggle.
            distance_metric:    ``'cosine'`` (recommended — embeddings are
                                L2-normalised) or ``'l2'``.
            recreate_if_exists: When ``True``, delete the existing collection
                                before creating a fresh one.  Use this when
                                switching embedding models to avoid mixing
                                vectors from different spaces.
            model_name:         HuggingFace model ID embedded in collection
                                metadata and included in ``export_json`` output.
            token_estimator:    ``(text: str) -> int`` callable used to compute
                                ``token_count`` for each chunk at index time.
                                Falls back to ``len(text) // 4`` heuristic when
                                ``None``.
        """
        self._config = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        self._collection_name = collection_name
        self._model_name = model_name
        self._distance_metric = distance_metric
        self._token_fn: Callable[[str], int] = (
            token_estimator if token_estimator is not None
            else lambda text: max(1, len(text) // 4)
        )

        try:
            from chromadb.config import Settings

            self._client = chromadb.PersistentClient(
                path=persist_directory,
                settings=Settings(anonymized_telemetry=False),
            )
        except Exception:  # pragma: no cover — older ChromaDB versions
            self._client = chromadb.PersistentClient(path=persist_directory)

        if recreate_if_exists:
            try:
                self._client.delete_collection(collection_name)
                self._logger.info(
                    "Dropped existing collection '%s' for clean re-index.",
                    collection_name,
                )
            except Exception:
                pass

        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={
                "hnsw:space": distance_metric,
                "model_name": model_name,
            },
        )

        self._logger.info(
            "ChromaDBStore ready. collection=%s  vectors=%d  model=%s",
            collection_name,
            self._collection.count(),
            model_name or "unspecified",
        )

    # ------------------------------------------------------------------
    # List-valued metadata (JSON) — ChromaDB scalar-only bridge
    # ------------------------------------------------------------------

    @classmethod
    def _encode_list_fields(cls, chunk_metadata: dict[str, Any]) -> dict[str, str]:
        """Serialise list-valued metadata fields to JSON strings for storage.

        ChromaDB only accepts scalar metadata values, so every field named in
        :attr:`_LIST_FIELDS` is converted to a JSON string here.  Fields that
        are absent on the chunk are written as an empty JSON array (``"[]"``)
        so that the encode/decode round-trip stays symmetric for every chunk,
        regardless of which chunker produced it.

        Args:
            chunk_metadata: The ``Chunk.metadata`` dict being persisted.

        Returns:
            A dict mapping each list field name to its JSON-string encoding.
        """
        encoded: dict[str, str] = {}
        for field in cls._LIST_FIELDS:
            value = chunk_metadata.get(field, [])
            if not isinstance(value, list):
                value = [value]  # defensive: never let a scalar slip through
            encoded[field] = json.dumps(value, ensure_ascii=False)
        return encoded

    @classmethod
    def _decode_list_fields(cls, meta: dict[str, Any]) -> dict[str, list[str]]:
        """Inverse of :meth:`_encode_list_fields`: JSON strings → Python lists.

        Tolerant of records written before these fields existed and of any
        malformed value: in either case the field decodes to an empty list
        rather than raising, so a single bad record can never break a search.

        Args:
            meta: A raw metadata dict as returned by ChromaDB.

        Returns:
            A dict mapping each list field name to a Python ``list[str]``.
        """
        decoded: dict[str, list[str]] = {}
        for field in cls._LIST_FIELDS:
            raw = meta.get(field)
            if not raw:
                decoded[field] = []
                continue
            try:
                value = json.loads(raw)
            except (TypeError, ValueError):
                decoded[field] = []
                continue
            decoded[field] = value if isinstance(value, list) else []
        return decoded

    # ------------------------------------------------------------------
    # BaseVectorStore contract
    # ------------------------------------------------------------------

    def add(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        """Upsert a batch of chunks and their embeddings into the collection.

        Computes and stores ``token_count`` for each chunk using the injected
        token estimator so the web inspector can display accurate counts.

        Args:
            chunks:     List of ``Chunk`` objects to store.
            embeddings: 2-D float32 array of shape ``(len(chunks), dim)``.
        """
        if not chunks:
            return

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []
        vectors: list[list[float]] = []

        for chunk, emb in zip(chunks, embeddings):
            count_source = chunk.vector_text if chunk.vector_text else chunk.text
            token_count = self._token_fn(count_source) if count_source else 0

            meta: dict[str, Any] = {
                "doc_id":         chunk.doc_id,
                "hierarchy_path": chunk.hierarchy_path,
                "level":          chunk.level,
                "node_id":        chunk.node_id or "",
                "node_type":      str(chunk.metadata.get("node_type", "")),
                "part":           int(chunk.metadata.get("part", 1)),
                "total_parts":    int(chunk.metadata.get("total_parts", 1)),
                "vector_text":    chunk.vector_text or "",
                "token_count":    token_count,
                # Regulation identity/validity metadata (front-matter carried
                # through HierarchyTree -> Chunk). Scalar values only.
                "regulation_title": str(chunk.metadata.get("regulation_title") or ""),
                "regulation_key":   str(chunk.metadata.get("regulation_key") or ""),
                "regulation_year":  int(chunk.metadata.get("regulation_year") or 0),
                "approval_date":    str(chunk.metadata.get("approval_date") or ""),
                "issued_by":        str(chunk.metadata.get("issued_by") or ""),
                "is_current":       bool(chunk.metadata.get("is_current", True)),
                "calendar":         str(chunk.metadata.get("calendar") or "jalali"),
            }

            # Phase-3 scalar fields (all ChromaDB-safe).  The coercion keeps
            # None/bool/numeric values from ever becoming a non-scalar, which
            # ChromaDB rejects at write time.
            for field, default in self._PHASE3_SCALAR_DEFAULTS.items():
                value = chunk.metadata.get(field, default)
                if value is None:
                    value = default
                if isinstance(value, bool):
                    meta[field] = value
                elif isinstance(value, (int, float)):
                    meta[field] = int(value)
                else:
                    meta[field] = str(value)
            if not meta["token_estimate"]:
                meta["token_estimate"] = int(token_count)

            # List-valued provenance fields (covered_node_ids/_paths) and the
            # Phase-3 list fields (degree/keywords/cross_refs/audience) must be
            # JSON-encoded — ChromaDB rejects non-scalar metadata.
            meta.update(self._encode_list_fields(chunk.metadata))
            metadatas.append(meta)
            ids.append(chunk.chunk_id)
            documents.append(chunk.text)
            vectors.append(emb.tolist())

        self._collection.upsert(
            ids=ids,
            embeddings=vectors,
            documents=documents,
            metadatas=metadatas,
        )
        self._logger.debug(
            "Upserted %d chunks. collection total=%d",
            len(chunks),
            self._collection.count(),
        )

    def _phase3_metadata(self, meta: dict[str, Any]) -> dict[str, Any]:
        """Return the Phase-3 scalar fields with safe defaults.

        Older collection rows (written by the pre-Phase-3 ingestion pipeline)
        simply get neutral defaults, so a mixed collection never raises during
        search or export.
        """
        out: dict[str, Any] = {}
        for field, default in self._PHASE3_SCALAR_DEFAULTS.items():
            value = meta.get(field, default)
            out[field] = default if value is None else value
        return out

    def _chunk_from_meta(
        self,
        chunk_id: str,
        document: str,
        meta: dict[str, Any] | None,
    ) -> Chunk:
        """Reconstruct a ``Chunk`` from one Chroma row (shared by search/get)."""
        meta = meta or {}
        return Chunk(
            chunk_id=chunk_id,
            doc_id=meta.get("doc_id", ""),
            text=document or "",
            hierarchy_path=meta.get("hierarchy_path", ""),
            level=int(meta.get("level", 0) or 0),
            node_id=meta.get("node_id") or None,
            metadata={
                "node_type":   meta.get("node_type", ""),
                "part":        int(meta.get("part", 1) or 1),
                "total_parts": int(meta.get("total_parts", 1) or 1),
                # Regulation identity/validity metadata.
                "regulation_title": meta.get("regulation_title", ""),
                "regulation_key":   meta.get("regulation_key", ""),
                "regulation_year":  int(meta.get("regulation_year") or 0),
                "approval_date":    meta.get("approval_date", ""),
                "issued_by":        meta.get("issued_by", ""),
                "is_current":       bool(meta.get("is_current", True)),
                "calendar":         meta.get("calendar", "jalali"),
                # JSON strings → Python lists, so downstream consumers (e.g.
                # the evaluation harness) get real list[str] back.
                **self._decode_list_fields(meta),
                # Phase-3 scalar fields (including the exact degree booleans
                # used by the retrieval filter).
                **self._phase3_metadata(meta),
            },
            vector_text=meta.get("vector_text") or None,
        )

    @staticmethod
    def normalize_where(filters: dict | None) -> dict | None:
        """Return a ChromaDB-valid ``where`` clause.

        ChromaDB only accepts **one** top-level key per ``where`` and rejects
        ``{"corpus": "phase3", "build_id": "phase3-v1"}`` with
        ``Expected where to have exactly one operator``.  Multi-key dicts are
        therefore wrapped in ``$and``; a dict that already uses ``$and``/``$or``
        (or has a single key) is returned unchanged.
        """
        if not filters:
            return None
        if len(filters) == 1 or any(str(key).startswith("$") for key in filters):
            return filters
        return {"$and": [{key: value} for key, value in filters.items()]}

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filters: dict | None = None,
    ) -> list[tuple[Chunk, float]]:
        """Return the top-k chunks closest to a query embedding.

        Args:
            query_embedding: 1-D float32 array of shape ``(embedding_dim,)``.
            top_k:           Maximum results to return.
            filters:         ChromaDB ``where`` filter dict, e.g.
                             ``{"status": "current"}``.

        Returns:
            List of ``(Chunk, similarity_score)`` sorted by descending
            similarity.  For cosine distance, ``similarity = 1 - distance``.
        """
        n_results = min(int(top_k), self._collection.count())
        if n_results <= 0:
            return []

        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding.tolist()],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        where = self.normalize_where(filters)
        if where:
            kwargs["where"] = where

        results = self._collection.query(**kwargs)

        output: list[tuple[Chunk, float]] = []
        ids = (results.get("ids") or [[]])[0]
        documents = (results.get("documents") or [[]])[0]
        metadatas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]
        for id_, doc, meta, dist in zip(ids, documents, metadatas, distances):
            output.append(
                (self._chunk_from_meta(id_, doc, meta), float(1.0 - dist))
            )

        return output

    def all_chunks(self, filters: dict | None = None) -> list[Chunk]:
        """Return every stored chunk (optionally metadata-filtered).

        Used to rebuild the BM25 corpus after a batched Phase-3 upsert, so the
        sparse index is derived from exactly what is stored in Chroma — not
        from a stale pickle.
        """
        kwargs: dict[str, Any] = {"include": ["documents", "metadatas"]}
        where = self.normalize_where(filters)
        if where:
            kwargs["where"] = where
        result = self._collection.get(**kwargs)

        ids = result.get("ids", []) or []
        documents = result.get("documents", []) or []
        metadatas = result.get("metadatas", []) or []
        return [
            self._chunk_from_meta(chunk_id, document, meta)
            for chunk_id, document, meta in zip(ids, documents, metadatas)
        ]

    def count_filtered(self, filters: dict | None = None) -> int:
        """Count rows matching a metadata filter (``count()`` when None).

        Multi-key filters are wrapped in ``$and`` — ChromaDB rejects more than
        one top-level ``where`` key, and the resulting ``ValueError`` used to be
        swallowed by ``chunks_status`` so a correct Phase-3 index reported
        ``phase3_count=0``.
        """
        if not filters:
            return self._collection.count()
        where = self.normalize_where(filters)
        result = self._collection.get(where=where, include=["metadatas"])
        return len(result.get("ids", []) or [])

    def reset(self) -> None:
        """Drop and recreate the collection (used for a full Phase-3 rebuild).

        The client object and collection name stay stable; any retriever/store
        references holding this instance remain valid after the reset.
        """
        try:
            self._client.delete_collection(self._collection_name)
        except Exception:
            pass
        self._collection = self._client.get_or_create_collection(
            name=self._collection_name,
            metadata={
                "hnsw:space": self._distance_metric,
                "model_name": self._model_name,
            },
        )
        self._logger.info(
            "Collection '%s' reset (model=%s).",
            self._collection_name,
            self._model_name or "unspecified",
        )

    def delete(self, chunk_ids: list[str]) -> None:
        """Remove specified chunks from the collection.

        Args:
            chunk_ids: List of ``chunk_id`` strings to delete.
        """
        if chunk_ids:
            self._collection.delete(ids=chunk_ids)
            self._logger.debug("Deleted %d chunks.", len(chunk_ids))

    def delete_by_doc_id(self, doc_id: str) -> int:
        """Remove every chunk that belongs to one document.

        Deletes by metadata filter (``doc_id``) rather than by chunk id, so the
        caller does not need to know the document's chunk ids.  Used when an
        admin removes (or re-indexes) a single uploaded document.

        Args:
            doc_id: Content-hash document id stored on each chunk's metadata.

        Returns:
            Number of chunks removed (collection count delta).
        """
        before = self._collection.count()
        self._collection.delete(where={"doc_id": doc_id})
        removed = before - self._collection.count()
        self._logger.info("Deleted %d chunk(s) for doc_id=%s", removed, doc_id)
        return removed

    def persist(self) -> None:
        """No-op — ``PersistentClient`` auto-flushes on every write.

        Kept for ``BaseVectorStore`` interface compatibility.
        """

    # ------------------------------------------------------------------
    # Convenience helpers
    # ------------------------------------------------------------------

    def count(self) -> int:
        """Return the number of vectors currently in the collection."""
        return self._collection.count()

    def all_covered_node_ids(self) -> dict[str, list[str]]:
        """Return ``{chunk_id: covered_node_ids}`` for every chunk in the store.

        Reads the JSON-encoded coverage manifest off each chunk's metadata and
        decodes it back to a list.  This is the source the evaluation runner
        uses to build the reverse index ``node_id -> {chunk_ids}`` (and hence
        ``|R|``, the number of relevant chunks per query) directly from what is
        actually indexed — independent of the chunking strategy in use.

        Returns:
            A dict mapping each ``chunk_id`` to its (possibly empty) list of
            covered tree ``node_id``s.
        """
        result = self._collection.get(include=["metadatas"])
        ids: list[str] = result.get("ids", []) or []
        metadatas: list[dict] = result.get("metadatas", []) or []
        coverage: dict[str, list[str]] = {}
        for chunk_id, meta in zip(ids, metadatas):
            decoded = self._decode_list_fields(meta or {})
            coverage[chunk_id] = decoded.get("covered_node_ids", [])
        return coverage

    def export_json(
        self,
        path: str,
        doc_id: str | None = None,
        model_name: str | None = None,
    ) -> None:
        """Export stored chunks to a JSON file for the web chunk inspector.

        The output format is consumed by the React debugger (Project 1) to
        render a colour-coded chunk table, breadcrumb trails, and token counts
        without needing a live Python backend.

        Args:
            path:       Destination file path (e.g. ``'chunks.json'``).
            doc_id:     When provided, export only chunks from this document.
                        ``None`` exports the full collection.
            model_name: Override the model name written to the export header.
                        Defaults to the value passed at construction time.

        Output schema::

            {
              "collection":   str,
              "model":        str,
              "exported_at":  ISO-8601 UTC timestamp,
              "total_chunks": int,
              "doc_ids":      [str, ...],   # all unique doc_ids in export
              "chunks": [
                {
                  "chunk_id":       str,
                  "doc_id":         str,
                  "hierarchy_path": str,
                  "level":          int,
                  "node_type":      str,
                  "text":           str,
                  "token_count":    int,
                  "part":           int,
                  "total_parts":    int
                },
                ...
              ]
            }
        """
        get_kwargs: dict[str, Any] = {
            "include": ["documents", "metadatas"],
        }
        if doc_id:
            get_kwargs["where"] = {"doc_id": doc_id}

        results = self._collection.get(**get_kwargs)

        chunks_data: list[dict[str, Any]] = []
        for id_, doc, meta in zip(
            results["ids"],
            results["documents"],
            results["metadatas"],
        ):
            chunks_data.append({
                "chunk_id":       id_,
                "doc_id":         meta.get("doc_id", ""),
                "hierarchy_path": meta.get("hierarchy_path", ""),
                "level":          meta.get("level", 0),
                "node_type":      meta.get("node_type", ""),
                "text":           doc,
                "token_count":    meta.get("token_count", 0),
                "part":           meta.get("part", 1),
                "total_parts":    meta.get("total_parts", 1),
                "regulation_title": meta.get("regulation_title", ""),
                "regulation_year":  meta.get("regulation_year", 0),
                "approval_date":    meta.get("approval_date", ""),
                "issued_by":        meta.get("issued_by", ""),
                "is_current":       meta.get("is_current", True),
            })

        chunks_data.sort(key=lambda c: (c["doc_id"], c["chunk_id"]))

        payload: dict[str, Any] = {
            "collection":   self._collection_name,
            "model":        model_name or self._model_name or "unknown",
            "exported_at":  datetime.now(timezone.utc).isoformat(),
            "total_chunks": len(chunks_data),
            "doc_ids":      sorted({c["doc_id"] for c in chunks_data}),
            "chunks":       chunks_data,
        }

        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

        self._logger.info(
            "Exported %d chunks → %s  (model=%s)",
            len(chunks_data),
            path,
            payload["model"],
        )
