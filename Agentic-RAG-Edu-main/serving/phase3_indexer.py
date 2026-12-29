"""Phase-3 chunk indexer — ingest *pre-chunked* records, not Markdown.

The existing ``POST /documents`` endpoint re-runs the adaptive chunker, which
would discard the Phase-2 chunk ids, article/note numbers, pages and cross
references.  This module is the single bridge for the frozen
``dataset-audit/knowledge/chunks.jsonl`` corpus:

* ``to_chunk`` maps one JSONL record to the engine's ``Chunk`` model and a
  ChromaDB-safe metadata dict.
* ``upsert_batch`` embeds ``vector_text`` and upserts by ``chunk_id``.
* ``finalize`` rebuilds BM25 from exactly the rows stored in Chroma (never
  from a stale pickle), so dense and sparse always contain the same records.

The same class is used by the remote ``POST /chunks`` endpoint and by the
local ``scripts/build_phase3_index.py`` verification harness.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable, Iterable, Sequence

from core.interfaces.base_embedder import BaseEmbedder
from core.models.document import Chunk
from modules.retrieval.hybrid_retriever import HybridRetriever
from modules.vector_store.chroma_store import ChromaDBStore

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa(value: object) -> str:
    return str(value).translate(_FA_DIGITS)


def _as_list(value: object) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        return [part for part in value.split("|") if part]
    return [value]


def _year_int(value: object) -> int:
    text = str(value or "").strip()
    if not text or text == "-":
        return 0
    try:
        return int(text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")))
    except ValueError:
        return 0


def _int_or_zero(value: object) -> int:
    if value in (None, "", "-"):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


class Phase3Indexer:
    """Map the frozen chunk corpus into ChromaDB + BM25."""

    def __init__(
        self,
        store: ChromaDBStore,
        retriever: HybridRetriever,
        embedder: BaseEmbedder,
        *,
        batch_size: int = 32,
        normalize_text: Callable[[str], str] | None = None,
        include_hierarchy_path: bool | None = None,
        hierarchy_path_style: str = "concise",
    ) -> None:
        self._store = store
        self._retriever = retriever
        self._embedder = embedder
        self._batch_size = max(1, int(batch_size))
        self._normalize = normalize_text or (lambda text: text)
        env_style = hierarchy_path_style
        if include_hierarchy_path is None:
            # Reversible switch: default OFF preserves the exact legacy
            # vector_text behaviour.  Set PHASE3_VECTOR_INCLUDE_HIERARCHY to
            # "concise" (recommended by offline A/B) or "full"/"1"/"true"
            # when indexing / A/B-ing the v3 corpus.
            env = os.environ.get("PHASE3_VECTOR_INCLUDE_HIERARCHY", "0").strip().lower()
            if env in ("0", "", "off", "false", "no"):
                include_hierarchy_path = False
            else:
                include_hierarchy_path = True
                if env in ("concise", "compact"):
                    env_style = "concise"
                elif env in ("full", "1", "true", "yes", "on"):
                    env_style = "full"
        self._include_hierarchy_path = bool(include_hierarchy_path)
        self._hierarchy_path_style = (
            "full" if str(env_style).lower() == "full" else "concise"
        )

    def _vector_hierarchy_path(self, record: dict) -> str:
        path = str(record.get("hierarchy_path") or "").strip()
        if not path:
            return ""
        if getattr(self, "_hierarchy_path_style", "concise") != "concise":
            return path
        segments = [part.strip() for part in path.split(">") if part.strip()]
        kept = [
            segment
            for segment in segments
            # Long synthetic table-header lists are useful metadata/display
            # but add many repeated column tokens to every row embedding.
            if not (segment.startswith("جدول:") and len(segment) > 55)
        ]
        return " > ".join(kept)

    # ------------------------------------------------------------------
    # Loading + mapping
    # ------------------------------------------------------------------

    @staticmethod
    def load_records(path: str | Path) -> list[dict]:
        """Read ``chunks.jsonl`` (one JSON object per line)."""
        records: list[dict] = []
        with Path(path).open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    records.append(json.loads(line))
        return records

    def build_vector_text(self, record: dict) -> str:
        """Build the string that is embedded and indexed by BM25.

        The header deliberately contains *both* Persian and ASCII digit forms
        for the article/year, because the normalizer keeps numerals as-is
        (``normalize_numbers=False``) and a user may type either form.  Without
        this, a query like «ماده ۴۳ شیوه‌نامه ۱۴۰۲» would not match the article
        number stored only in metadata.
        """
        title = str(record.get("title") or "").strip()
        year_label = str(record.get("year") or "").strip()
        article_no = _int_or_zero(record.get("article_no"))
        note_no = _int_or_zero(record.get("note_no"))
        clause_no = _int_or_zero(record.get("clause_no"))
        keywords = _as_list(record.get("keywords"))

        parts: list[str] = []
        if title:
            parts.append(f"سند: {title}")
        if year_label and year_label != "-":
            parts.append(
                f"سال: {_fa(year_label)} ({year_label})"
            )
        if article_no:
            parts.append(f"ماده {_fa(article_no)} ({article_no})")
        if note_no:
            parts.append(f"تبصره {_fa(note_no)} ({note_no})")
        if clause_no:
            parts.append(f"بند {_fa(clause_no)} ({clause_no})")
        if keywords:
            parts.append("کلیدواژه: " + "، ".join(str(k) for k in keywords[:12]))
        if getattr(self, "_include_hierarchy_path", False):
            breadcrumb = (
                self._vector_hierarchy_path(record)
                if hasattr(self, "_vector_hierarchy_path")
                else str(record.get("hierarchy_path") or "").strip()
            )
            if breadcrumb:
                parts.append(f"مسیر: {breadcrumb}")
        parts.append(str(record.get("text") or ""))
        return self._normalize("\n".join(parts))

    def to_chunk(self, record: dict, *, build_id: str) -> Chunk:
        """Map one JSONL record to a ``Chunk`` + Phase-3 metadata."""
        degrees = [str(d).strip().lower() for d in _as_list(record.get("degree"))]
        if not degrees:
            degrees = ["all"]
        primary = "all" if "all" in degrees else degrees[0]

        article_no = _int_or_zero(record.get("article_no"))
        note_no = _int_or_zero(record.get("note_no"))
        clause_no = _int_or_zero(record.get("clause_no"))
        page = _int_or_zero(record.get("page"))
        year = _year_int(record.get("year"))
        year_label = str(record.get("year") or "").strip() or "-"
        title = str(record.get("title") or "").strip()
        chunk_kind = str(record.get("chunk_kind") or "")
        status = str(record.get("status") or "current")

        # Phase-7: prefer the export's exact breadcrumb (it includes sections,
        # unnumbered notes and clauses); fall back to the historical v1 layout
        # for records that do not carry one.
        breadcrumb = str(record.get("hierarchy_path") or "").strip()
        if not breadcrumb:
            breadcrumb = title
            if article_no:
                breadcrumb = f"{breadcrumb} > ماده {_fa(article_no)}"
            if note_no:
                breadcrumb = f"{breadcrumb} > تبصره {_fa(note_no)}"

        clauses = _as_list(record.get("clauses"))
        corrections = _as_list(record.get("corrections"))
        clause_count = _int_or_zero(record.get("clause_count"))
        if not clause_count:
            clause_count = len(clauses)
        correction_count = _int_or_zero(record.get("correction_count"))
        if not correction_count:
            correction_count = len(corrections)
        has_corrections = bool(record.get("has_corrections")) or bool(corrections)

        metadata: dict = {
            "node_type": chunk_kind,
            "part": _int_or_zero(record.get("part")) or 1,
            "total_parts": _int_or_zero(record.get("total_parts")) or 1,
            "regulation_title": title,
            "regulation_key": str(record.get("doc_id") or ""),
            "regulation_year": year,
            "approval_date": str(record.get("approval_date") or ""),
            "amendment_date": str(record.get("amendment_date") or ""),
            "issued_by": str(record.get("approving_body") or ""),
            "is_current": status == "current",
            "calendar": "jalali",
            "covered_node_ids": [record.get("node_id") or record.get("chunk_id")],
            "covered_node_paths": [breadcrumb],
            # Phase-3 fields consumed by metadata filters and source cards.
            "degree": degrees,
            "degree_primary": primary,
            "degree_all": bool(record.get("degree_all")) or "all" in degrees,
            "degree_bachelor": "bachelor" in degrees,
            "degree_master": "master" in degrees,
            "degree_doctorate": "doctorate" in degrees,
            "doc_type": str(record.get("doc_type") or ""),
            "year": year,
            "year_label": year_label,
            "topic": str(record.get("topic") or ""),
            "status": status,
            "article_no": article_no,
            "note_no": note_no,
            "clause_no": clause_no,
            "page": page,
            "image_url": str(record.get("image_url") or ""),
            "quality": str(record.get("quality") or ""),
            "chunk_kind": chunk_kind,
            "title": title,
            "approving_body": str(record.get("approving_body") or ""),
            "content_mode": str(record.get("content_mode") or "text"),
            "source_path": str(record.get("source_path") or ""),
            "keywords": _as_list(record.get("keywords")),
            "cross_refs": _as_list(record.get("cross_refs")),
            "audience": _as_list(record.get("audience")),
            "track": str(record.get("track") or ""),
            # Phase-7 structural/provenance fields.  Deliberately lightweight:
            # text_original, corrections and clauses stay in the JSONL only.
            "scope": str(record.get("scope") or ""),
            "article_node_id": str(record.get("article_node_id") or ""),
            "semantic_unit_id": str(record.get("semantic_unit_id") or ""),
            "prev_id": str(record.get("prev_id") or ""),
            "next_id": str(record.get("next_id") or ""),
            "clause_count": clause_count,
            "has_corrections": has_corrections,
            "correction_count": correction_count,
            "source_sha256": str(record.get("source_sha256") or ""),
            "metadata_status": str(record.get("metadata_status") or ""),
            "effective_date": str(record.get("effective_date") or ""),
            "valid_until": str(record.get("valid_until") or ""),
            "parent_doc_id": str(record.get("parent_doc_id") or ""),
            "superseded_by": str(record.get("superseded_by") or ""),
            "token_estimate": _int_or_zero(record.get("token_estimate")),
            "build_id": build_id,
            "corpus": "phase3",
        }

        return Chunk(
            chunk_id=str(record["chunk_id"]),
            doc_id=str(record.get("doc_id") or ""),
            text=str(record.get("text") or ""),
            hierarchy_path=breadcrumb,
            level=0,
            node_id=record.get("node_id"),
            metadata=metadata,
            vector_text=self.build_vector_text(record),
        )

    # ------------------------------------------------------------------
    # Write path
    # ------------------------------------------------------------------

    def _add_chunks(self, chunks: Sequence[Chunk]) -> int:
        """Embed and upsert chunks in fixed-size batches."""
        total = 0
        for start in range(0, len(chunks), self._batch_size):
            batch = list(chunks[start:start + self._batch_size])
            vectors = self._embedder.embed_batch(
                [chunk.vector_text or chunk.text for chunk in batch]
            )
            self._store.add(batch, vectors)
            total += len(batch)
        return total

    def upsert_batch(
        self,
        records: Iterable[dict],
        *,
        build_id: str,
        replace_all: bool = False,
    ) -> int:
        """Upsert one batch.  ``replace_all`` drops the collection first."""
        if replace_all:
            self._store.reset()
            self._retriever.rebuild([])

        chunks: list[Chunk] = []
        for record in records:
            if not str(record.get("chunk_id") or "").strip():
                raise ValueError("chunk is missing chunk_id")
            if not str(record.get("text") or "").strip():
                raise ValueError(
                    f"chunk {record.get('chunk_id')} has empty text"
                )
            chunks.append(self.to_chunk(record, build_id=build_id))
        return self._add_chunks(chunks)

    def finalize(self, *, build_id: str | None = None) -> dict:
        """Rebuild BM25 from the stored rows and return a count summary."""
        filters = {"build_id": build_id} if build_id else None
        chunks = self._store.all_chunks(filters)
        self._retriever.rebuild(chunks)
        return {
            "build_id": build_id,
            "indexed_chunks": len(chunks),
            "chroma_count": self._store.count(),
            "bm25_count": len(self._retriever._bm25_chunks),  # noqa: SLF001
        }

    def index_records(
        self,
        records: Sequence[dict],
        *,
        build_id: str,
        replace_all: bool = True,
    ) -> dict:
        """One-shot local/remote build: upsert every record, then finalize."""
        indexed = self.upsert_batch(
            records, build_id=build_id, replace_all=replace_all
        )
        result = self.finalize(build_id=build_id)
        result["upserted_chunks"] = indexed
        return result
