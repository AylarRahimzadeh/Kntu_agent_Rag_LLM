"""ChromaDBStore ``where`` normalisation.

ChromaDB accepts exactly **one** top-level key per ``where``.  Passing
``{"corpus": "phase3", "build_id": "phase3-v1"}`` raises
``Expected where to have exactly one operator``; ``chunks_status`` swallowed
that error and reported ``phase3_count=0`` for a perfectly good index.

``chromadb`` is stubbed (same approach as ``test_chroma_list_fields.py``) so the
store can be exercised without the real dependency.
"""
from __future__ import annotations

import sys
import types

if "chromadb" not in sys.modules:
    _stub = types.ModuleType("chromadb")
    _stub.PersistentClient = object  # never instantiated here
    sys.modules["chromadb"] = _stub

import numpy as np  # noqa: E402

from modules.vector_store.chroma_store import ChromaDBStore  # noqa: E402


class _Recorder:
    """Minimal stand-in for a ChromaDB collection."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def count(self) -> int:
        return 7

    def get(self, **kwargs):
        self.calls.append(("get", kwargs))
        return {"ids": ["a", "b"], "documents": ["", ""], "metadatas": [{}, {}]}

    def query(self, **kwargs):
        self.calls.append(("query", kwargs))
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}


def _store(collection=None) -> ChromaDBStore:
    store = object.__new__(ChromaDBStore)
    store._collection = collection or _Recorder()
    store._token_fn = lambda text: 1  # noqa: ARG005
    return store


def test_single_key_filter_is_passed_through():
    assert ChromaDBStore.normalize_where({"corpus": "phase3"}) == {"corpus": "phase3"}


def test_multi_key_filter_becomes_and():
    assert ChromaDBStore.normalize_where(
        {"corpus": "phase3", "build_id": "phase3-v1"}
    ) == {"$and": [{"corpus": "phase3"}, {"build_id": "phase3-v1"}]}


def test_existing_and_and_empty_filters_are_untouched():
    where = {"$and": [{"corpus": "phase3"}, {"build_id": "phase3-v1"}]}
    assert ChromaDBStore.normalize_where(where) == where
    assert ChromaDBStore.normalize_where(None) is None
    assert ChromaDBStore.normalize_where({}) is None


def test_count_filtered_uses_and_for_two_keys():
    collection = _Recorder()
    store = _store(collection)

    assert store.count_filtered({"corpus": "phase3", "build_id": "phase3-v1"}) == 2
    assert collection.calls == [
        (
            "get",
            {
                "where": {
                    "$and": [
                        {"corpus": "phase3"},
                        {"build_id": "phase3-v1"},
                    ]
                },
                "include": ["metadatas"],
            },
        )
    ]


def test_count_filtered_without_filters_uses_count():
    collection = _Recorder()
    store = _store(collection)

    assert store.count_filtered(None) == 7
    assert collection.calls == []


def test_all_chunks_and_search_normalise_filters():
    collection = _Recorder()
    store = _store(collection)
    filters = {"status": "current", "degree_all": True}

    store.all_chunks(filters)
    store.search(np.zeros(4, dtype=np.float32), top_k=1, filters=filters)

    assert collection.calls[0][1]["where"] == {
        "$and": [{"status": "current"}, {"degree_all": True}]
    }
    assert collection.calls[1][1]["where"] == {
        "$and": [{"status": "current"}, {"degree_all": True}]
    }
