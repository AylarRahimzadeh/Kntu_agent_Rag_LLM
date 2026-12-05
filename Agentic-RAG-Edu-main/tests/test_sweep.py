"""Tests for evaluation.sweep — the Phase 1 retrieval ablation harness.

The heavy engine path (run_sweep → chromadb/hazm/GPU) is exercised on Kaggle,
not here.  These tests cover the offline, dependency-light surface:
  * the variant grid definitions are internally consistent;
  * _at_k tolerates JSON's int→str key coercion;
  * aggregate_results turns real result-shaped JSON into the right DataFrame
    (skipped automatically when pandas is unavailable).
"""
from __future__ import annotations

import json
import os
import tempfile

from evaluation.sweep import (
    CHUNKER_ORDER,
    DENSE_WEIGHT_BY_NAME,
    RERANKER_OPTIONS,
    RETRIEVER_ORDER,
    RETRIEVER_VARIANTS,
    _at_k,
    aggregate_results,
)

try:
    import pandas  # noqa: F401
    _HAS_PANDAS = True
except ImportError:
    _HAS_PANDAS = False


# -- variant grid ----------------------------------------------------------

def test_grid_is_3x5x2():
    assert len(RETRIEVER_VARIANTS) == 5
    assert len(RERANKER_OPTIONS) == 2
    assert len(CHUNKER_ORDER) == 3
    assert "fixed" in CHUNKER_ORDER
    # 3 chunkers x 5 retrievers x 2 rerankers = 30 variants
    assert len(CHUNKER_ORDER) * len(RETRIEVER_VARIANTS) * len(RERANKER_OPTIONS) == 30


def test_variant_modes_and_weights():
    by_name = {v.name: v for v in RETRIEVER_VARIANTS}
    assert by_name["dense"].mode == "dense"
    assert by_name["sparse"].mode == "sparse"
    for h in ("hybrid46", "hybrid55", "hybrid64"):
        assert by_name[h].mode == "hybrid"
    # weights sum to 1.0 for every variant
    for v in RETRIEVER_VARIANTS:
        assert abs(v.dense_weight + v.sparse_weight - 1.0) < 1e-9
    # hybrid64 == dense 0.6 / sparse 0.4 (the committed baseline config)
    assert by_name["hybrid64"].dense_weight == 0.6
    assert by_name["hybrid64"].sparse_weight == 0.4


def test_retriever_order_is_by_ascending_dense_weight():
    weights = [DENSE_WEIGHT_BY_NAME[name] for name in RETRIEVER_ORDER]
    assert weights == sorted(weights)
    assert RETRIEVER_ORDER[0] == "sparse"   # all-lexical first
    assert RETRIEVER_ORDER[-1] == "dense"   # all-semantic last


def test_reranker_options_have_safora_and_none():
    names = {name for name, _ in RERANKER_OPTIONS}
    assert names == {"safora", "none"}
    assert dict(RERANKER_OPTIONS)["safora"] is True
    assert dict(RERANKER_OPTIONS)["none"] is False


# -- _at_k -----------------------------------------------------------------

def test_at_k_handles_int_and_str_keys():
    assert _at_k({1: 0.5, 5: 0.9}, 5) == 0.9          # in-memory int keys
    assert _at_k({"1": 0.5, "5": 0.9}, 5) == 0.9      # JSON str keys
    assert _at_k({"1": 0.5}, 5) is None               # missing
    assert _at_k(None, 5) is None                     # absent metric


# -- aggregate_results -----------------------------------------------------

def _fake_result(chunker, retriever, reranker, *, recall5, ndcg5, mrr, p1):
    """A minimal result dict in the runner's on-disk shape (int keys → JSON str)."""
    return {
        "variant": {"label": f"retr_{chunker}_{retriever}_{reranker}",
                    "chunker": chunker, "embedder": "parsbert",
                    "retriever": retriever, "reranker": reranker},
        "n_warnings": 0,
        "metrics": {
            "ks": [1, 3, 5, 10],
            "overall": {
                "n_queries": 57,
                "recall_node":     {"1": 0.7, "3": 0.9, "5": recall5, "10": 0.98},
                "precision_chunk": {"1": p1,  "3": 0.33, "5": 0.2, "10": 0.1},
                "ndcg":            {"1": 0.74, "3": 0.83, "5": ndcg5, "10": 0.86},
                "hit":             {"1": 0.74, "3": 0.93, "5": 0.96, "10": 1.0},
                "mrr": mrr,
            },
        },
    }


def _write_results(d):
    specs = [
        ("adaptive", "hybrid64", "safora", dict(recall5=0.936, ndcg5=0.844, mrr=0.833, p1=0.737)),
        ("adaptive", "dense", "none", dict(recall5=0.80, ndcg5=0.70, mrr=0.70, p1=0.60)),
        ("hierarchical", "sparse", "safora", dict(recall5=0.50, ndcg5=0.45, mrr=0.40, p1=0.35)),
    ]
    for chunker, retr, rer, m in specs:
        rec = _fake_result(chunker, retr, rer, **m)
        path = os.path.join(d, f"retr_{chunker}_{retr}_{rer}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(rec, fh, ensure_ascii=False)
    # a non-sweep file that must be ignored by the glob
    with open(os.path.join(d, "adaptive__parsbert__hybrid__safora.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"variant": {}, "metrics": {"overall": {}}}, fh)


def test_aggregate_results_shape_and_values():
    if not _HAS_PANDAS:
        print("  SKIP  pandas not installed")
        return
    with tempfile.TemporaryDirectory() as d:
        _write_results(d)
        df = aggregate_results(d)

    assert len(df) == 3                       # the 3 retr_*.json, baseline ignored
    assert {"chunker", "retriever", "reranker", "dense_weight",
            "recall@5", "precision@1", "ndcg@5", "mrr"}.issubset(df.columns)

    row = df[(df["chunker"] == "adaptive") & (df["retriever"] == "hybrid64")].iloc[0]
    assert abs(row["recall@5"] - 0.936) < 1e-9    # JSON str key resolved
    assert abs(row["ndcg@5"] - 0.844) < 1e-9
    assert abs(row["mrr"] - 0.833) < 1e-9
    assert abs(row["precision@1"] - 0.737) < 1e-9
    assert abs(row["dense_weight"] - 0.6) < 1e-9  # derived from retriever name


def test_aggregate_results_sorted_and_empty():
    if not _HAS_PANDAS:
        print("  SKIP  pandas not installed")
        return
    # empty dir → empty frame, no crash
    with tempfile.TemporaryDirectory() as d:
        assert aggregate_results(d).empty

    with tempfile.TemporaryDirectory() as d:
        _write_results(d)
        df = aggregate_results(d)
    # adaptive sorts before hierarchical (categorical order)
    assert list(df["chunker"].astype(str))[0] == "adaptive"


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
