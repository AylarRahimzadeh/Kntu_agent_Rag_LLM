from __future__ import annotations

from abc import ABC, abstractmethod

from core.models.hierarchy import HierarchyTree


class BaseNormalizer(ABC):
    """Contract for normalizing Persian text before tokenization or embedding.

    Concrete implementations may rely on hazm, parsivar, or custom
    rule-based logic.  No business logic is permitted in this layer.

    Every implementation must support both string-level normalization
    (``normalize`` / ``normalize_batch``) and tree-level normalization
    (``normalize_tree``).  The latter is required by ``IngestionPipeline``
    to clean and re-score every node in a ``HierarchyTree`` in a single pass.
    """

    @abstractmethod
    def normalize(self, text: str) -> str:
        """Normalize a single text string.

        Args:
            text: Raw input text (may contain Arabic/Persian character
                variants, diacritics, mixed numerals, etc.).

        Returns:
            Normalized text string.
        """
        raise NotImplementedError

    @abstractmethod
    def normalize_batch(self, texts: list[str]) -> list[str]:
        """Normalize a list of text strings in a single call.

        Args:
            texts: List of raw input strings.

        Returns:
            List of normalized strings in the same order as the input.
        """
        raise NotImplementedError

    @abstractmethod
    def normalize_tree(self, tree: HierarchyTree) -> None:
        """Normalize every node in a HierarchyTree in-place.

        Implementations must apply, at minimum:
            1. Text normalization (``normalize``) to ``node.title`` and
               ``node.content`` for every node in the tree.
            2. Breadcrumb rebuild — recompute ``node.breadcrumb_path`` and
               ``node.breadcrumb_token_count`` from the updated title.
            3. Token count refresh — recompute ``node.direct_token_count``
               and ``node.has_direct_content`` from the cleaned content.

        All modifications must be applied in-place on the tree; the method
        returns ``None``.  A pre-order DFS traversal is recommended so that
        parent breadcrumbs are fully updated before children are processed.

        Args:
            tree: HierarchyTree produced by BaseHierarchyExtractor.extract().
                  Modified in-place; the caller holds the same reference.
        """
        raise NotImplementedError
