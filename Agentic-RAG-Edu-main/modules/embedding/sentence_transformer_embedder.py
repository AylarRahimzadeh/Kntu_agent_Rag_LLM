from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import numpy as np

from core.interfaces.base_embedder import BaseEmbedder


class SentenceTransformerEmbedder(BaseEmbedder):
    """Plug-and-play dense embedder backed by ``sentence-transformers``.

    Parent contract: ``core/interfaces/base_embedder.py``

    This is the *robust*, model-agnostic embedder used by the Phase-1 base-model
    sweep.  Adding a new embedding model is meant to be as easy as changing a
    lightbulb: pass its HF id (and, when needed, its prefix convention) and this
    class does the rest.  Two concerns are handled automatically so that callers
    never touch model internals:

    1. **Pooling / dimension — auto-detected.**  ``SentenceTransformer`` reads
       each model's own ``modules.json`` / pooling config and applies the
       *native* pooling (CLS for ``BAAI/bge-m3``, mean for the E5 family, …) and
       the correct output dimension.  We never hard-code CLS-vs-mean per model.

    2. **Asymmetric prefixes — declarative.**  The E5 family requires a
       ``"query: "`` prefix on queries and ``"passage: "`` on documents, while
       BGE/ParsBERT require none.  Instead of editing base code per model, the
       prefixes are *configuration* (:attr:`_query_prefix` / :attr:`_passage_prefix`)
       and are attached at embed time.

    Query vs. passage routing
    ~~~~~~~~~~~~~~~~~~~~~~~~~~~
    ``BaseEmbedder`` exposes only ``embed`` / ``embed_batch``.  In this project's
    pipeline those map cleanly onto the two E5 roles:

    * ``embed_batch`` is called **only** when indexing documents
      (``RAGOrchestrator.index_document`` → chunk *passages*).
    * ``embed`` is called **only** at search time
      (``HybridRetriever._dense_search`` → the *query*).

    So ``embed`` applies the *query* prefix and ``embed_batch`` applies the
    *passage* prefix — giving correct E5 behaviour with **zero changes** to the
    orchestrator or retriever.  The intention-revealing :meth:`embed_query` /
    :meth:`embed_passage` are also provided for any future caller that wants to
    be explicit; ``embed`` / ``embed_batch`` are thin role-assigned aliases of
    them.  (For prefix-less models the two roles are identical anyway.)

    Attributes:
        _model_name:      HF id used to construct this instance.
        _device:          Compute device string passed to SentenceTransformer.
        _batch_size:      Texts per encode() forward pass.
        _normalize:       L2-normalise outputs (required for ChromaDB cosine).
        _query_prefix:    Prefix prepended to queries (``""`` = none).
        _passage_prefix:  Prefix prepended to passages (``""`` = none).
        _model:           The underlying ``SentenceTransformer`` (or injected fake).
    """

    def __init__(
        self,
        model_name: str,
        *,
        device: str = "cpu",
        batch_size: int = 32,
        normalize: bool = True,
        query_prefix: str = "",
        passage_prefix: str = "",
        max_length: Optional[int] = None,
        trust_remote_code: bool = False,
        model: Optional[Any] = None,
    ) -> None:
        """Load the SentenceTransformer model (or accept an injected one).

        Args:
            model_name:       HF Hub id or local path.
            device:           ``'cpu'`` or ``'cuda'``.
            batch_size:       Texts per encode() forward pass.
            normalize:        L2-normalise every output vector.  Must be ``True``
                              for ChromaDB's cosine metric.
            query_prefix:     Prepended to text in :meth:`embed_query` / :meth:`embed`.
                              Use ``"query: "`` for the E5 family; ``""`` otherwise.
            passage_prefix:   Prepended to texts in :meth:`embed_passage` /
                              :meth:`embed_batch`.  Use ``"passage: "`` for E5.
            max_length:       Optional override of the model's ``max_seq_length``
                              (truncation cap).  ``None`` keeps the model default.
            trust_remote_code: Pass ``True`` for models shipping custom modelling
                              code (some Jina/GTE variants).
            model:            Optional pre-built model (or fake) for dependency
                              injection in tests; when given, ``model_name`` is
                              used only as provenance and nothing is loaded.
        """
        self._model_name: str = model_name
        self._device: str = device
        self._batch_size: int = batch_size
        self._normalize: bool = normalize
        self._query_prefix: str = query_prefix
        self._passage_prefix: str = passage_prefix

        if model is not None:
            self._model = model
        else:
            # Imported lazily-at-top elsewhere; kept local so a fake can be
            # injected without the dependency present (tests stub sys.modules).
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(
                model_name, device=device, trust_remote_code=trust_remote_code,
            )

        if max_length is not None:
            # SentenceTransformer truncates inputs to this many tokens.
            self._model.max_seq_length = max_length

    # ------------------------------------------------------------------
    # Explicit, intention-revealing API
    # ------------------------------------------------------------------

    def embed_query(self, text: str) -> np.ndarray:
        """Embed a single search query (applies the query prefix)."""
        return self._encode([self._query_prefix + text])[0]

    def embed_passage(self, texts: list[str]) -> np.ndarray:
        """Embed a batch of document passages (applies the passage prefix)."""
        if not texts:
            return np.empty((0, self.embedding_dim), dtype=np.float32)
        return self._encode([self._passage_prefix + t for t in texts])

    # ------------------------------------------------------------------
    # BaseEmbedder contract  (role-assigned aliases — see class docstring)
    # ------------------------------------------------------------------

    def embed(self, text: str) -> np.ndarray:
        """Embed one string. In this pipeline ``embed`` is always the *query*."""
        return self.embed_query(text)

    def embed_batch(self, texts: list[str]) -> np.ndarray:
        """Embed many strings. In this pipeline ``embed_batch`` is always *passages*."""
        return self.embed_passage(texts)

    @property
    def embedding_dim(self) -> int:
        """Output vector dimensionality (auto-read from the model).

        Newer sentence-transformers renamed ``get_sentence_embedding_dimension``
        to ``get_embedding_dimension``; prefer the new name, fall back to the old.
        """
        getter = (getattr(self._model, "get_embedding_dimension", None)
                  or self._model.get_sentence_embedding_dimension)
        return int(getter())

    @property
    def model_name(self) -> str:
        """HF id used to construct this embedder."""
        return self._model_name

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _encode(self, texts: list[str]) -> np.ndarray:
        """Run SentenceTransformer.encode with this instance's settings."""
        vecs = self._model.encode(
            texts,
            batch_size=self._batch_size,
            normalize_embeddings=self._normalize,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vecs, dtype=np.float32)

    # ------------------------------------------------------------------
    # Preset registry — "change a lightbulb" convenience
    # ------------------------------------------------------------------

    @classmethod
    def from_preset(cls, key: str, **overrides: Any) -> "SentenceTransformerEmbedder":
        """Build an embedder from a named :data:`EMBEDDER_PRESETS` entry.

        Args:
            key:       A key in :data:`EMBEDDER_PRESETS` (e.g. ``"e5-large"``).
            overrides: Any constructor kwarg to override (e.g. ``device="cuda"``).

        Returns:
            A configured :class:`SentenceTransformerEmbedder`.
        """
        if key not in EMBEDDER_PRESETS:
            raise KeyError(
                f"unknown embedder preset {key!r}; "
                f"known: {sorted(EMBEDDER_PRESETS)}")
        preset = EMBEDDER_PRESETS[key]
        kwargs: dict[str, Any] = {
            "model_name": preset.model_name,
            "query_prefix": preset.query_prefix,
            "passage_prefix": preset.passage_prefix,
            "normalize": preset.normalize,
            "trust_remote_code": preset.trust_remote_code,
            "max_length": preset.max_length,
        }
        kwargs.update(overrides)
        return cls(**kwargs)


