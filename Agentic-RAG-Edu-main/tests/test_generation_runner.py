"""Tests for evaluation.generation_runner.GenerationRunner.

Fully offline: a fake orchestrator returns scripted (answer, sources) per
question and a FakeJudge scores everything, so no models / network are needed.
Verifies citation parsing from the answer, negative/abstention handling, the
result shape, and that the per-query log is populated.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from types import SimpleNamespace

from evaluation.judges import FakeJudge
from evaluation.generation_runner import GenerationRunner, GenVariantConfig


def _close(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def _chunk(*covered, text="t"):
    return SimpleNamespace(metadata={"covered_node_ids": list(covered)}, text=text)


class _FakeAnswer:
    def __init__(self, text, sources):
        self.stream = iter([text])         # drained once via "".join
        self.sources = sources


class _FakeOrch:
    def __init__(self, responses):
        self._responses = responses        # question -> (text, sources)
        self.asked = []

    def ask(self, question, top_k=5):
        self.asked.append((question, top_k))
        text, sources = self._responses[question]
        return _FakeAnswer(text, sources)


_RESPONSES = {
    # cites [1] which covers the gold node n1 → perfect citation
    "Q1": ("دانشجو باید ۳۰ واحد بگذراند [1].",
           [_chunk("n1", "nx"), _chunk("ny")]),
    # negative question → model abstains with the canned phrase
    "Q2": ("پاسخ این سوال در مستندات موجود یافت نشد", []),
}

_RECORDS = [
    {"id": "q1", "category": "factual", "question": "Q1",
     "ground_truth_answer": "حداقل ۳۰ واحد",
     "relevant": [{"doc": "d.md", "node": "..", "node_id": "n1"}]},
    {"id": "q2", "category": "negative", "question": "Q2", "relevant": []},
]


def _write_records(path):
    with open(path, "w", encoding="utf-8") as fh:
        for rec in _RECORDS:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _runner():
    return GenerationRunner(
        orchestrator=_FakeOrch(_RESPONSES),
        judge=FakeJudge("5"),
        config=GenVariantConfig(label="gpt-4o-mini run", generator="gpt-4o-mini",
                                judge="fake", abstention_mode="substring"),
        normalize=lambda s: s,          # identity → offline (no hazm/config)
    )


def test_run_counts_and_citation_and_abstention():
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        _write_records(gold)
        res = _runner().run(resolved_path=gold, write=False)

    assert res["n_records"] == 2
    assert res["n_positive"] == 1
    assert res["n_negative"] == 1
    # Q1 cited [1] = chunk covering n1 (the gold node) → perfect citation
    assert _close(res["metrics"]["overall"]["citation_f1"], 1.0)
    assert _close(res["metrics"]["overall"]["faithfulness"], 5.0)
    # Q2 negative correctly abstained
    assert _close(res["metrics"]["negatives"]["abstention_rate"], 1.0)
    assert _close(res["metrics"]["negatives"]["false_abstention_rate"], 0.0)
    assert len(res["metrics"]["per_query"]) == 2


def test_run_writes_file_with_gen_prefix():
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        _write_records(gold)
        results_dir = os.path.join(d, "results")
        res = _runner().run(resolved_path=gold, results_dir=results_dir)

        expected = os.path.join(results_dir, "gen_gpt-4o-mini_run.json")
        assert os.path.exists(expected)
        assert res["_path"] == expected
        with open(expected, encoding="utf-8") as fh:
            on_disk = json.load(fh)
        assert on_disk["judge"] == "fake"
        assert on_disk["variant"]["generator"] == "gpt-4o-mini"


def test_run_deterministic_only_without_judge():
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        _write_records(gold)
        runner = GenerationRunner(
            orchestrator=_FakeOrch(_RESPONSES), judge=None,
            config=GenVariantConfig(label="det-only"), run_judge=False,
            normalize=lambda s: s)      # identity → offline
        res = runner.run(resolved_path=gold, write=False)
    assert "citation_f1" in res["metrics"]["overall"]
    assert "faithfulness" not in res["metrics"]["overall"]
    assert _close(res["metrics"]["negatives"]["abstention_rate"], 1.0)


def test_run_limit():
    with tempfile.TemporaryDirectory() as d:
        gold = os.path.join(d, "resolved_gold.jsonl")
        _write_records(gold)
        res = _runner().run(resolved_path=gold, limit=1, write=False)
    assert res["n_records"] == 1           # only Q1 scored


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
