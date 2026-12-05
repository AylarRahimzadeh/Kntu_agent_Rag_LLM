"""Tests for evaluation.runner.BenchmarkRunner.

The runner is exercised fully offline with a fake orchestrator and a fake
store (duck-typed), so no GPU, ChromaDB, or models are needed.  The fakes let
us hand-verify the reverse index, |R| computation, negative skipping, the
|R|=0 soft warning, per-query logging, and the result shape.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from types import SimpleNamespace

from evaluation.runner import BenchmarkRunner, VariantConfig


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def _chunk(*covered: str) -> SimpleNamespace:
    return SimpleNamespace(metadata={"covered_node_ids": list(covered)})


class _FakeStore:
    def __init__(self, coverage: dict[str, list[str]]) -> None:
        self._coverage = coverage

    def all_covered_node_ids(self) -> dict[str, list[str]]:
        return dict(self._coverage)

    def count(self) -> int:
        return len(self._coverage)


class _FakeOrch:
    def __init__(self, responses: dict[str, list]) -> None:
        self._responses = responses
        self.indexed_batches: list[list[str]] = []

    def search(self, question: str, top_k: int = 10) -> list:
        return self._responses.get(question, [])[:top_k]

    def index_batch(self, paths: list[str]) -> None:
        self.indexed_batches.append(paths)


# Collection coverage: chunk_id -> covered node ids
_COVERAGE = {
    "c1": ["n1"],
    "c2": ["n1", "n2"],
    "c3": ["n3"],
    "c4": ["x"],
}

# Per-question ranked search results
_RESPONSES = {
    "Q1?": [_chunk("n1", "n2"), _chunk("x")],            # n1 at rank 1
    "Q2?": [_chunk("x"), _chunk("n1"), _chunk("n3")],    # n1@2, n3@3
    "Q4?": [_chunk("x")],                                # gold node never covered
}

_RECORDS = [
    {"id": "q1", "category": "factual", "question": "Q1?",
     "relevant": [{"doc": "d.md", "node": "...", "node_id": "n1"}]},
    {"id": "q2", "category": "multi_hop", "question": "Q2?",
     "relevant": [{"doc": "d.md", "node": "..", "node_id": "n1"},
                  {"doc": "d.md", "node": "..", "node_id": "n3"}]},
    {"id": "q3", "category": "negative", "question": "Q3?", "relevant": []},
    {"id": "q4", "category": "factual", "question": "Q4?",
     "relevant": [{"doc": "d.md", "node": "..", "node_id": "n_missing"}]},
]


def _runner() -> BenchmarkRunner:
    return BenchmarkRunner(
        orchestrator=_FakeOrch(_RESPONSES),
        store=_FakeStore(_COVERAGE),
        config=VariantConfig(label="test variant", chunker="adaptive"),
    )


def _write_records(path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        for rec in _RECORDS:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


# -- config ----------------------------------------------------------------

def test_variant_config_bumps_top_k_to_cover_ks():
    cfg = VariantConfig(label="x", top_k=5, ks=(1, 3, 5, 10))
    assert cfg.top_k == 10
    assert cfg.ks == (1, 3, 5, 10)


# -- reverse index ---------------------------------------------------------

def test_reverse_index_and_relevant_chunks():
    r = _runner()
    rev = r.build_reverse_index()
    assert rev["n1"] == {"c1", "c2"}
    assert rev["n2"] == {"c2"}
    assert r._relevant_chunks({"n1"}, rev) == {"c1", "c2"}          # |R| = 2
    assert r._relevant_chunks({"n1", "n3"}, rev) == {"c1", "c2", "c3"}  # |R| = 3
    assert r._relevant_chunks({"n_missing"}, rev) == set()          # |R| = 0


# -- end-to-end run (no file written) --------------------------------------

def test_run_counts_negatives_and_warnings():
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        _write_records(gold)
        res = _runner().run(resolved_path=gold, write=False)

    assert res["n_records"] == 4
    assert res["n_scored"] == 3                 # q3 (negative) skipped
    assert res["n_skipped_no_gold"] == 1
    assert res["n_warnings"] == 1               # q4 has |R| = 0
    assert res["warnings"][0]["id"] == "q4"
    assert res["corpus_chunks"] == 4


def test_run_metrics_values():
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        _write_records(gold)
        res = _runner().run(resolved_path=gold, write=False)

    overall = res["metrics"]["overall"]
    assert overall["n_queries"] == 3
    # recall_node@1: q1=1.0, q2=0.0 (top1 {x}), q4=0.0  -> mean 1/3
    assert _close(overall["recall_node"][1], 1 / 3)
    # recall_node@3: q1=1.0, q2=1.0, q4=0.0  -> mean 2/3
    assert _close(overall["recall_node"][3], 2 / 3)
    # mrr: q1=1.0, q2=0.5, q4=0.0  -> mean 0.5
    assert _close(overall["mrr"], 0.5)
    # hit@3: q1=1, q2=1, q4=0  -> 2/3
    assert _close(overall["hit"][3], 2 / 3)


def test_run_per_category_and_per_query():
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        _write_records(gold)
        res = _runner().run(resolved_path=gold, write=False)

    cats = res["metrics"]["by_category"]
    assert cats["factual"]["n_queries"] == 2        # q1, q4
    assert cats["multi_hop"]["n_queries"] == 1      # q2
    assert _close(cats["multi_hop"]["recall_node"][3], 1.0)
    assert _close(cats["factual"]["recall_node"][3], 0.5)   # q1=1.0, q4=0.0

    by_id = {q["id"]: q for q in res["per_query"]}
    assert by_id["q2"]["first_hit_rank"] == {"n1": 2, "n3": 3}
    assert by_id["q4"]["first_hit_rank"] == {"n_missing": None}
    assert by_id["q1"]["total_relevant_chunks"] == 2
    assert "q3" not in by_id                          # negative not logged


# -- file writing + indexing -----------------------------------------------

def test_run_writes_result_file_with_slugged_label():
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        _write_records(gold)
        results_dir = os.path.join(d, "results")
        res = _runner().run(resolved_path=gold, results_dir=results_dir)

        expected = os.path.join(results_dir, "test_variant.json")  # space -> _
        assert os.path.exists(expected)
        assert res["_path"] == expected
        with open(expected, encoding="utf-8") as fh:
            on_disk = json.load(fh)
        assert on_disk["n_scored"] == 3


def test_index_corpus_invokes_orchestrator():
    orch = _FakeOrch(_RESPONSES)
    runner = BenchmarkRunner(orch, _FakeStore(_COVERAGE),
                             VariantConfig(label="v"))
    with tempfile.TemporaryDirectory() as d:
        for name in ("a.md", "b.md"):
            with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
                fh.write("# x")
        n = runner.index_corpus(d)
    assert n == 2
    assert len(orch.indexed_batches) == 1
    assert len(orch.indexed_batches[0]) == 2


# -- two-stage (pre-rerank vs post-rerank) recall ---------------------------

class _FakeStagedOrch:
    """Orchestrator exposing search_stages: a pool + a reranked final list."""

    def __init__(self, stages: dict[str, tuple[list, list]]) -> None:
        self._stages = stages

    def search_stages(self, question: str, top_k: int = 10):
        first, final = self._stages[question]
        return SimpleNamespace(first_stage=list(first), final=list(final)[:top_k])

    def index_batch(self, paths: list[str]) -> None:
        pass


def test_first_stage_block_present_and_is_the_ceiling():
    # Q1 gold = n1.  Pool has n1 at rank 2 (top1 is noise); the reranker pulls
    # n1 to rank 1 in the final list.  So: final recall@1 = 1.0, first-stage
    # recall@1 = 0.0, but the pool recall (ceiling) = 1.0.
    stages = {
        "Q1?": ([_chunk("x"), _chunk("n1", "n2")],     # pre-rerank pool
                [_chunk("n1", "n2"), _chunk("x")]),     # post-rerank final
    }
    records = [{"id": "q1", "category": "factual", "question": "Q1?",
                "relevant": [{"doc": "d.md", "node": "..", "node_id": "n1"}]}]
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        with open(gold, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(records[0], ensure_ascii=False) + "\n")
        runner = BenchmarkRunner(
            orchestrator=_FakeStagedOrch(stages),
            store=_FakeStore(_COVERAGE),
            config=VariantConfig(label="staged", chunker="adaptive"))
        res = runner.run(resolved_path=gold, write=False)

    fs = res["first_stage"]
    assert fs is not None
    assert _close(fs["recall_node_pool"], 1.0)          # n1 is in the pool
    assert _close(fs["recall_node"][1], 0.0)            # but not at pool rank 1
    assert _close(fs["pool_size_mean"], 2.0)
    # the reranker turned pool-rank-2 into final-rank-1:
    assert _close(res["metrics"]["overall"]["recall_node"][1], 1.0)
    # per-query carries the pool recall for error analysis
    assert _close(res["per_query"][0]["first_stage_pool_recall"], 1.0)


def test_first_stage_is_none_without_search_stages():
    # The plain _FakeOrch has only search() → first-stage scoring is skipped.
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        _write_records(gold)
        res = _runner().run(resolved_path=gold, write=False)
    assert res["first_stage"] is None
    assert res["per_query"][0]["first_stage_pool_recall"] is None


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
