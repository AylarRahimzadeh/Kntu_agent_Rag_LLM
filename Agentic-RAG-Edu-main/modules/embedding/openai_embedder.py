from __future__ import annotations
import numpy as np
from core.interfaces.base_embedder import BaseEmbedder


class OpenAIEmbedder(BaseEmbedder):
    """Embedding model backed by the OpenAI Embeddings API.

    Parent contract: core/interfaces/base_embedder.py

    Default model : text-embedding-3-small
    Drop-in alternatives (no code changes needed outside this class):
        - text-embedding-3-large
        - text-embedding-ada-002

    Requires OPENAI_API_KEY to be set in the environment (or passed
    explicitly via the api_key constructor argument).
    """

    def __init__(
        self,
        model_name: str = "text-embedding-3-small",
        api_key: str | None = None,
    ) -> None:
        """Initialise the OpenAI client.

        Args:
            model_name: OpenAI embedding model identifier.
            api_key: API key string.  When None, the client reads the
                ``OPENAI_API_KEY`` environment variable automatically.
        """
        raise NotImplementedError

    def embed(self, text: str) -> np.ndarray:
        raise NotImplementedError

    def embed_batch(self, texts: list[str]) -> np.ndarray:
        raise NotImplementedError

    @property
    def embedding_dim(self) -> int:
        raise NotImplementedError

    @property
    def model_name(self) -> str:
        raise NotImplementedError
