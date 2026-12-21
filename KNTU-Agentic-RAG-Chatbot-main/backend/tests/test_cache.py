# -*- coding: utf-8 -*-
"""#1: short-lived /search and condensation caches.

No network is touched: ``_post_json`` / ``_chat`` are replaced with counting
fakes. Tests cover hit/miss, TTL expiry, LRU eviction, deep-copy isolation,
cache invalidation on settings/document mutations and the disabled switch.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from agentic_v2 import pipeline  # noqa: E402
from services import cache as cache_mod  # noqa: E402
from services import rag_remote  # noqa: E402
from services.cache import MISS, TTLCache  # noqa: E402


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(config, "RAG_REMOTE_URL", "http://engine.test")
    monkeypatch.setattr(config, "RAG_SEARCH_CACHE_ENABLED", True)
    monkeypatch.setattr(config, "RAG_SEARCH_CACHE_TTL_SECONDS", 60.0)
    monkeypatch.setattr(config, "RAG_SEARCH_CACHE_MAX_ENTRIES", 256)
    monkeypatch.setattr(config, "CONDENSE_CACHE_ENABLED", True)
    monkeypatch.setattr(config, "CONDENSE_CACHE_TTL_SECONDS", 300.0)
    monkeypatch.setattr(config, "CONDENSE_CACHE_MAX_ENTRIES", 128)
    rag_remote.clear_search_cache()
    pipeline.clear_condense_cache()
    yield
    rag_remote.clear_search_cache()
    pipeline.clear_condense_cache()


def test_ttl_cache_expires_and_evicts_lru():
    now = [100.0]
    cache = TTLCache(ttl_seconds=10.0, max_entries=2, clock=lambda: now[0])
    assert cache.get("a") is MISS
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a") == 1  # touch a -> b becomes LRU
    cache.set("c", 3)
    assert cache.get("b") is MISS
    assert cache.get("a") == 1 and cache.get("c") == 3
    now[0] += 11.0
    assert cache.get("a") is MISS
    stats = cache.stats()
    assert stats["expirations"] >= 1


def test_search_cache_hit_miss_and_deep_copy(monkeypatch):
    calls = []

    async def fake_post(path, payload):
        calls.append((path, payload))
        return {"sources": [{"excerpt": "متن", "score": 0.9}], "boot_id": "b1"}

    monkeypatch.setattr(rag_remote, "_post_json", fake_post)

    first = asyncio.run(rag_remote.search("سؤال تکراری", top_k=3))
    first["sources"][0]["score"] = 0.0  # caller mutation must not poison cache
    second = asyncio.run(rag_remote.search("  سؤال تکراری  ", top_k=3))
    assert len(calls) == 1
    assert second["sources"][0]["score"] == 0.9

    # A different payload is a different key.
    asyncio.run(rag_remote.search("سؤال دیگر", top_k=3))
    asyncio.run(rag_remote.search("سؤال تکراری", top_k=5))
    assert len(calls) == 3


def test_search_cache_ttl_expiry(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(cache_mod.time, "monotonic", lambda: now[0])
    calls = []

    async def fake_post(path, payload):
        calls.append(payload)
        return {"sources": []}

    monkeypatch.setattr(rag_remote, "_post_json", fake_post)
    asyncio.run(rag_remote.search("q"))
    asyncio.run(rag_remote.search("q"))
    assert len(calls) == 1
    now[0] += 61.0
    asyncio.run(rag_remote.search("q"))
    assert len(calls) == 2


def test_search_cache_disabled(monkeypatch):
    monkeypatch.setattr(config, "RAG_SEARCH_CACHE_ENABLED", False)
    calls = []

    async def fake_post(path, payload):
        calls.append(payload)
        return {"sources": []}

    monkeypatch.setattr(rag_remote, "_post_json", fake_post)
    asyncio.run(rag_remote.search("q"))
    asyncio.run(rag_remote.search("q"))
    assert len(calls) == 2
    assert rag_remote.search_cache_stats()["enabled"] is False


def test_settings_and_document_mutations_invalidate_search_cache(monkeypatch):
    calls = []

    async def fake_post(path, payload):
        calls.append(payload)
        return {"sources": []}

    monkeypatch.setattr(rag_remote, "_post_json", fake_post)
    monkeypatch.setattr(rag_remote, "_send", lambda *a, **k: {"ok": True})

    asyncio.run(rag_remote.search("q"))
    asyncio.run(rag_remote.search("q"))
    assert len(calls) == 1

    rag_remote.put_settings({"temperature": 0})
    asyncio.run(rag_remote.search("q"))
    assert len(calls) == 2

    rag_remote.index_document("doc.md", "متن")
    asyncio.run(rag_remote.search("q"))
    assert len(calls) == 3

    rag_remote.delete_document("doc-id")
    asyncio.run(rag_remote.search("q"))
    assert len(calls) == 4

    rag_remote.reindex()
    asyncio.run(rag_remote.search("q"))
    assert len(calls) == 5

    rag_remote.reset_settings()
    asyncio.run(rag_remote.search("q"))
    assert len(calls) == 6


def test_condense_cache_hits_only_identical_prompt(monkeypatch):
    calls = []

    async def fake_chat(messages, **kwargs):
        calls.append(messages[0]["content"])
        return "پرسش مستقل"

    monkeypatch.setattr(pipeline, "_chat", fake_chat)
    history = [{"role": "user", "content": "سلام"}]
    first = asyncio.run(pipeline._condense("و بعد؟", history))
    second = asyncio.run(pipeline._condense("و بعد؟", history))
    assert first == second == "پرسش مستقل"
    assert len(calls) == 1

    # Different history -> different rendered prompt -> cache miss.
    asyncio.run(pipeline._condense("و بعد؟", history + [{"role": "assistant", "content": "x"}]))
    assert len(calls) == 2


def test_condense_failure_is_not_cached(monkeypatch):
    calls = []

    async def fake_chat(messages, **kwargs):
        calls.append(1)
        raise pipeline.GenerationUnavailable("down")

    monkeypatch.setattr(pipeline, "_chat", fake_chat)
    history = [{"role": "user", "content": "سلام"}]
    assert asyncio.run(pipeline._condense("سؤال", history)) is None
    assert asyncio.run(pipeline._condense("سؤال", history)) is None
    assert len(calls) == 2
