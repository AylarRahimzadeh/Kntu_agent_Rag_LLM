"""Multi-turn Retrieval & Fusion Systems S0–S5 (Roadmap §Phase 4.3).

Per Roadmap §Phase 4.3:
| ID | System | Query Formulation & Fusion |
|----|--------|----------------------------|
| S0 | Raw message only | q_raw only, no condensation call, standard single-query retrieval |
| S1 | Condensed query only | q_cond only (α = 0), standalone rewritten query |
| S2 | Concatenated query | q_concat = [History] + [Question], single concatenated query |
| S3 | Dual retrieval + RRF | Dual search (q_raw & q_cond), union fused with standard RRF (κ=60), no cross-encoder |
| S4 | Anchored Cross-Reranking | Dual search, union, scored against both: S = α·σ_raw + (1-α)·σ_cond (α=0.6, ε=0.02) |
| S5 | CW-RRF fallback | Dual search, union, confidence-weighted RRF: w_r/(κ+rank_a) + w_c/(κ+rank_b) (0.6 / 0.4) |
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from evaluation.cache.score_cache import FusionSweeper


@dataclass
class TurnQueryBundle:
    """Input representation of a multi-turn conversation turn."""

    dialogue_id: str
    turn: int
    raw_question: str
    history_turns: List[Dict[str, str]]
    condensed_question: str
    gold_node_ids: List[str] = field(default_factory=list)

    def format_concat_query(self, max_history_turns: int = 4) -> str:
        """Formulate S2 concatenated query: history context + current message."""
        recent = self.history_turns[-max_history_turns:] if self.history_turns else []
        hist_parts = []
        for msg in recent:
            role = "کاربر" if msg.get("role") == "user" else "پاسخ"
            content = msg.get("content", "").strip()
            hist_parts.append(f"{role}: {content}")
        hist_text = " \n ".join(hist_parts)
        if hist_text:
            return f"{hist_text} \n پرسش فعلی: {self.raw_question}"
        return self.raw_question


class BaseFusionSystem:
    """Base contract for multi-turn query formation and fusion systems."""

    system_id: str
    description: str

    def get_queries(self, turn: TurnQueryBundle) -> Dict[str, str]:
        """Return the search queries used by this system."""
        raise NotImplementedError

    def fuse_and_rank(
        self,
        turn: TurnQueryBundle,
        raw_candidates: List[Dict[str, Any]],
        cond_candidates: Optional[List[Dict[str, Any]]] = None,
        sigma_raw: Optional[Dict[str, float]] = None,
        sigma_cond: Optional[Dict[str, float]] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Rank candidates according to the system's fusion policy."""
        raise NotImplementedError


