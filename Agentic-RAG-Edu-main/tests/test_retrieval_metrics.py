"""Tests for evaluation.metrics.retrieval_metrics.

A single synthetic, fully hand-computable ranking drives the per-query metric
assertions; the rest cover the edge cases (perfect / miss / fewer-than-k),
macro aggregation, per-category breakdown, and exclusion of ``negative``
queries.  No numpy, no retriever, no database — pure data in, numbers out.

The driving sample ``_sample_a`` (a 2-node, multi-hop-style query):

    gold = {n1, n2},  total_relevant_chunks (|R|) = 3
    ranked retrieved chunks (covered_node_ids):
        rank 1: {n1, x}   -> relevant
        rank 2: {y}       -> not relevant
        rank 3: {n2}      -> relevant
        rank 4: {x, y}    -> not relevant
        rank 5: {n1}      -> relevant
"""
from __future__ import annotations

import math

from evaluation.metrics.retrieval_metrics import (
    QuerySample,
    evaluate,
    evaluate_by_category,
    evaluate_full,
    hit_at_k,
    mrr,
    ndcg_at_k,
    precision_chunk,
    precision_node,
    recall_chunk,
    recall_node,
)


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def _sample_a() -> QuerySample:
    return QuerySample(
        retrieved=[{"n1", "x"}, {"y"}, {"n2"}, {"x", "y"}, {"n1"}],
        gold={"n1", "n2"},
        total_relevant_chunks=3,
        category="multi_hop",
        query_id="qA",
    )


# -- node-level recall (headline) ------------------------------------------

def test_recall_node():
    s = _sample_a()
    assert _close(recall_node(s, 1), 0.5)   # top1 covers {n1} of {n1,n2}
    assert _close(recall_node(s, 3), 1.0)   # top3 covers both
    assert _close(recall_node(s, 5), 1.0)


# -- node-level precision (logged) -----------------------------------------

def test_precision_node():
    s = _sample_a()
    assert _close(precision_node(s, 1), 0.5)        # gold {n1} / nodes {n1,x}
    assert _close(precision_node(s, 3), 2 / 4)      # {n1,n2} / {n1,x,y,n2}


# -- chunk-level precision (headline) --------------------------------------

def test_precision_chunk():
    s = _sample_a()
    assert _close(precision_chunk(s, 1), 1.0)       # 1 relevant / 1
    assert _close(precision_chunk(s, 3), 2 / 3)     # ranks 1,3 relevant / 3
    assert _close(precision_chunk(s, 5), 3 / 5)


# -- chunk-level recall (logged; |R| denominator) --------------------------

def test_recall_chunk():
    s = _sample_a()
    assert _close(recall_chunk(s, 1), 1 / 3)
    assert _close(recall_chunk(s, 3), 2 / 3)
    assert _close(recall_chunk(s, 5), 3 / 3)


# -- hit / mrr -------------------------------------------------------------

def test_hit_and_mrr():
    s = _sample_a()
    assert hit_at_k(s, 1) == 1.0
    assert hit_at_k(s, 5) == 1.0
    assert _close(mrr(s), 1.0)                       # first relevant at rank 1


def test_mrr_first_relevant_lower_down():
    s = QuerySample(retrieved=[{"x"}, {"y"}, {"n1"}], gold={"n1"},
                    total_relevant_chunks=1)
    assert hit_at_k(s, 1) == 0.0
    assert hit_at_k(s, 3) == 1.0
    assert _close(mrr(s), 1 / 3)


# -- nDCG ------------------------------------------------------------------

