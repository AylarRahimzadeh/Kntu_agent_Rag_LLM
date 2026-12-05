"""Per-document removal: BM25 (HybridRetriever.remove_doc) + Chroma
(ChromaDBStore.delete_by_doc_id).

Both are the additive methods that back admin "delete document" on the web app.
Offline: hazm/rank-bm25/chromadb are never imported — instances are built via
__new__ and fed fakes.

Standalone: ``PYTHONPATH=. python tests/test_doc_removal.py`` (pytest optional).
"""

from __future__ import annotations

import logging
import sys
import types
from dataclasses import dataclass, field

# Stub chromadb so chroma_store imports offline (we bypass __init__ via __new__).
sys.modules.setdefault("chromadb", types.ModuleType("chromadb"))

import modules.retrieval.hybrid_retriever as hr
import modules.vector_store.chroma_store as cs


@dataclass
class _Chunk:
    chunk_id: str
    doc_id: str
    metadata: dict = field(default_factory=dict)


def _retriever(chunks):
    """HybridRetriever bypassing __init__, with no-op persistence."""
    r = hr.HybridRetriever.__new__(hr.HybridRetriever)
    r._logger = logging.getLogger("test")
    r._bm25_chunks = list(chunks)
    r._bm25_corpus = [[c.doc_id] for c in chunks]   # one fake token per chunk
    r._indexed_doc_ids = {c.doc_id for c in chunks}
    r._bm25 = object()                              # non-None sentinel
    r._persist_bm25 = lambda: None                  # don't touch disk
    return r


def test_remove_doc_filters_corpus_and_chunks():
    chunks = [_Chunk("a1", "docA"), _Chunk("a2", "docA"), _Chunk("b1", "docB")]
    r = _retriever(chunks)
    removed = r.remove_doc("docA")
    assert removed == 2
    assert [c.chunk_id for c in r._bm25_chunks] == ["b1"]
    assert r._bm25_corpus == [["docB"]]
    assert r._indexed_doc_ids == {"docB"}


def test_remove_doc_unknown_is_noop():
    chunks = [_Chunk("b1", "docB")]
    r = _retriever(chunks)
    assert r.remove_doc("docMISSING") == 0
    assert len(r._bm25_chunks) == 1


def test_remove_last_doc_sets_index_none():
    chunks = [_Chunk("b1", "docB")]
    r = _retriever(chunks)
    r.remove_doc("docB")
    assert r._bm25_chunks == [] and r._bm25 is None


class _FakeCollection:
    """Counts down on delete(where=...) to emulate Chroma's metadata delete."""

    def __init__(self, count):
        self._count = count
        self.deleted_where = None

    def count(self):
        return self._count

    def delete(self, where=None, ids=None):
        self.deleted_where = where
        # emulate removing 3 chunks for the matched doc
        if where is not None:
            self._count -= 3


def _store(count):
    s = cs.ChromaDBStore.__new__(cs.ChromaDBStore)
    s._logger = logging.getLogger("test")
    s._collection = _FakeCollection(count)
    return s


def test_delete_by_doc_id_returns_delta_and_filters():
    s = _store(10)
    removed = s.delete_by_doc_id("docX")
    assert removed == 3
    assert s._collection.deleted_where == {"doc_id": "docX"}
    assert s._collection.count() == 7


if __name__ == "__main__":  # standalone runner
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
            passed += 1
        except AssertionError as exc:
            print(f"  FAIL  {t.__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
