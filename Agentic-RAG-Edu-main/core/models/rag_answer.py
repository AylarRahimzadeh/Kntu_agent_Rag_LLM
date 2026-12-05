from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from core.models.document import Chunk


@dataclass
class StreamedRAGAnswer:
    """Result of :meth:`RAGOrchestrator.ask`.

    Carries the streaming LLM answer alongside the source chunks the answer
    was grounded on, so the UI can render text progressively while showing
    the supporting documents in a side panel.

    The two fields are independent: ``sources`` is fully populated at the
    moment ``ask`` returns, whereas ``stream`` produces text only as the
    consumer iterates it.  This split keeps the citation panel responsive
    even before the first token of the answer arrives.

    Attributes:
        stream:  Iterator yielding answer fragments in order.  Concatenate
            to obtain the full text.  Already wrapped with the generator's
            graceful-degradation logic, so iteration never raises on a
            backend failure — the iterator simply yields a Persian error
            message and terminates cleanly.
        sources: Retrieved chunks ordered most-relevant-first, exactly as
            returned by :meth:`RAGOrchestrator.search`.  Includes every
            candidate, not only the prefix that fit in the prompt budget.
    """

    stream: Iterator[str]
    sources: list[Chunk]