def test_ndcg():
    s = _sample_a()
    # @1: dcg = 1/log2(2) = 1 ; idcg(min(1,3)=1) = 1 -> 1.0
    assert _close(ndcg_at_k(s, 1), 1.0)
    # @3: dcg = 1 + 0 + 1/log2(4)=0.5 = 1.5
    #     idcg(3) = 1 + 1/log2(3) + 1/log2(4)
    idcg3 = 1 + 1 / math.log2(3) + 1 / math.log2(4)
    assert _close(ndcg_at_k(s, 3), 1.5 / idcg3)
    # @5: dcg = 1 + 0.5 + 1/log2(6) ; idcg capped at |R|=3 (same as idcg3)
    dcg5 = 1 + 1 / math.log2(4) + 1 / math.log2(6)
    assert _close(ndcg_at_k(s, 5), dcg5 / idcg3)


# -- edge cases ------------------------------------------------------------

def test_perfect_single_node():
    s = QuerySample(retrieved=[{"m1"}], gold={"m1"}, total_relevant_chunks=1)
    assert _close(recall_node(s, 1), 1.0)
    assert _close(precision_chunk(s, 1), 1.0)
    assert _close(recall_chunk(s, 1), 1.0)
    assert _close(ndcg_at_k(s, 1), 1.0)
    assert _close(mrr(s), 1.0)


def test_complete_miss():
    s = QuerySample(retrieved=[{"x"}, {"y"}], gold={"n1"}, total_relevant_chunks=2)
    for k in (1, 3, 5):
        assert recall_node(s, k) == 0.0
        assert precision_chunk(s, k) == 0.0
        assert recall_chunk(s, k) == 0.0
        assert hit_at_k(s, k) == 0.0
        assert ndcg_at_k(s, k) == 0.0
    assert mrr(s) == 0.0


def test_fewer_chunks_than_k():
    # only 1 chunk retrieved but precision@3 denominator stays k=3 (standard)
    s = QuerySample(retrieved=[{"n1"}], gold={"n1"}, total_relevant_chunks=1)
    assert _close(precision_chunk(s, 3), 1 / 3)
    assert _close(recall_node(s, 3), 1.0)


# -- aggregation (macro) ---------------------------------------------------

def test_evaluate_macro_average_and_excludes_negatives():
    a = _sample_a()                                  # recall_node@3 = 1.0
    b = QuerySample(retrieved=[{"x"}, {"m1"}], gold={"m1"},
                    total_relevant_chunks=1, category="factual")  # recall_node@3 = 1.0
    neg = QuerySample(retrieved=[{"x"}], gold=set(),
                      total_relevant_chunks=0, category="negative")
    res = evaluate([a, b, neg])
    assert res["n_queries"] == 2                     # negative excluded
    assert _close(res["recall_node"][3], 1.0)        # mean(1.0, 1.0)
    # precision_chunk@1: a=1.0, b=0.0 (rank1 {x} not relevant) -> mean 0.5
    assert _close(res["precision_chunk"][1], 0.5)
    # mrr: a=1.0, b=1/2 -> mean 0.75
    assert _close(res["mrr"], 0.75)


def test_evaluate_by_category():
    a = _sample_a()                                  # multi_hop
    b = QuerySample(retrieved=[{"m1"}], gold={"m1"},
                    total_relevant_chunks=1, category="factual")
    cats = evaluate_by_category([a, b])
    assert set(cats) == {"multi_hop", "factual"}
    assert cats["multi_hop"]["n_queries"] == 1
    assert cats["factual"]["n_queries"] == 1
    assert _close(cats["factual"]["recall_node"][1], 1.0)


def test_evaluate_full_shape():
    res = evaluate_full([_sample_a()], ks=(1, 3))
    assert res["ks"] == [1, 3]
    assert "overall" in res and "by_category" in res
    assert res["overall"]["n_queries"] == 1
    assert "multi_hop" in res["by_category"]


if __name__ == "__main__":  # standalone runner (pytest not required)
    import io
    import sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")
    passed = failed = 0
    for name in [n for n in dir() if n.startswith("test_")]:
        try:
            globals()[name]()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as e:  # noqa: BLE001
            print(f"  FAIL  {name}: {e!r}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
