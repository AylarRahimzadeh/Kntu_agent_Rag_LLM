# -*- coding: utf-8 -*-
"""PE-T14/T33: byte-level snapshots for the JSON-only structured policy prompt."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
_LIB_PATH = ROOT / "tests" / "prompt_snapshot_lib.py"


def _load_lib():
    spec = importlib.util.spec_from_file_location(
        "kntu_structured_snapshot_lib", _LIB_PATH
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


lib = _load_lib()


def test_structured_snapshot_cases_cover_required_kinds():
    data = lib.load_structured_cases()
    assert len(data["cases"]) >= 10
    kinds = {case.get("kind") for case in data["cases"]}
    for required in (
        "answer",
        "clarify",
        "decline",
        "redirect",
        "social",
        "stale",
        "no-source",
        "injection",
        "multi-source",
        "multi-edition",
    ):
        assert required in kinds, "missing structured case kind: {}".format(required)


def test_structured_prompt_snapshots_match_baseline():
    assert lib.check_structured_snapshots() == []


def test_structured_snapshots_contain_the_json_contract():
    data = lib.load_structured_cases()
    for case in data["cases"]:
        rendered = lib.render_structured_case(case, data)
        assert "answer_markdown" in rendered["system"]
        assert "decision" in rendered["system"]
        assert "citations" in rendered["system"]
        assert rendered["user"] == case["question"].strip()


def test_structured_manifest_records_prompt_version():
    manifest = json.loads(
        (lib.FIXTURES_DIR / "structured_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["prompt_id"] == "policy.structured"
    assert manifest["prompt_version"] == "policy-structured-v1"
    assert manifest["case_count"] >= 10
