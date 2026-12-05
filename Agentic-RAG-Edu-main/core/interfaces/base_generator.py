from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterator

from core.models.document import Chunk


class BaseGenerator(ABC):
    """Contract for the final answer-generation layer of the RAG pipeline.

    Concrete implementations may target a cloud LLM via the OpenAI-compatible
    protocol (:class:`APIGenerator`) or a local HuggingFace model running on
    GPU (:class:`LocalHuggingFaceGenerator`).  The orchestrator stays
    completely agnostic of which backend is active — swapping one for the
    other is a single ``settings.yaml`` change.

    Generators are responsible for the full LLM-side concern:

    * Atomic chunk dropping so the prompt fits the configured context budget.
    * Assembling the Persian RAG prompt from the configured template.
    * Calling the LLM with ``stream=True`` so the orchestrator can forward
      tokens to the UI as they arrive.
    * Graceful degradation on transport or model errors: never raise; yield
      a user-visible fallback message instead.
    """

    @abstractmethod
    def generate_stream(
        self, question: str, chunks: list[Chunk]
    ) -> Iterator[str]:
        """Stream the LLM answer token-by-token.

        Implementations must not raise on backend errors — every failure
        mode should be surfaced as a final yielded fallback string so the
        UI can render *something* and the source chunks are never lost.

        Args:
            question: User question in Persian (already normalised by the
                orchestrator).
            chunks:   Retrieved chunks ordered most-relevant-first.  The
                generator decides which prefix actually reaches the prompt.

        Yields:
            Successive fragments of the answer text.  Callers concatenate
            them in order to obtain the full response.
        """
        raise NotImplementedError
