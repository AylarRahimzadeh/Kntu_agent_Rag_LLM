"""Tests for evaluation.model_sweep — the base-model deep-dive harness.

The heavy engine path (run_model_sweep → GPU/models) runs on Kaggle.  These
offline tests cover the spec definitions and the aggregation/labelling surface.
pandas-dependent tests self-skip when pandas is unavailable.
"""
from __future__ import annotations

import json
import os
import tempfile

from evaluation.model_sweep import (
    EMBEDDER_ORDER,
    EMBEDDER_SPECS,
    PARSBERT_CONTROL,
    RERANKER_ORDER,
    RERANKER_SPECS,
    aggregate_model_results,
)

try:
    import pandas  # noqa: F401
    _HAS_PANDAS = True
except ImportError:
    _HAS_PANDAS = False


# -- specs -----------------------------------------------------------------

def test_three_embedders_four_rerankers():
    assert len(EMBEDDER_SPECS) == 3
    assert len(RERANKER_SPECS) == 4
    assert {s.key for s in EMBEDDER_SPECS} == {"bge-m3", "e5-large", "persian-e5"}
    assert {s.key for s in RERANKER_SPECS} == {"safora", "bge-v2-m3", "jina-v2", "minilm-l12"}


def test_e5_specs_carry_prefixes_bge_does_not():
    by = {s.key: s for s in EMBEDDER_SPECS}
    assert by["e5-large"].query_prefix == "query: "
    assert by["e5-large"].passage_prefix == "passage: "
    assert by["persian-e5"].query_prefix == "query: "
    assert by["bge-m3"].query_prefix == ""           # bge needs no prefix
    assert by["bge-m3"].passage_prefix == ""


def test_only_jina_needs_trust_remote_code():
    by = {s.key: s for s in RERANKER_SPECS}
    assert by["jina-v2"].trust_remote_code is True
    for k in ("safora", "bge-v2-m3", "minilm-l12"):
        assert by[k].trust_remote_code is False


def test_parsbert_control_uses_auto_model():
    assert PARSBERT_CONTROL.kind == "auto_model"
    assert PARSBERT_CONTROL.key == "parsbert"
    assert "parsbert" in EMBEDDER_ORDER          # control is in the plot order


def test_st_specs_build_routes_to_sentence_transformer_kind():
    for s in EMBEDDER_SPECS:
        assert s.kind == "sentence_transformer"


# -- aggregation -----------------------------------------------------------

def _fake_result(embedder, reranker, *, recall5, ndcg5, mrr, p1):
    return {
        "variant": {"label": f"model_{embedder}__{reranker}",
                    "chunker": "adaptive", "embedder": embedder,
                    "retriever": "hybrid55", "reranker": reranker},
        "n_warnings": 0,
        "metrics": {"overall": {
            "n_queries": 57,
            "recall_node":     {"1": 0.7, "5": recall5, "10": 0.98},
            "precision_chunk": {"1": p1, "5": 0.2},
            "ndcg":            {"1": 0.74, "5": ndcg5, "10": 0.86},
            "hit":             {"1": 0.74, "5": 0.96, "10": 1.0},
            "mrr": mrr,
        }},
    }


def _write(d):
    specs = [
        ("bge-m3", "safora", dict(recall5=0.95, ndcg5=0.86, mrr=0.84, p1=0.75)),
        ("e5-large", "bge-v2-m3", dict(recall5=0.93, ndcg5=0.85, mrr=0.83, p1=0.74)),
        ("persian-e5", "jina-v2", dict(recall5=0.96, ndcg5=0.87, mrr=0.85, p1=0.77)),
    ]
    for emb, rer, m in specs:
        rec = _fake_result(emb, rer, **m)
        with open(os.path.join(d, f"model_{emb}__{rer}.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(rec, fh, ensure_ascii=False)
    # a Phase-1 retr_*.json + a baseline file that must be ignored by model_*
    with open(os.path.join(d, "retr_adaptive_hybrid55_safora.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"variant": {}, "metrics": {"overall": {}}}, fh)


def test_aggregate_only_picks_model_files_and_resolves_keys():
    if not _HAS_PANDAS:
        print("  SKIP  pandas not installed")
        return
    with tempfile.TemporaryDirectory() as d:
        _write(d)
        df = aggregate_model_results(d)

    assert len(df) == 3                        # retr_* ignored
    row = df[(df["embedder"] == "bge-m3")].iloc[0]
    assert abs(row["recall@5"] - 0.95) < 1e-9  # JSON str key resolved
    assert abs(row["ndcg@5"] - 0.86) < 1e-9
    assert abs(row["mrr"] - 0.84) < 1e-9
    assert abs(row["precision@1"] - 0.75) < 1e-9


def test_aggregate_orders_embedders_canonically():
    if not _HAS_PANDAS:
        print("  SKIP  pandas not installed")
        return
    with tempfile.TemporaryDirectory() as d:
        _write(d)
        df = aggregate_model_results(d)
    # bge-m3 before e5-large before persian-e5 (EMBEDDER_ORDER minus parsbert)
    assert list(df["embedder"].astype(str)) == ["bge-m3", "e5-large", "persian-e5"]


def test_reranker_order_constant_shape():
    assert RERANKER_ORDER[0] == "safora"       # incumbent control first
    assert set(RERANKER_ORDER) == {"safora", "bge-v2-m3", "jina-v2", "minilm-l12"}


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
