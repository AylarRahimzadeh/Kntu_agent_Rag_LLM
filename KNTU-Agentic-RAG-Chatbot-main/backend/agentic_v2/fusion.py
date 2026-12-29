# -*- coding: utf-8 -*-
"""
Agentic v2 — dual-retrieval fusion (pure functions, offline-testable).

Implements the approved design:
    * Anchored Cross-Reranking:  S(c) = α·σ_r(c) + (1−α)·σ_c(c)
      with α = 0.6 anchoring on the RAW question (ground truth of intent).
      Emergent adaptivity: when the raw question is referentially empty its
      score field is flat and the condensed component decides; when it is
      informative it dominates and condensation drift cannot override it.
    * CW-RRF fallback (rank-only, no cross-scoring needed) when the engine's
      /rerank endpoint is unavailable:
      S'(c) = w_r/(κ+rank_A(c)) + w_c/(κ+rank_B(c)),  κ=60 (Cormack et al. —
      the same constant the engine's dense+sparse fusion uses).
    * Evidence-rich selection: final = top-rerank_k from the sorted evidence
      pool.  The earlier τ floor was intentionally removed because it starved
      the policy model of useful context in real chats; rerank_k is now the
      only final cap.
    * Consensus tie-break: near-equal scores prefer the chunk BOTH searches
      found (provenance count), then the better first-stage rank.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Tuple

# Anchor weight on the raw question (ablatable: {0, 0.5, 0.6, 0.7, 1}).
ALPHA = 0.6
# Deprecated quality-floor constant.
# Kept as 0.0 for backward compatibility with call sites that still compare
# against fusion.TAU (e.g. the single-arm path in pipeline.py). With [0,1]
# calibrated scores, TAU=0.0 is a no-op and lets the selector fill rerank_k.
TAU = 0.0
# RRF smoothing constant — consistent with the engine's hybrid fusion.
KAPPA = 60
# CW-RRF weights mirror the anchor (raw-first).
W_RAW, W_CONDENSED = 0.6, 0.4
# Near-tie window for the consensus tie-break.
EPSILON = 0.02


def _identity(source: Dict[str, Any]) -> str:
    """Stable chunk identity: engine chunk_id when present, else a content key."""
    cid = source.get("chunk_id")
    if cid:
        return str(cid)
    digest = hashlib.md5(
        (source.get("excerpt") or "")[:200].encode("utf-8")
    ).hexdigest()[:12]
    return "{}|{}|{}".format(source.get("doc_name"), source.get("node_path"), digest)


def dedupe(
    primary: List[Dict[str, Any]], secondary: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Union of the two ranked lists with per-chunk provenance annotations.

    Returns ``(pool, annotations)`` where ``annotations[i]`` carries::
        {"rank_a": 1-based rank in list A or None,
         "rank_b": ... or None,
         "provenance": 1 or 2,
         "own_score": the chunk's best available first-stage score}
    Order: list-A chunks first (raw-question anchored), then B-only extras.
    """
    pool: List[Dict[str, Any]] = []
    ann: List[Dict[str, Any]] = []
    index: Dict[str, int] = {}

    for rank, src in enumerate(primary or [], start=1):
        key = _identity(src)
        if key in index:
            continue
        index[key] = len(pool)
        pool.append(src)
        ann.append(
            {
                "rank_a": rank,
                "rank_b": None,
                "provenance": 1,
                "own_score": float(src.get("score") or 0.0),
            }
        )

    for rank, src in enumerate(secondary or [], start=1):
        key = _identity(src)
        if key in index:
            i = index[key]
            ann[i]["rank_b"] = ann[i]["rank_b"] or rank
            ann[i]["provenance"] = 2
            ann[i]["own_score"] = max(
                ann[i]["own_score"], float(src.get("score") or 0.0)
            )
            continue
        index[key] = len(pool)
        pool.append(src)
        ann.append(
            {
                "rank_a": None,
                "rank_b": rank,
                "provenance": 1,
                "own_score": float(src.get("score") or 0.0),
            }
        )

    return pool, ann


