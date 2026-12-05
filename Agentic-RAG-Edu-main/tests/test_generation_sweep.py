"""Tests for evaluation.generation_sweep (batched generation benchmark).

Fully offline: fake specs build fake generators (no vLLM), a FakeJudge scores,
and an identity normaliser avoids hazm.  Verifies the variant fan-out
(thinking on/off), result files + shape, citation/abstention scoring through the
reused metrics, generation cost stats, resilient skipping of a model that fails
to load, and the aggregation DataFrame.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from types import SimpleNamespace

from evaluation.generation_sweep import (
    aggregate_generation_results,
    load_contexts,
    run_generation_sweep,
    save_contexts,
)
from evaluation.judges import FakeJudge
from modules.generation.vllm_generator import GenerationResult


def _close(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def _src(*covered, text="t"):
    return SimpleNamespace(text=text, metadata={"covered_node_ids": list(covered)})


_RECORDS = [
    {"id": "q1", "category": "factual", "question": "Q1",
     "ground_truth_answer": "حداقل ۳۰ واحد",
     "relevant": [{"doc": "d.md", "node": "..", "node_id": "n1"}]},
    {"id": "q2", "category": "negative", "question": "Q2", "relevant": []},
]
_CONTEXTS = {"q1": [_src("n1")], "q2": []}
# answer per record (aligned to items order): cite [1] for the positive,
# emit the canned abstention for the negative.
_SCRIPTED = ["دانشجو باید ۳۰ واحد بگذراند [1].",
             "پاسخ این سوال در مستندات موجود یافت نشد"]


class _FakeGen:
    def __init__(self, scripted):
        self._scripted = scripted
        self.closed = False

    def generate_batch(self, items):
        return [
            GenerationResult(answer=ans, raw=ans, sources_shown=chunks,
                             thinking_chars=0, output_tokens=10)
            for (_q, chunks), ans in zip(items, self._scripted)
        ]

    def close(self):
        self.closed = True


class _FakeSpec:
    def __init__(self, key, supports_thinking, scripted, *, fail=False):
        self.key = key
        self.supports_thinking = supports_thinking
        self._scripted = scripted
        self._fail = fail
        self.model_name = f"fake/{key}"
        self.quantization = None
        self.license_note = ""
        self.notes = ""

    def thinking_modes(self):
        return (False, True) if self.supports_thinking else (False,)

    def label(self, thinking):
        if not self.supports_thinking:
            return self.key
        return f"{self.key}__think{'on' if thinking else 'off'}"

    def build(self, thinking, **kwargs):
        if self._fail:
            raise RuntimeError("simulated load failure")
        return _FakeGen(self._scripted)


def _run(specs, results_dir):
    return run_generation_sweep(
        _CONTEXTS, _RECORDS, judge=FakeJudge("5"),
        results_dir=results_dir, specs=specs,
        normalize=lambda s: s, verbose=False)


def test_variant_fanout_and_scoring():
    spec_think = _FakeSpec("qwen", supports_thinking=True, scripted=_SCRIPTED)
    spec_plain = _FakeSpec("dorna", supports_thinking=False, scripted=_SCRIPTED)
    with tempfile.TemporaryDirectory() as d:
        res = _run([spec_think, spec_plain], d)

        # 2 (on/off) + 1 = 3 variants
        assert len(res) == 3
        labels = {r["variant"]["label"] for r in res}
        assert labels == {"qwen__thinkoff", "qwen__thinkon", "dorna"}

        one = next(r for r in res if r["variant"]["label"] == "dorna")
        assert one["n_positive"] == 1
        assert one["n_negative"] == 1
        o = one["metrics"]["overall"]
        assert _close(o["citation_f1"], 1.0)          # [1] → n1 = gold
        assert _close(o["faithfulness"], 5.0)         # FakeJudge("5")
        neg = one["metrics"]["negatives"]
        assert _close(neg["abstention_rate"], 1.0)
        assert one["generation"]["mean_output_tokens"] == 10

        # files written with gen_ prefix
        assert os.path.exists(os.path.join(d, "gen_dorna.json"))
        assert os.path.exists(os.path.join(d, "gen_qwen__thinkon.json"))


def test_failed_model_is_skipped_not_fatal():
    spec_fail = _FakeSpec("brokenmodel", supports_thinking=False,
                          scripted=_SCRIPTED, fail=True)
    spec_ok = _FakeSpec("dorna", supports_thinking=False, scripted=_SCRIPTED)
    with tempfile.TemporaryDirectory() as d:
        res = _run([spec_fail, spec_ok], d)
        # the broken one is skipped, the good one still runs
        assert len(res) == 1
        assert res[0]["variant"]["label"] == "dorna"
        assert not os.path.exists(os.path.join(d, "gen_brokenmodel.json"))


def test_aggregate_reads_results():
    spec = _FakeSpec("qwen", supports_thinking=True, scripted=_SCRIPTED)
    with tempfile.TemporaryDirectory() as d:
        _run([spec], d)
        df = aggregate_generation_results(d)
        assert len(df) == 2
        assert set(df["label"]) == {"qwen__thinkon", "qwen__thinkoff"}
        assert "faithfulness" in df.columns
        assert "mean_output_tokens" in df.columns
        # thinkoff ordered before thinkon (canonical GEN_ORDER fallback)
        assert list(df["label"]) == ["qwen__thinkoff", "qwen__thinkon"]


def test_contexts_roundtrip_preserves_scoring_fields():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "contexts.json")
        save_contexts(_CONTEXTS, path)
        loaded = load_contexts(path)
        assert set(loaded) == {"q1", "q2"}
        assert loaded["q1"][0].text == "t"
        assert loaded["q1"][0].metadata["covered_node_ids"] == ["n1"]
        assert loaded["q2"] == []
        # a sweep over the reloaded contexts scores identically
        res = run_generation_sweep(
            loaded, _RECORDS, judge=FakeJudge("5"), results_dir=d,
            specs=[_FakeSpec("dorna", False, _SCRIPTED)],
            normalize=lambda s: s, verbose=False)
        assert _close(res[0]["metrics"]["overall"]["citation_f1"], 1.0)


def test_thinking_flag_recorded_in_variant():
    spec = _FakeSpec("qwen", supports_thinking=True, scripted=_SCRIPTED)
    with tempfile.TemporaryDirectory() as d:
        res = _run([spec], d)
        by_label = {r["variant"]["label"]: r["variant"]["thinking"] for r in res}
        assert by_label["qwen__thinkon"] is True
        assert by_label["qwen__thinkoff"] is False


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
