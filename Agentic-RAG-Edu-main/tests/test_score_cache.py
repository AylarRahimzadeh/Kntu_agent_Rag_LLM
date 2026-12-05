"""Tests for QueryCondensationCache, RerankerScoreCache, and FusionSweeper (roadmap §4.2)."""
from __future__ import annotations

import tempfile
from pathlib import Path
import pytest

from evaluation.cache.score_cache import (
    FusionSweeper,
    QueryCondensationCache,
    RerankerScoreCache,
)


def test_condensation_cache_roundtrip():
    with tempfile.TemporaryDirectory() as tmpdir:
        cache_path = Path(tmpdir) / "condensation_cache.json"
        cache = QueryCondensationCache(cache_path)

        cache.set("mt001", 2, 4, "پرسش بازنویسی شده ۱", condenser_version="gemma_4b")
        assert cache.get("mt001", 2, 4, condenser_version="gemma_4b") == "پرسش بازنویسی شده ۱"
        assert cache.get("mt001", 2, 2, condenser_version="gemma_4b") is None

        cache.save()
        assert cache_path.exists()

        # Reload in a fresh instance
        reloaded = QueryCondensationCache(cache_path)
        assert len(reloaded) == 1
        assert reloaded.get("mt001", 2, 4, condenser_version="gemma_4b") == "پرسش بازنویسی شده ۱"


def test_reranker_score_cache_roundtrip():
    with tempfile.TemporaryDirectory() as tmpdir:
        cache_path = Path(tmpdir) / "reranker_cache.json"
        cache = RerankerScoreCache(cache_path)

        q1 = "شرایط تغییر رشته چیست؟"
        cid1 = "doc1-chunk-0001"
        cid2 = "doc1-chunk-0002"

        cache.set_score(q1, cid1, 0.854)
        cache.set_score(q1, cid2, 0.421)

        assert cache.get_score(q1, cid1) == 0.854
        assert cache.get_score(q1, cid2) == 0.421
        assert cache.get_score(q1, "nonexistent") is None

        batch = cache.get_scores_batch(q1, [cid1, cid2, "missing"])
        assert batch[cid1] == 0.854
        assert batch[cid2] == 0.421
        assert batch["missing"] is None

        cache.save()
        assert cache_path.exists()

        reloaded = RerankerScoreCache(cache_path)
        assert len(reloaded) == 2
        assert reloaded.get_score(q1, cid1) == 0.854


def test_fusion_sweeper_anchored():
    candidates = [
        {"chunk_id": "c1", "rank_a": 1, "rank_b": 2},
        {"chunk_id": "c2", "rank_a": 2, "rank_b": None},
        {"chunk_id": "c3", "rank_a": None, "rank_b": 1},
    ]
    sigma_raw = {"c1": 0.8, "c2": 0.7, "c3": 0.2}
    sigma_cond = {"c1": 0.6, "c2": 0.1, "c3": 0.9}

    # With alpha = 0.6:
    # c1: 0.6*0.8 + 0.4*0.6 = 0.48 + 0.24 = 0.72
    # c2: 0.6*0.7 + 0.4*0.1 = 0.42 + 0.04 = 0.46
    # c3: 0.6*0.2 + 0.4*0.9 = 0.12 + 0.36 = 0.48
    results = FusionSweeper.simulate_anchored_rerank(
        candidates, sigma_raw, sigma_cond, alpha=0.6, epsilon=0.02, top_k=3
    )

    assert len(results) == 3
    assert results[0]["chunk_id"] == "c1"
    assert round(results[0]["fused_score"], 2) == 0.72
    assert results[1]["chunk_id"] == "c3"
    assert round(results[1]["fused_score"], 2) == 0.48


def test_fusion_sweeper_rrf():
    candidates = [
        {"chunk_id": "c1", "rank_a": 1, "rank_b": 2},
        {"chunk_id": "c2", "rank_a": 2, "rank_b": None},
    ]
    results = FusionSweeper.simulate_cw_rrf(
        candidates, w_raw=0.6, w_cond=0.4, kappa=60, top_k=2
    )
    assert len(results) == 2
    # c1 has both ranks -> score is higher than c2
    assert results[0]["chunk_id"] == "c1"
    assert results[0]["fused_score"] > results[1]["fused_score"]
