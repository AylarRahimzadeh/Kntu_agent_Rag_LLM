# -*- coding: utf-8 -*-
"""PE-T00: the benchmark citation prompt must match the committed baseline.

This test lives in the engine suite so the benchmark path is guarded even when
the app backend is tested without this repository's shared fixtures.  It skips
when the release-level fixture directory is absent (the engine can be used as a
standalone Kaggle project).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_LIB_PATH = ROOT / "tests" / "prompt_snapshot_lib.py"

pytestmark = pytest.mark.skipif(
    not _LIB_PATH.exists(),
    reason="release-level prompt snapshot fixtures are not available",
)


def _load_lib():
    spec = importlib.util.spec_from_file_location(
        "kntu_benchmark_prompt_snapshot_lib", _LIB_PATH
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_benchmark_prompt_snapshots_match_baseline():
    lib = _load_lib()
    assert lib.check_snapshots(("benchmark",)) == []
