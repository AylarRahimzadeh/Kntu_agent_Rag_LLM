from __future__ import annotations
import numpy as np
from core.interfaces.base_vector_store import BaseVectorStore
from core.models.document import Chunk


class FAISSStore(BaseVectorStore):
    """Vector store backed by Facebook AI Similarity Search (FAISS).

    Parent contract: core/interfaces/base_vector_store.py

    Advantages of FAISS for this project:
        - Highest throughput for large corpora (millions of vectors).
        - GPU-accelerated search on Kaggle T4/P100 via faiss-gpu.
        - Multiple index types for speed/accuracy trade-offs:
            Flat  — exact search, best accuracy, slowest for large sets.
            IVF   — approximate, clusters-based, good mid-scale balance.
            HNSW  — approximate, graph-based, best query-time performance.

    Requires: faiss-cpu >= 1.8.0  (or faiss-gpu for GPU-accelerated search)
    """

    def __init__(
        self,
        embedding_dim: int = 768,
        index_type: str = "Flat",
        metric: str = "cosine",
    ) -> None:
        """Build the FAISS index with the specified configuration.

        Args:
            embedding_dim: Dimensionality of the input embedding vectors.
                Must match the output dimension of the active BaseEmbedder.
            index_type: FAISS index family — ``'Flat'``, ``'IVF'``, or ``'HNSW'``.
            metric: Distance metric — ``'cosine'`` or ``'l2'``.
        """
        raise NotImplementedError

    def add(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        raise NotImplementedError

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filters: dict | None = None,
    ) -> list[tuple[Chunk, float]]:
        raise NotImplementedError

    def delete(self, chunk_ids: list[str]) -> None:
        raise NotImplementedError

    def persist(self) -> None:
        raise NotImplementedError

    def load(self, index_path: str) -> None:
        """Load a previously persisted FAISS index from disk.

        Args:
            index_path: Path to the ``.index`` file written by persist().
        """
        raise NotImplementedError
