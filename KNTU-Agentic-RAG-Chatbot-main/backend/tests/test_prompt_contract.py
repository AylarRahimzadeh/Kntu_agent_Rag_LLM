# -*- coding: utf-8 -*-
"""PE-T12: the shared prompt budget/counter contract must match both paths.

The live app and the benchmark engine are separate import roots, so the
contract lives in ``prompt_contract.json`` at the repository root.  These tests
are the drift alarm: editing either runtime value or the JSON without updating
the other side fails here.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from agentic_v2 import policy_prompt
from prompts import registry
from services import generation_service, token_budget

ROOT = Path(__file__).resolve().parents[3]
ENGINE_DIR = ROOT / "Agentic-RAG-Edu-main"
CONTRACT_PATH = ROOT / "prompt_contract.json"
LIVE_IDS = ("citation.live", "policy.live", "condense.live")


def _contract():
    with CONTRACT_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _benchmark_prompt():
    pytest.importorskip("numpy")
    if str(ENGINE_DIR) not in sys.path:
        sys.path.insert(0, str(ENGINE_DIR))
    from modules.generation import rag_prompt

    return rag_prompt


def test_contract_is_versioned_and_declares_every_path():
    contract = _contract()
    assert contract["contract_version"] == 1 == registry.CONTRACT_VERSION_LOADED
    prompts = contract["prompts"]
    for prompt_id in LIVE_IDS + ("citation.benchmark",):
        assert prompt_id in prompts
        entry = prompts[prompt_id]
        assert int(entry["max_context_tokens"]) > 0
        assert entry["token_counter"]["kind"] in ("ceil", "floor")
        assert float(entry["token_counter"]["chars_per_token"]) > 0

    assert prompts["citation.live"]["version"] == registry.CITATION_SPEC.version
    assert prompts["policy.live"]["version"] == registry.POLICY_SPEC.version
    assert prompts["condense.live"]["version"] == registry.CONDENSE_SPEC.version
    assert prompts["citation.benchmark"]["version"] == registry.LEGACY_VERSION


def test_live_specs_read_the_contract():
    prompts = _contract()["prompts"]
    for prompt_id in LIVE_IDS:
        spec = registry.get_prompt_spec(prompt_id)
        entry = prompts[prompt_id]
        assert spec.max_context_tokens == int(entry["max_context_tokens"])
        assert spec.token_counter.as_dict() == {
            "kind": entry["token_counter"]["kind"],
            "chars_per_token": float(entry["token_counter"]["chars_per_token"]),
        }


def test_live_builders_use_the_spec_budget_and_counter():
    contract = _contract()["prompts"]
    assert generation_service._MAX_CONTEXT_TOKENS == int(
        contract["citation.live"]["max_context_tokens"]
    )
    assert policy_prompt._MAX_CONTEXT_TOKENS == int(
        contract["policy.live"]["max_context_tokens"]
    )
    sample = "متن فارسی برای شمارش توکن"
    assert generation_service._estimate_tokens(sample) == (
        registry.CITATION_SPEC.token_counter(sample)
    )
    assert policy_prompt._estimate_tokens(sample) == (
        registry.POLICY_SPEC.token_counter(sample)
    )


def test_live_counter_matches_the_project_estimator_at_default_settings():
    sample = "متن فارسی برای شمارش توکن"
    assert generation_service._estimate_tokens(sample) == (
        token_budget.estimate_tokens(sample)
    )
    assert policy_prompt._estimate_tokens(sample) == (
        token_budget.estimate_tokens(sample)
    )


def test_benchmark_builder_reads_the_contract():
    benchmark = _benchmark_prompt()
    contract = _contract()["prompts"]["citation.benchmark"]
    assert benchmark.BENCHMARK_CONTRACT_LOADED is True
    assert benchmark.DEFAULT_MAX_CONTEXT_TOKENS == int(
        contract["max_context_tokens"]
    )
    assert benchmark.BENCHMARK_TOKEN_COUNTER_SPEC == {
        "kind": contract["token_counter"]["kind"],
        "chars_per_token": float(contract["token_counter"]["chars_per_token"]),
    }
    sample = "متن فارسی برای شمارش توکن"
    expected = registry.TokenCounter(
        kind=contract["token_counter"]["kind"],
        chars_per_token=float(contract["token_counter"]["chars_per_token"]),
    )
    assert benchmark._default_token_counter(sample) == expected(sample)


def test_fallback_defaults_match_the_current_contract():
    prompts = _contract()["prompts"]
    for prompt_id in LIVE_IDS:
        fallback = registry.LEGACY_BUDGETS[prompt_id]
        assert fallback["max_context_tokens"] == int(
            prompts[prompt_id]["max_context_tokens"]
        )
        assert fallback["token_counter"] == prompts[prompt_id]["token_counter"]

    benchmark = _benchmark_prompt()
    assert benchmark.LEGACY_MAX_CONTEXT_TOKENS == int(
        prompts["citation.benchmark"]["max_context_tokens"]
    )
    assert benchmark.LEGACY_TOKEN_COUNTER_SPEC == prompts["citation.benchmark"][
        "token_counter"
    ]


def test_engine_settings_yaml_budget_matches_the_contract():
    yaml = pytest.importorskip("yaml")
    settings_path = ENGINE_DIR / "config" / "settings.yaml"
    if not settings_path.exists():
        pytest.skip("engine settings.yaml is not available")
    with settings_path.open("r", encoding="utf-8") as handle:
        settings = yaml.safe_load(handle)
    configured = settings["generation"]["prompt"]["max_context_tokens"]
    assert int(configured) == int(
        _contract()["prompts"]["citation.benchmark"]["max_context_tokens"]
    )
