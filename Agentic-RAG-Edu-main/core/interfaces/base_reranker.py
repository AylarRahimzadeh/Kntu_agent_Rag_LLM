from __future__ import annotations

from abc import ABC, abstractmethod

from core.models.document import Chunk


class BaseReranker(ABC):
    """Contract for re-ranking a candidate list of retrieved chunks.

    Concrete implementations (Cross-Encoder, LLM-based scorer, etc.)
    are interchangeable through this interface.
    No business logic is permitted in this layer.
    """

    @abstractmethod
    def rerank(self, query: str, chunks: list[Chunk]) -> list[Chunk]:
        """Re-rank a list of candidate chunks by fine-grained relevance.

        Args:
            query: User question in Persian.
            chunks: Candidate chunks produced by a BaseRetriever.

        Returns:
            The same chunks reordered from most to least relevant.
        """
        raise NotImplementedError
