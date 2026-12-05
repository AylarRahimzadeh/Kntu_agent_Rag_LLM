from __future__ import annotations

from abc import ABC, abstractmethod
import numpy as np


class BaseEmbedder(ABC):
    """Contract for text-to-vector embedding models.

    Concrete implementations (ParsBERT, OpenAI, multilingual-E5, etc.)
    are fully interchangeable through this interface.
    No business logic is permitted in this layer.
    """

    @abstractmethod
    def embed(self, text: str) -> np.ndarray:
        """Embed a single text string into a dense vector.

        Args:
            text: Input text (should be normalized before embedding).

        Returns:
            1-D numpy array of shape (embedding_dim,).
        """
        raise NotImplementedError

    @abstractmethod
    def embed_batch(self, texts: list[str]) -> np.ndarray:
        """Embed a list of text strings in a single batched forward pass.

        Args:
            texts: List of input strings.

        Returns:
            2-D numpy array of shape (len(texts), embedding_dim).
        """
        raise NotImplementedError

    @property
    @abstractmethod
    def embedding_dim(self) -> int:
        """Dimensionality of the output embedding vectors."""
        raise NotImplementedError

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Canonical name or HuggingFace model ID of this embedder."""
        raise NotImplementedError