@dataclass(frozen=True)
class EmbedderPreset:
    """Declarative spec for one embedding model — the only thing you edit to add one.

    Attributes:
        model_name:        HF id.
        query_prefix:      Query-side prefix (``"query: "`` for E5, else ``""``).
        passage_prefix:    Passage-side prefix (``"passage: "`` for E5, else ``""``).
        normalize:         L2-normalise (keep ``True`` for cosine).
        trust_remote_code: Needed for some custom-code models.
        max_length:        Optional truncation cap (``None`` = model default).
    """

    model_name: str
    query_prefix: str = ""
    passage_prefix: str = ""
    normalize: bool = True
    trust_remote_code: bool = False
    max_length: Optional[int] = 512


#: Known embedding models.  To add one, append a single entry here — pooling and
#: dimension are auto-handled by SentenceTransformer; only the prefix convention
#: (and trust_remote_code, if any) needs to be declared.
EMBEDDER_PRESETS: dict[str, EmbedderPreset] = {
    # BGE-M3: native CLS pooling, no prefix convention.
    "bge-m3": EmbedderPreset(model_name="BAAI/bge-m3"),
    # E5 family: mean pooling + asymmetric query:/passage: prefixes.
    "e5-large": EmbedderPreset(
        model_name="intfloat/multilingual-e5-large",
        query_prefix="query: ", passage_prefix="passage: "),
    "persian-e5": EmbedderPreset(
        model_name="safora/persian-e5-large-scientific-retrieval",
        query_prefix="query: ", passage_prefix="passage: "),
}
