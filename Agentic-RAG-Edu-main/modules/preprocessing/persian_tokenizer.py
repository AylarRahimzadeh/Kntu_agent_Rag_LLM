from __future__ import annotations

from transformers import AutoTokenizer, PreTrainedTokenizerBase

from core.interfaces.base_tokenizer import BaseTokenizer


class PersianTokenizer(BaseTokenizer):
    """Model-agnostic wrapper around HuggingFace ``AutoTokenizer``.

    Parent contract: ``core/interfaces/base_tokenizer.py``

    Replaces the ``max(1, len(text) // 4)`` heuristic with exact subword
    token counts derived from whichever embedding model is in use.  Inject
    ``persian_tokenizer.count_tokens`` as ``token_estimator`` into both
    ``PersianNormalizer`` and ``HierarchicalChunker`` so that all three
    layers share the same counting logic.

    ``add_special_tokens=False`` throughout: counts reflect pure content
    tokens only.  Reserve the 2 special-token slots ([CLS] / [SEP]) by
    setting ``max_chunk_tokens = model_max_length - 2`` in settings.yaml
    (e.g. 510 for BERT-family models with a 512-token limit).

    Tested drop-in models (no code changes required):
        - ``HooshvareLab/bert-fa-base-uncased``   (ParsBERT, 512 ctx)
        - ``HooshvareLab/bert-fa-zwnj-base-uncased``
        - ``tmsprks/hakim-base-persian``            (Hakim)
        - ``flax-community/roberta-fa-zwnj-base``   (Matin / RoBERTa-fa)
        - ``CohereForAI/aya-23-8B``                 (Aya, 4096 ctx)
        - ``intfloat/multilingual-e5-base``
        - ``xlm-roberta-base``
    """

    def __init__(
        self,
        model_name: str = "HooshvareLab/bert-fa-base-uncased",
        use_fast: bool = True,
    ) -> None:
        """Load the HuggingFace tokenizer for the specified model.

        Args:
            model_name: HuggingFace Hub model ID or local directory path.
                Passed directly to ``AutoTokenizer.from_pretrained``.
            use_fast: Use the Rust-backed fast tokenizer when available.
                Recommended ``True`` for throughput in batch scenarios.
        """
        self._model_name: str = model_name
        self._tokenizer: PreTrainedTokenizerBase = AutoTokenizer.from_pretrained(
            model_name, use_fast=use_fast
        )

    # ------------------------------------------------------------------
    # BaseTokenizer contract
    # ------------------------------------------------------------------

    def tokenize(self, text: str) -> list[str]:
        """Split text into subword tokens using the model's vocabulary.

        Args:
            text: Normalized Persian text.

        Returns:
            Ordered list of subword token strings (without special tokens).
        """
        if not text:
            return []
        return self._tokenizer.tokenize(text)

    def count_tokens(self, text: str) -> int:
        """Return the exact subword token count for the active model.

        Special tokens ([CLS], [SEP], etc.) are excluded — the caller is
        responsible for reserving those slots in the chunk-size budget
        (e.g. ``max_chunk_tokens = model_max_length - 2``).

        Args:
            text: Input text (normalized or raw).

        Returns:
            Integer subword token count, or 0 for empty strings.
        """
        if not text:
            return 0
        return len(self._tokenizer.encode(text, add_special_tokens=False))

    # ------------------------------------------------------------------
    # Convenience properties (useful for pipeline auto-configuration)
    # ------------------------------------------------------------------

    @property
    def model_name(self) -> str:
        """HuggingFace model ID used to construct this tokenizer."""
        return self._model_name

    @property
    def model_max_length(self) -> int:
        """Maximum sequence length supported by the model (including special tokens).

        For BERT-family models this is 512.  Use ``model_max_length - 2``
        as ``max_chunk_tokens`` to leave room for [CLS] and [SEP].

        Some tokenizers (e.g. ParsBERT) do not declare ``model_max_length``
        in their config, causing HuggingFace to return ``sys.maxsize``.
        Values above 100 000 are treated as unset and fall back to 512,
        which is the correct limit for all BERT-family models.
        """
        raw = self._tokenizer.model_max_length
        return raw if raw <= 100_000 else 512
