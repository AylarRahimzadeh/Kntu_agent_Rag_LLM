from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

from core.models.document import Chunk


class BaseVectorStore(ABC):
    """Contract for vector database backends.

    Concrete implementations (ChromaDB, FAISS) are fully interchangeable
    through this interface.  No business logic is permitted in this layer.
    """

    @abstractmethod
    def add(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        """Persist a batch of chunks together with their embedding vectors.

        Args:
            chunks: List of Chunk objects to store.
            embeddings: 2-D numpy array of shape (len(chunks), embedding_dim).
        """
        raise NotImplementedError

    @abstractmethod
    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filters: dict | None = None,
    ) -> list[tuple[Chunk, float]]:
        """Retrieve the top-k chunks most similar to a query vector.

        Args:
            query_embedding: 1-D numpy array of shape (embedding_dim,).
            top_k: Maximum number of results to return.
            filters: Optional metadata filters.

        Returns:
            List of (Chunk, similarity_score) tuples sorted by
            descending similarity score.
        """
        raise NotImplementedError

    @abstractmethod
    def delete(self, chunk_ids: list[str]) -> None:
        """Remove the specified chunks from the store.

        Args:
            chunk_ids: List of chunk_id strings to delete.
        """
        raise NotImplementedError

    @abstractmethod
    def persist(self) -> None:
        """Flush the current in-memory state to disk."""
        raise NotImplementedError
