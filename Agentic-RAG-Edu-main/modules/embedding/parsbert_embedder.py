from __future__ import annotations

import numpy as np
import torch
import torch.nn.functional as F
from transformers import AutoModel, AutoTokenizer, PreTrainedModel, PreTrainedTokenizerBase

from core.interfaces.base_embedder import BaseEmbedder


_VALID_POOLING = frozenset({"mean", "cls"})


class ParsBERTEmbedder(BaseEmbedder):
    """Dense embedding model backed by any HuggingFace AutoModel.

    Parent contract: ``core/interfaces/base_embedder.py``

    Designed for benchmarking multiple Persian (and multilingual) models
    without code changes — swap ``model_name`` and optionally ``pooling``
    to compare outputs across models:

        - ``HooshvareLab/bert-fa-base-uncased``     (ParsBERT v2, 512 ctx)
        - ``HooshvareLab/bert-fa-zwnj-base``        (ParsBERT v3, ZWNJ vocab)
        - ``tmsprks/hakim-base-persian``             (Hakim)
        - ``flax-community/roberta-fa-zwnj-base``    (Matin / RoBERTa-fa)
        - ``intfloat/multilingual-e5-base``
        - ``xlm-roberta-base``

    Pooling strategies
    ~~~~~~~~~~~~~~~~~~
    ``mean`` (default)
        Weighted average of all token embeddings using the attention mask,
        so padding tokens contribute zero weight.  Outperforms CLS for
        semantic similarity on un-fine-tuned BERT-family models.

    ``cls``
        The [CLS] token representation from ``last_hidden_state[:, 0, :]``.
        Faster; useful as a benchmark baseline.

    Memory management
    ~~~~~~~~~~~~~~~~~
    ``embed_batch`` slices ``texts`` into mini-batches of ``batch_size``
    (default 32) and processes them one at a time under ``torch.no_grad()``.
    Each mini-batch tensor is moved to CPU and converted to ``np.ndarray``
    before the next batch is loaded, keeping GPU VRAM bounded regardless of
    corpus size.  Increase ``batch_size`` to 64 on a T4x2 GPU for better
    throughput; reduce to 8–16 if OOM errors occur on very long chunks.

    Attributes:
        _model_name:  HuggingFace model ID used to load this instance.
        _device:      Torch device the model lives on.
        _batch_size:  Number of texts per forward pass.
        _pooling:     Active pooling strategy (``'mean'`` or ``'cls'``).
        _normalize:   Whether to L2-normalise output vectors.
        _max_length:  Tokenizer truncation limit (must match model context).
        _tokenizer:   HuggingFace tokenizer instance.
        _model:       HuggingFace model in eval mode.
    """

    def __init__(
        self,
        model_name: str = "HooshvareLab/bert-fa-base-uncased",
        device: str = "cpu",
        batch_size: int = 32,
        pooling: str = "mean",
        normalize: bool = True,
        max_length: int = 512,
    ) -> None:
        """Load the model and tokenizer onto the target device.

        Args:
            model_name: HuggingFace Hub model ID or local directory path.
            device: Compute device — ``'cpu'`` or ``'cuda'``.  Use
                ``'cuda'`` on Kaggle T4/P100 for a 10–20× throughput gain.
            batch_size: Texts per forward pass.  Controls peak VRAM usage.
                32 is safe for BERT-base on T4; raise to 64 for T4x2.
            pooling: Pooling strategy — ``'mean'`` (recommended) or
                ``'cls'``.
            normalize: When ``True``, L2-normalise every output vector so
                that cosine similarity equals the dot product.  Must be
                ``True`` when storing in ChromaDB with cosine metric.
            max_length: Hard truncation limit passed to the tokenizer.
                Set to ``model_max_length`` (512 for BERT-family) so that
                no chunk ever overflows the model's positional embedding
                table.

        Raises:
            ValueError: If ``pooling`` is not one of the supported strategies.
        """
        if pooling not in _VALID_POOLING:
            raise ValueError(
                f"pooling must be one of {sorted(_VALID_POOLING)!r}, got {pooling!r}"
            )

        self._model_name: str = model_name
        self._device: torch.device = torch.device(device)
        self._batch_size: int = batch_size
        self._pooling: str = pooling
        self._normalize: bool = normalize
        self._max_length: int = max_length

        self._tokenizer: PreTrainedTokenizerBase = AutoTokenizer.from_pretrained(model_name)
        self._model: PreTrainedModel = AutoModel.from_pretrained(model_name)
        self._model.to(self._device)
        self._model.eval()

    # ------------------------------------------------------------------
    # BaseEmbedder contract
    # ------------------------------------------------------------------

    def embed(self, text: str) -> np.ndarray:
        """Embed a single text string.

        Delegates to ``embed_batch`` to avoid duplicating device/pooling
        logic.  For high-throughput workloads, prefer ``embed_batch``
        directly to amortise tokenization and GPU launch overhead.

        Args:
            text: Input text (should be the chunk's ``vector_text`` field,
                i.e. ``breadcrumb_path + ":\\n" + content``).

        Returns:
            1-D ``np.ndarray`` of shape ``(embedding_dim,)``, dtype float32.
        """
        return self.embed_batch([text])[0]

    def embed_batch(self, texts: list[str]) -> np.ndarray:
        """Embed a list of texts in memory-safe mini-batches.

        Slices ``texts`` into chunks of ``self._batch_size``, runs each
        through the model under ``torch.no_grad()``, applies pooling and
        optional L2 normalisation, converts to CPU ``np.ndarray``, then
        concatenates all mini-batch results before returning.

        Args:
            texts: List of strings to embed.  Each should be a chunk's
                ``vector_text`` (breadcrumb + content).  Empty list returns
                a zero-row array of the correct width.

        Returns:
            2-D ``np.ndarray`` of shape ``(len(texts), embedding_dim)``,
            dtype float32.
        """
        if not texts:
            return np.empty((0, self.embedding_dim), dtype=np.float32)

        all_embeddings: list[np.ndarray] = []

        for start in range(0, len(texts), self._batch_size):
            mini_batch = texts[start : start + self._batch_size]

            inputs = self._tokenizer(
                mini_batch,
                padding=True,
                truncation=True,
                max_length=self._max_length,
                return_tensors="pt",
            )
            inputs = {k: v.to(self._device) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = self._model(**inputs)

            batch_embeddings = self._pool(outputs, inputs["attention_mask"])

            if self._normalize:
                batch_embeddings = F.normalize(batch_embeddings, p=2, dim=1)

            # Move off GPU immediately to free VRAM before next mini-batch
            all_embeddings.append(batch_embeddings.cpu().numpy().astype(np.float32))

        return np.vstack(all_embeddings)

    # ------------------------------------------------------------------
    # BaseEmbedder properties
    # ------------------------------------------------------------------

    @property
    def embedding_dim(self) -> int:
        """Dimensionality of output vectors (768 for BERT-base, 1024 for BERT-large)."""
        return self._model.config.hidden_size

    @property
    def model_name(self) -> str:
        """HuggingFace model ID used to construct this embedder."""
        return self._model_name

    # ------------------------------------------------------------------
    # Internal pooling logic
    # ------------------------------------------------------------------

    def _pool(
        self,
        outputs: object,
        attention_mask: torch.Tensor,
    ) -> torch.Tensor:
        """Apply the configured pooling strategy to raw model outputs.

        Args:
            outputs:        HuggingFace model output object carrying
                            ``last_hidden_state`` (batch × seq_len × dim).
            attention_mask: Boolean mask tensor (batch × seq_len); 1 for
                            real tokens, 0 for padding.

        Returns:
            Float tensor of shape (batch, embedding_dim).
        """
        if self._pooling == "cls":
            # CLS token is always the first token in BERT-family models
            return outputs.last_hidden_state[:, 0, :]

        # mean pooling — exclude padding via attention mask
        token_embeddings = outputs.last_hidden_state          # (B, S, D)
        mask = attention_mask.unsqueeze(-1).expand(           # (B, S, D)
            token_embeddings.size()
        ).float()
        sum_embeddings = torch.sum(token_embeddings * mask, dim=1)   # (B, D)
        sum_mask = torch.clamp(mask.sum(dim=1), min=1e-9)            # (B, D)
        return sum_embeddings / sum_mask
