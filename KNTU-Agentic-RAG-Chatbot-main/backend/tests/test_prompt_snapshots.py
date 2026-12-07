# -*- coding: utf-8 -*-
"""PE-T00: the live prompts must match the committed baseline byte-for-byte.

The baseline was generated *before* the prompt-registry refactor.  Any wording,
ordering, spacing, or directive change in the stable/agentic-v2 prompt paths
fails this test.  The benchmark path is checked too when the engine
dependencies (numpy) are importable; otherwise it is covered by the engine's
own snapshot test.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
_LIB_PATH = ROOT / "tests" / "prompt_snapshot_lib.py"


def _load_lib():
    spec = importlib.util.spec_from_file_location(
        "kntu_prompt_snapshot_lib", _LIB_PATH
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


lib = _load_lib()


def test_baseline_has_enough_representative_cases():
    data = lib.load_cases()
    cases = data["cases"]
    assert len(cases) >= 10
    kinds = {case.get("kind") for case in cases}
    for required in (
        "plain-persian",
        "table-request",
        "multi-part",
        "unanswerable",
        "social",
        "follow-up",
        "memory-profile",
        "multi-source-years",
    ):
        assert required in kinds, "missing representative kind: {}".format(required)
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids)), "case ids must be unique"


def test_live_prompt_snapshots_match_baseline():
    problems = lib.check_snapshots(("stable", "policy"))
    assert problems == []


@pytest.mark.skipif(
    not lib.benchmark_available(),
    reason="benchmark engine dependencies are not installed",
)
def test_benchmark_prompt_snapshots_match_baseline():
    problems = lib.check_snapshots(("benchmark",))
    assert problems == []
