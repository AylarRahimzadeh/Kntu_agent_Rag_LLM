from __future__ import annotations
from core.interfaces.base_chunker import BaseChunker
from core.models.document import Chunk
from core.models.hierarchy import HierarchyTree


class SemanticChunker(BaseChunker):
    """Chunking strategy based on sentence-level semantic similarity.

    Parent contract: core/interfaces/base_chunker.py

    Sentences that are semantically close are kept in the same chunk.
    A chunk boundary is inserted wherever cosine similarity between
    adjacent sentence embeddings drops below breakpoint_threshold.

    Processing steps (to be implemented):
        1. Walk the HierarchyTree and collect all leaf-node content strings.
        2. Split each content string into sentences.
        3. Embed each sentence via the injected embedder.
        4. Compute cosine similarity between consecutive sentence pairs.
        5. Insert a boundary wherever similarity < breakpoint_threshold.
        6. Merge sentences within each segment, respecting max_chunk_tokens.
    """

    def __init__(
        self,
        breakpoint_threshold: float = 0.75,
        max_chunk_tokens: int = 512,
    ) -> None:
        """Initialise the semantic chunker.

        Args:
            breakpoint_threshold: Cosine similarity value below which a
                chunk boundary is inserted between two consecutive sentences.
                Lower values produce larger, coarser chunks.
            max_chunk_tokens: Hard token ceiling — a segment is forcibly
                split if it would exceed this limit regardless of similarity.
        """
        raise NotImplementedError

    def chunk(self, tree: HierarchyTree) -> list[Chunk]:
        raise NotImplementedError

    def get_config(self) -> dict:
        raise NotImplementedError
