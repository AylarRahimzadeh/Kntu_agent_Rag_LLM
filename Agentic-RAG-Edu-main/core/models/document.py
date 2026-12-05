from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional

import numpy as np


@dataclass
class Document:
    """Represents a raw input document (PDF, Markdown, or plain text).

    Attributes:
        doc_id: Unique identifier for the document.
        source_path: Path to the source file on disk.
        raw_text: Raw textual content before any preprocessing.
        metadata: Arbitrary metadata dict (title, date, author, etc.).
    """

    doc_id: str
    source_path: str
    raw_text: str
    metadata: dict = field(default_factory=dict)


@dataclass
class Chunk:
    """A processed segment of a document, ready for embedding.

    Each chunk preserves its position in the legal hierarchy so that
    retrieval results can be traced back to their source node
    (e.g. Chapter (Fasl) > Article (Maadeh) > Clause (Band)).

    Attributes:
        chunk_id: Unique identifier for this chunk.
        doc_id: Identifier of the parent document.
        text: Pure content sent to the LLM at retrieval time.
        hierarchy_path: Human-readable path through the legal tree
            (e.g. "Fasl-2 > Maadeh-15 > Band-3").
        level: Depth in the hierarchy tree (0 = root / document).
        node_id: node_id of the LegalNode this chunk was produced from.
            Enables direct tracing from a retrieved chunk back to its
            structural position in the original hierarchy tree.
            ``None`` only for test fixtures that are constructed directly.
        metadata: Additional metadata (node type, article number, etc.).
        vector_text: breadcrumb_path + ":\n" + text — the string passed to
            the embedding model.  Richer than ``text`` alone because the
            breadcrumb gives the model structural context (which chapter /
            article the text belongs to) without bloating ``text`` itself.
            ``None`` signals that this chunk has not yet been prepared for
            embedding (e.g. a stub or a test fixture).
        embedding: Dense vector produced by the embedding model from
            ``vector_text``.  Shape: ``(embedding_dim,)``.
            ``None`` until ``BaseEmbedder.embed_batch`` has been called.
    """

    chunk_id: str
    doc_id: str
    text: str
    hierarchy_path: str
    level: int
    node_id: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    vector_text: Optional[str] = None
    embedding: Optional[np.ndarray] = field(default=None, repr=False)
