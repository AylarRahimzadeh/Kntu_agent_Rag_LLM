from __future__ import annotations

from abc import ABC, abstractmethod


class BaseTokenizer(ABC):
    """Contract for tokenizing normalized Persian text.

    Concrete implementations may use hazm WordTokenizer,
    SentenceTokenizer, or any compatible alternative.
    No business logic is permitted in this layer.
    """

    @abstractmethod
    def tokenize(self, text: str) -> list[str]:
        """Split a normalized text string into a list of tokens.

        Args:
            text: Normalized Persian text.

        Returns:
            Ordered list of token strings.
        """
        raise NotImplementedError

    @abstractmethod
    def count_tokens(self, text: str) -> int:
        """Return the number of tokens in a text string.

        Args:
            text: Input text (normalized or raw).

        Returns:
            Integer token count.
        """
        raise NotImplementedError
