"""D1: ``rerank=False`` skips the engine-side cross-encoder.

The agentic client retrieves both arms without engine reranking, dedupes, and
sends ONE batched ``/rerank``.  These tests pin that behaviour at the two engine
layers (orchestrator and manager) without loading any model.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.models.document import Chunk  # noqa: E402
from pipeline.rag_orchestrator import RAGOrchestrator  # noqa: E402
from serving.engine_manager import EngineManager  # noqa: E402
from utils.rwlock import ReadWriteLock  # noqa: E402


def _chunks(count: int) -> list[Chunk]:
    return [
        Chunk(
            chunk_id=f"c{i}",
            doc_id=f"doc{i}",
            text=f"متن {i}",
            hierarchy_path=f"سند > ماده {i}",
            level=0,
            metadata={"regulation_title": "شیوه‌نامه", "status": "current"},
            vector_text=f"متن {i}",
        )
        for i in range(count)
    ]


class _Ingestion:
    @staticmethod
    def normalize_text(text: str) -> str:
        return text


class _Retriever:
    def __init__(self, count: int = 10) -> None:
        self.count = count
        self.calls: list[int] = []

    def retrieve(self, question, top_k=5, filters=None):
        self.calls.append(int(top_k))
        return _chunks(self.count)


class _Reranker:
    def __init__(self) -> None:
        self.calls = 0

    def rerank(self, question, chunks):
        self.calls += 1
        return list(chunks)


def _orchestrator(reranker):
    return RAGOrchestrator(
        ingestion_pipeline=_Ingestion(),
        chunker=None,
        embedder=None,
        vector_store=None,
        retriever=_Retriever(),
        reranker=reranker,
    )


def test_orchestrator_reranks_by_default():
    reranker = _Reranker()
    orch = _orchestrator(reranker)

    result = orch.search("سوال", top_k=4)

    assert reranker.calls == 1
    assert len(result) == 4


def test_orchestrator_skips_reranker_when_disabled():
    reranker = _Reranker()
    orch = _orchestrator(reranker)

    result = orch.search("سوال", top_k=4, rerank=False)

    assert reranker.calls == 0
    assert len(result) == 4  # still truncated to top_k
    # No over-retrieval when the reranker will not run.
    assert orch._retriever.calls == [4]  # noqa: SLF001


class _FakeOrch:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def search(self, question, top_k=5, retrieve_k=None, filters=None, rerank=True):
        self.calls.append(
            {"top_k": top_k, "retrieve_k": retrieve_k, "rerank": rerank}
        )
        return _chunks(3)


def _manager(orch, *, reranker=object(), rerank_enabled=True):
    manager = object.__new__(EngineManager)
    manager._lock = ReadWriteLock(max_readers=2)
    manager._orch = orch
    manager._reranker = reranker
    manager._settings = {
        "rerank_enabled": rerank_enabled,
        "retrieval_top_k": 8,
        "rerank_top_k": 5,
    }
    manager._doc_names = {}
    manager._boot_id = "test-boot"
    manager._reranker_score_type = "prob"
    return manager


def test_manager_passes_rerank_false_and_labels_sources():
    orch = _FakeOrch()
    manager = _manager(orch)

    payload = manager.search("سوال", top_k=6, rerank=False)

    assert orch.calls == [{"top_k": 6, "retrieve_k": 6, "rerank": False}]
    assert payload["reranked"] is False
    assert len(payload["sources"]) == 3
    assert {s["retriever"] for s in payload["sources"]} == {"hybrid"}


def test_manager_defaults_to_the_admin_setting():
    orch = _FakeOrch()
    manager = _manager(orch)

    payload = manager.search("سوال")

    assert orch.calls[0]["rerank"] is True
    assert orch.calls[0]["retrieve_k"] == 8  # retrieval_top_k
    assert payload["reranked"] is True
    assert {s["retriever"] for s in payload["sources"]} == {"rerank"}


def test_manager_honours_rerank_disabled_setting():
    orch = _FakeOrch()
    manager = _manager(orch, rerank_enabled=False)

    payload = manager.search("سوال")

    assert orch.calls == [{"top_k": 8, "retrieve_k": 8, "rerank": False}]
    assert payload["reranked"] is False