class SystemS0_RawOnly(BaseFusionSystem):
    """S0: Raw message only (no history or condensation used)."""

    system_id = "S0"
    description = "Raw message only (no condensation, baseline)"

    def get_queries(self, turn: TurnQueryBundle) -> Dict[str, str]:
        return {"raw": turn.raw_question}

    def fuse_and_rank(
        self,
        turn: TurnQueryBundle,
        raw_candidates: List[Dict[str, Any]],
        cond_candidates: Optional[List[Dict[str, Any]]] = None,
        sigma_raw: Optional[Dict[str, float]] = None,
        sigma_cond: Optional[Dict[str, float]] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        # If cross-encoder scores are available, sort by sigma_raw, else by first-stage score
        scored = []
        for c in raw_candidates:
            cid = str(c["chunk_id"])
            s = (sigma_raw or {}).get(cid, float(c.get("score") or 0.0))
            scored.append({**c, "fused_score": s})
        scored.sort(key=lambda x: -x["fused_score"])
        return scored[:top_k]


class SystemS1_CondensedOnly(BaseFusionSystem):
    """S1: Condensed query only (pure LLM rewrite, α = 0)."""

    system_id = "S1"
    description = "Condensed query only (alpha = 0)"

    def get_queries(self, turn: TurnQueryBundle) -> Dict[str, str]:
        return {"condensed": turn.condensed_question}

    def fuse_and_rank(
        self,
        turn: TurnQueryBundle,
        raw_candidates: List[Dict[str, Any]],
        cond_candidates: Optional[List[Dict[str, Any]]] = None,
        sigma_raw: Optional[Dict[str, float]] = None,
        sigma_cond: Optional[Dict[str, float]] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        candidates = cond_candidates if cond_candidates is not None else raw_candidates
        scored = []
        for c in candidates:
            cid = str(c["chunk_id"])
            s = (sigma_cond or {}).get(cid, float(c.get("score") or 0.0))
            scored.append({**c, "fused_score": s})
        scored.sort(key=lambda x: -x["fused_score"])
        return scored[:top_k]


class SystemS2_ConcatHistory(BaseFusionSystem):
    """S2: History concatenated with the message as one single query."""

    system_id = "S2"
    description = "Concatenated history and current message"

    def __init__(self, history_window: int = 4) -> None:
        self.history_window = history_window

    def get_queries(self, turn: TurnQueryBundle) -> Dict[str, str]:
        return {"concat": turn.format_concat_query(self.history_window)}

    def fuse_and_rank(
        self,
        turn: TurnQueryBundle,
        raw_candidates: List[Dict[str, Any]],
        cond_candidates: Optional[List[Dict[str, Any]]] = None,
        sigma_raw: Optional[Dict[str, float]] = None,
        sigma_cond: Optional[Dict[str, float]] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        scored = []
        for c in raw_candidates:
            s = float(c.get("score") or 0.0)
            scored.append({**c, "fused_score": s})
        scored.sort(key=lambda x: -x["fused_score"])
        return scored[:top_k]


class SystemS3_DualRankRRF(BaseFusionSystem):
    """S3: Dual retrieval, union fused by rank (RRF) with no cross-encoder re-scoring."""

    system_id = "S3"
    description = "Dual retrieval with standard RRF (kappa=60, no cross-encoder)"

    def __init__(self, kappa: int = 60) -> None:
        self.kappa = kappa

    def get_queries(self, turn: TurnQueryBundle) -> Dict[str, str]:
        return {"raw": turn.raw_question, "condensed": turn.condensed_question}

    def fuse_and_rank(
        self,
        turn: TurnQueryBundle,
        raw_candidates: List[Dict[str, Any]],
        cond_candidates: Optional[List[Dict[str, Any]]] = None,
        sigma_raw: Optional[Dict[str, float]] = None,
        sigma_cond: Optional[Dict[str, float]] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        union_pool = _build_union_pool(raw_candidates, cond_candidates or [])
        return FusionSweeper.simulate_standard_rrf(union_pool, kappa=self.kappa, top_k=top_k)


class SystemS4_AnchoredCrossRerank(BaseFusionSystem):
    """S4: Anchored Cross-Reranking (α = 0.6, ε = 0.02). Primary proposed system."""

    system_id = "S4"
    description = "Anchored Cross-Reranking (alpha=0.6, epsilon=0.02)"

    def __init__(self, alpha: float = 0.6, epsilon: float = 0.02) -> None:
        self.alpha = alpha
        self.epsilon = epsilon

    def get_queries(self, turn: TurnQueryBundle) -> Dict[str, str]:
        return {"raw": turn.raw_question, "condensed": turn.condensed_question}

    def fuse_and_rank(
        self,
        turn: TurnQueryBundle,
        raw_candidates: List[Dict[str, Any]],
        cond_candidates: Optional[List[Dict[str, Any]]] = None,
        sigma_raw: Optional[Dict[str, float]] = None,
        sigma_cond: Optional[Dict[str, float]] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        union_pool = _build_union_pool(raw_candidates, cond_candidates or [])
        return FusionSweeper.simulate_anchored_rerank(
            candidates=union_pool,
            sigma_raw=sigma_raw or {},
            sigma_cond=sigma_cond or {},
            alpha=self.alpha,
            epsilon=self.epsilon,
            top_k=top_k,
        )


class SystemS5_CWRRFFallback(BaseFusionSystem):
    """S5: Confidence-Weighted RRF fallback (κ = 60, w_raw = 0.6, w_cond = 0.4)."""

    system_id = "S5"
    description = "Confidence-Weighted RRF fallback (w_raw=0.6, w_cond=0.4, kappa=60)"

    def __init__(self, w_raw: float = 0.6, w_cond: float = 0.4, kappa: int = 60) -> None:
        self.w_raw = w_raw
        self.w_cond = w_cond
        self.kappa = kappa

    def get_queries(self, turn: TurnQueryBundle) -> Dict[str, str]:
        return {"raw": turn.raw_question, "condensed": turn.condensed_question}

    def fuse_and_rank(
        self,
        turn: TurnQueryBundle,
        raw_candidates: List[Dict[str, Any]],
        cond_candidates: Optional[List[Dict[str, Any]]] = None,
        sigma_raw: Optional[Dict[str, float]] = None,
        sigma_cond: Optional[Dict[str, float]] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        union_pool = _build_union_pool(raw_candidates, cond_candidates or [])
        return FusionSweeper.simulate_cw_rrf(
            candidates=union_pool,
            w_raw=self.w_raw,
            w_cond=self.w_cond,
            kappa=self.kappa,
            top_k=top_k,
        )


def _build_union_pool(
    list_a: List[Dict[str, Any]],
    list_b: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Create a deduplicated candidate pool tracking rank_a and rank_b."""
    pool: List[Dict[str, Any]] = []
    index: Dict[str, int] = {}

    for rank, c in enumerate(list_a, start=1):
        cid = str(c.get("chunk_id", id(c)))
        if cid in index:
            continue
        index[cid] = len(pool)
        pool.append({**c, "chunk_id": cid, "rank_a": rank, "rank_b": None})

    for rank, c in enumerate(list_b, start=1):
        cid = str(c.get("chunk_id", id(c)))
        if cid in index:
            i = index[cid]
            pool[i]["rank_b"] = rank
        else:
            index[cid] = len(pool)
            pool.append({**c, "chunk_id": cid, "rank_a": None, "rank_b": rank})

    return pool


SYSTEMS_REGISTRY: Dict[str, type[BaseFusionSystem]] = {
    "S0": SystemS0_RawOnly,
    "S1": SystemS1_CondensedOnly,
    "S2": SystemS2_ConcatHistory,
    "S3": SystemS3_DualRankRRF,
    "S4": SystemS4_AnchoredCrossRerank,
    "S5": SystemS5_CWRRFFallback,
}
