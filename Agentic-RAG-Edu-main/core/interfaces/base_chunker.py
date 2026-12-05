from __future__ import annotations

from abc import ABC, abstractmethod

from core.models.document import Chunk
from core.models.hierarchy import HierarchyTree


class BaseChunker(ABC):
    """Contract for document chunking strategies.

    Each concrete strategy (hierarchical, semantic, fixed-size) must
    inherit from this class.  Strategies are fully interchangeable
    because the pipeline depends only on this interface.

    Architecture note — why the contract accepts HierarchyTree, not Document:
        Accepting a raw ``Document`` would force every chunker implementation
        to depend on the ingestion layer (parser + extractor + normalizer)
        in order to satisfy its input contract — a clear DIP violation.
        The ``IngestionPipeline`` owns that three-stage chain and delivers
        a fully normalised ``HierarchyTree``.  The chunker’s only job is to
        walk that tree and emit ``Chunk`` objects.

    No business logic is permitted in this layer.
    Implementations live in modules/chunking/.
    """

    @abstractmethod
    def chunk(self, tree: HierarchyTree) -> list[Chunk]:
        """Split a normalised hierarchy tree into an ordered list of Chunk objects.

        The tree must have been produced by ``IngestionPipeline.run()`` so that
        every node’s ``direct_token_count``, ``breadcrumb_token_count``, and
        ``breadcrumb_path`` fields carry accurate, post-normalisation values.

        Each Chunk must carry a populated ``hierarchy_path`` so that retrieval
        results can be traced back to their legal context
        (e.g. Section (Fasl), SubSection (Maadeh), Division (Band)).

        Args:
            tree: A fully normalised HierarchyTree produced by IngestionPipeline.

        Returns:
            Ordered list of Chunk objects in document reading order.
        """
        raise NotImplementedError

    @abstractmethod
    def get_config(self) -> dict:
        """Return the configuration parameters of this chunking strategy.

        Returns:
            Dict containing at minimum: chunk_size, overlap, and strategy name.
        """
        raise NotImplementedError