def anchored_select(
    pool: List[Dict[str, Any]],
    ann: List[Dict[str, Any]],
    sigma_raw: List[float],
    sigma_condensed: List[float],
    rerank_k: int,
    *,
    alpha: float = ALPHA,
    tau: float = TAU,
    boosts: List[float] | None = None,
    dedup_mode: str = "none",
) -> List[Dict[str, Any]]:
    """Anchored Cross-Reranking selection (the primary fusion level).

    ``sigma_raw``/``sigma_condensed`` are the [0,1]-calibrated cross-encoder
    scores of every pool chunk against the raw / condensed query. Returns the
    top ``rerank_k`` selected sources (score field updated to the fused S).

    ``tau`` is accepted for API compatibility but intentionally ignored: the V2
    policy model now receives the full rerank_k evidence budget instead of being
    starved by an aggressive quality floor.  ``boosts`` (Phase 2, optional)
    adds a per-pool node-intent bonus before sorting; ``dedup_mode`` optionally
    collapses exact duplicate excerpt/path sources while filling ``rerank_k``.
    """
    scored = []
    for i, src in enumerate(pool):
        base = alpha * float(sigma_raw[i]) + (1.0 - alpha) * float(sigma_condensed[i])
        boost = float(boosts[i]) if boosts is not None and i < len(boosts) else 0.0
        scored.append((base + boost, base, boost, i, src))

    # Consensus tie-break inside near-equal score windows: provenance count,
    # then the better (lower) first-stage rank in list A.
    def sort_key(item):
        s, _base, _boost, i, _src = item
        return (
            -round(s / EPSILON),  # score bucket (descending)
            -ann[i]["provenance"],  # both-lists first
            ann[i]["rank_a"] if ann[i]["rank_a"] is not None else 10_000,
        )

    scored.sort(key=sort_key)
    selected = []
    limit = max(1, int(rerank_k))
    seen = set()
    for s, base, boost, i, src in scored:
        if dedup_mode and dedup_mode != "none":
            from services import node_rerank
            keys = []
            if dedup_mode in ("text", "both"):
                keys.append(("t", node_rerank.dedup_key(src, by_path=False)))
            if dedup_mode in ("path", "both"):
                keys.append(("p", node_rerank.dedup_key(src, by_path=True)))
            if any(key in seen for key in keys):
                continue
            for key in keys:
                seen.add(key)
        out = dict(src)
        out["score"] = round(min(1.0, max(0.0, s)), 3)
        out["rerank_score"] = round(min(1.0, max(0.0, base)), 4)
        if boosts is not None and i < len(boosts):
            out["node_boost"] = round(boost, 4)
        selected.append(out)
        if len(selected) >= limit:
            break
    return selected


def rrf_select(
    pool: List[Dict[str, Any]],
    ann: List[Dict[str, Any]],
    rerank_k: int,
    *,
    w_raw: float = W_RAW,
    w_condensed: float = W_CONDENSED,
    kappa: int = KAPPA,
    tau: float = TAU,
) -> List[Dict[str, Any]]:
    """CW-RRF fallback (rank-only) when cross-scoring is unavailable.

    ``tau`` is accepted for API compatibility but intentionally ignored here as
    well. RRF values themselves are not calibrated, so the fallback now simply
    returns the top ``rerank_k`` rank-fused chunks. Displayed scores stay the
    chunks' own reranker scores.
    """
    scored = []
    for i, src in enumerate(pool):
        s = 0.0
        if ann[i]["rank_a"] is not None:
            s += w_raw / (kappa + ann[i]["rank_a"])
        if ann[i]["rank_b"] is not None:
            s += w_condensed / (kappa + ann[i]["rank_b"])
        scored.append((s, i, src))

    scored.sort(key=lambda t: (-t[0], t[1]))
    selected = []
    limit = max(1, int(rerank_k))
    for _s, _i, src in scored[:limit]:
        selected.append(dict(src))
    return selected
