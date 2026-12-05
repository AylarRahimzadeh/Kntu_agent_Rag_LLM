from __future__ import annotations

from abc import ABC, abstractmethod

from core.models.document import Chunk


class BaseRetriever(ABC):
    """Contract for retrieval strategies.

    Concrete implementations (dense, sparse, hybrid) are interchangeable
    through this interface.  No business logic is permitted in this layer.
    """

    @abstractmethod
    def retrieve(self, query: str, top_k: int = 5) -> list[Chunk]:
        """Retrieve the most relevant chunks for a Persian-language query.

        Args:
            query: User question in Persian.
            top_k: Maximum number of chunks to return.

        Returns:
            List of Chunk objects ranked by relevance (most relevant first).
        """
        raise NotImplementedError

    def add_chunks(self, chunks: list[Chunk]) -> None:
        """Register new chunks in any internal sparse index.

        Called by ``RAGOrchestrator.index_document()`` immediately after
        ``BaseVectorStore.add()`` so that every retrieval backend can keep
        its auxiliary index in sync with the dense store without any
        ``isinstance`` checks in the orchestrator.

        The default is a no-op; override in subclasses that maintain a
        sparse index (e.g. ``HybridRetriever`` with BM25).

        Args:
            chunks: Newly indexed chunks to register.
        """
