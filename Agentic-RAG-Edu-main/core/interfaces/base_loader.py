from __future__ import annotations

from abc import ABC, abstractmethod
from core.models.document import Document


class BaseDocumentLoader(ABC):
    """Contract for loading documents from various sources into Document objects.

    All concrete loaders (Markdown, PDF, plain-text, etc.) must inherit
    from this class and implement every abstract method.  No business
    logic is permitted in this layer.
    """

    @abstractmethod
    def load(self, source_path: str) -> Document:
        """Load a single document from the given path.

        Args:
            source_path: Absolute or relative path to the source file.

        Returns:
            A Document instance containing the raw text and metadata.

        Raises:
            FileNotFoundError: If the source file does not exist.
            NotImplementedError: If the subclass has not implemented this method.
        """
        raise NotImplementedError

    @abstractmethod
    def load_batch(self, source_paths: list[str]) -> list[Document]:
        """Load multiple documents in a single call.

        Args:
            source_paths: Ordered list of file paths to load.

        Returns:
            List of Document instances in the same order as source_paths.
        """
        raise NotImplementedError
