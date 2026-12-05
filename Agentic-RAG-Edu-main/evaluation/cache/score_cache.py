"""Artifact Caching for Multi-turn Sweeps (Roadmap §Phase 4.2).

Per Roadmap §4.2:
  - QueryCondensationCache: Caches condensed queries keyed by
    ``(dialogue_id, turn, history_window, condenser_version)`` at temperature 0.
    Ensures every candidate system is evaluated on identical rewritten queries.
  - RerankerScoreCache: Caches cross-encoder reranker scores keyed by
    ``(query_text, chunk_id)``.  Since fusion relies only on σ_raw(c) and σ_cond(c),
    sweeping α, ε, κ, and weights w_raw/w_cond becomes pure in-memory CPU arithmetic
    without repeating expensive GPU/API inference calls.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


class QueryCondensationCache:
    """Persistent key-value cache for LLM query condensations."""

    def __init__(self, cache_file: Optional[Path | str] = None) -> None:
        self._cache_file = Path(cache_file) if cache_file else None
        self._store: Dict[str, str] = {}
        if self._cache_file and self._cache_file.exists():
            self.load(self._cache_file)

    @staticmethod
    def make_key(
        dialogue_id: str,
        turn: int,
        history_window: int,
        condenser_version: str = "v1",
    ) -> str:
        """Deterministic string key for a condensation entry."""
        return f"{dialogue_id}:t{turn}:w{history_window}:{condenser_version}"

    def get(
        self,
        dialogue_id: str,
        turn: int,
        history_window: int,
        condenser_version: str = "v1",
    ) -> Optional[str]:
        key = self.make_key(dialogue_id, turn, history_window, condenser_version)
        return self._store.get(key)

    def set(
        self,
        dialogue_id: str,
        turn: int,
        history_window: int,
        condensed_query: str,
        condenser_version: str = "v1",
    ) -> None:
        key = self.make_key(dialogue_id, turn, history_window, condenser_version)
        self._store[key] = condensed_query

    def save(self, filepath: Optional[Path | str] = None) -> None:
        target = Path(filepath) if filepath else self._cache_file
        if not target:
            raise ValueError("No filepath specified to save condensation cache.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(self._store, f, ensure_ascii=False, indent=2)

    def load(self, filepath: Path | str) -> None:
        target = Path(filepath)
        if not target.exists():
            return
        with open(target, "r", encoding="utf-8") as f:
            data = json.load(f)
            self._store.update(data)

    def __len__(self) -> int:
        return len(self._store)


class RerankerScoreCache:
    """Persistent key-value cache for Cross-Encoder reranker scores.

    Key: ``hash(query_text) + ":" + chunk_id``
    Value: float score in [0.0, 1.0]
    """

    def __init__(self, cache_file: Optional[Path | str] = None) -> None:
        self._cache_file = Path(cache_file) if cache_file else None
        self._store: Dict[str, float] = {}
        if self._cache_file and self._cache_file.exists():
            self.load(self._cache_file)

    @staticmethod
    def make_key(query_text: str, chunk_id: str) -> str:
        q_hash = hashlib.sha256(query_text.strip().encode("utf-8")).hexdigest()[:16]
        return f"{q_hash}:{chunk_id}"

    def get_score(self, query_text: str, chunk_id: str) -> Optional[float]:
        key = self.make_key(query_text, chunk_id)
        return self._store.get(key)

    def set_score(self, query_text: str, chunk_id: str, score: float) -> None:
        key = self.make_key(query_text, chunk_id)
        self._store[key] = round(float(score), 6)

    def get_scores_batch(
        self, query_text: str, chunk_ids: Sequence[str]
    ) -> Dict[str, Optional[float]]:
        return {cid: self.get_score(query_text, cid) for cid in chunk_ids}

    def set_scores_batch(
        self, query_text: str, scores_map: Dict[str, float]
    ) -> None:
        for cid, sc in scores_map.items():
            self.set_score(query_text, cid, sc)

    def save(self, filepath: Optional[Path | str] = None) -> None:
        target = Path(filepath) if filepath else self._cache_file
        if not target:
            raise ValueError("No filepath specified to save reranker cache.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(self._store, f, indent=2)

    def load(self, filepath: Path | str) -> None:
        target = Path(filepath)
        if not target.exists():
            return
        with open(target, "r", encoding="utf-8") as f:
            data = json.load(f)
            self._store.update({k: float(v) for k, v in data.items()})

    def __len__(self) -> int:
        return len(self._store)


class FusionSweeper:
    """Fast CPU simulator for sweeping multi-turn fusion parameters over cached scores.

    Given candidate chunk pools and cached cross-encoder scores (σ_raw, σ_cond),
    simulates S0–S5 ranking without repeating retrieval or reranking inference.
    """

    @staticmethod
    def simulate_anchored_rerank(
        candidates: List[Dict[str, Any]],
        sigma_raw: Dict[str, float],
        sigma_cond: Dict[str, float],
        alpha: float = 0.6,
        epsilon: float = 0.02,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Simulate S4: Anchored Cross-Reranking S(c) = α·σ_raw(c) + (1−α)·σ_cond(c).

        Candidates should contain:
          ``chunk_id``, ``rank_a`` (rank in raw search), ``rank_b`` (rank in condensed search)
        """
        scored = []
        for c in candidates:
            cid = str(c["chunk_id"])
            s_r = sigma_raw.get(cid, 0.0)
            s_c = sigma_cond.get(cid, 0.0)
            fused = alpha * s_r + (1.0 - alpha) * s_c
            provenance = 2 if (c.get("rank_a") is not None and c.get("rank_b") is not None) else 1
            rank_a = c.get("rank_a") if c.get("rank_a") is not None else 10_000
            scored.append({
                **c,
                "fused_score": fused,
                "sigma_raw": s_r,
                "sigma_cond": s_c,
                "provenance": provenance,
                "rank_a": rank_a,
            })

        # Consensus tie-break inside epsilon buckets
        def sort_key(item: Dict[str, Any]):
            bucket = -round(item["fused_score"] / epsilon) if epsilon > 0 else -item["fused_score"]
            return (bucket, -item["provenance"], item["rank_a"])

        scored.sort(key=sort_key)
        return scored[:top_k]

    @staticmethod
    def simulate_cw_rrf(
        candidates: List[Dict[str, Any]],
        w_raw: float = 0.6,
        w_cond: float = 0.4,
        kappa: int = 60,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Simulate S5: Confidence-Weighted RRF (no cross-scoring)."""
        scored = []
        for c in candidates:
            s = 0.0
            if c.get("rank_a") is not None:
                s += w_raw / (kappa + int(c["rank_a"]))
            if c.get("rank_b") is not None:
                s += w_cond / (kappa + int(c["rank_b"]))
            scored.append({**c, "fused_score": s})

        scored.sort(key=lambda x: -x["fused_score"])
        return scored[:top_k]

    @staticmethod
    def simulate_standard_rrf(
        candidates: List[Dict[str, Any]],
        kappa: int = 60,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Simulate S3: Dual retrieval union fused with standard RRF (equal weights 1.0/1.0)."""
        return FusionSweeper.simulate_cw_rrf(
            candidates, w_raw=1.0, w_cond=1.0, kappa=kappa, top_k=top_k
        )
