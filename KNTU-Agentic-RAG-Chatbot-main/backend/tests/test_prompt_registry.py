# -*- coding: utf-8 -*-
"""PE-T10: PromptSpec/registry invariants and exact legacy text."""
from __future__ import annotations

import math

import pytest

from prompts import registry
from services import token_budget

import config


def test_registry_has_the_seven_prompt_specs():
    assert set(registry.REGISTRY.ids()) == {
        "citation.live",
        "citation.verify",
        "condense.live",
        "evidence.sufficiency",
        "pdf.markdown",
        "policy.live",
        "policy.structured",
    }
    assert len(registry.REGISTRY) == 7


def test_every_spec_has_the_required_fields():
    for prompt_id, spec in registry.REGISTRY.items():
        assert spec.id == prompt_id
        assert spec.id
        assert spec.version in (
            registry.LEGACY_VERSION,
            registry.CURRENT_VERSION,
            registry.POLICY_VERSION,
            registry.STRUCTURED_POLICY_VERSION,
            registry.EVIDENCE_SUFFICIENCY_VERSION,
            registry.CITATION_VERIFY_VERSION,
            registry.MARKDOWN_VERSION,
        )
        assert isinstance(spec.template, str) and spec.template
        assert isinstance(spec.max_context_tokens, int)
        assert spec.max_context_tokens > 0
        assert callable(spec.token_counter)
        assert isinstance(spec.features, dict)
        assert spec.features
        assert spec.template_sha256 == spec.template_sha256


def test_memory_sanitization_bumped_the_live_prompt_version():
    assert registry.CURRENT_VERSION == "legacy-v4"
    assert registry.POLICY_VERSION == "legacy-v6"
    assert registry.LEGACY_VERSION == "legacy-v1"
    assert registry.CITATION_SPEC.version == registry.CURRENT_VERSION
    assert registry.POLICY_SPEC.version == registry.POLICY_VERSION
    assert registry.CONDENSE_SPEC.version == registry.LEGACY_VERSION
    assert registry.CITATION_SPEC.features["memory_sanitized"] is True
    assert registry.POLICY_SPEC.features["memory_sanitized"] is True
    assert registry.CITATION_SPEC.features["source_validity"] is True
    assert registry.POLICY_SPEC.features["source_validity"] is True
    assert registry.CITATION_SPEC.features["source_data_rule"] is True
    assert registry.POLICY_SPEC.features["source_data_rule"] is True
    assert registry.POLICY_SPEC.features["list_completeness"] is True
    assert registry.POLICY_SPEC.features["previous_answer_rule"] is True


def test_legacy_template_is_retained_as_fallback():
    for _, spec in registry.REGISTRY.items():
        assert spec.legacy_template
        assert spec.render_legacy(
            context="ctx", question="q", student_facts="f",
            summary="s", history="h", q="q", evidence="e", claim="c",
        )
    assert registry.CITATION_SPEC.legacy_template == registry.CITATION_TEMPLATE_V3
    assert registry.POLICY_SPEC.legacy_template == registry.POLICY_TEMPLATE_V5
    assert registry.CONDENSE_SPEC.legacy_template == registry.CONDENSE_SPEC.template


def test_structured_policy_spec_is_json_only_and_retains_free_text_legacy():
    spec = registry.get_prompt_spec("policy.structured")
    assert spec.version == "policy-structured-v3"
    assert spec.features["structured_output"] is True
    assert "answer_markdown" in spec.template
    assert "decision" in spec.template
    assert spec.legacy_template == registry.STRUCTURED_POLICY_TEMPLATE_V2
    assert registry.POLICY_SPEC.template == registry.POLICY_TEMPLATE_V6
    assert registry.STRUCTURED_POLICY_TEMPLATE_V1 == (
        registry.POLICY_TEMPLATE_V4 + registry.STRUCTURED_OUTPUT_CONTRACT
    )
    assert registry.STRUCTURED_POLICY_TEMPLATE_V2 == (
        registry.POLICY_TEMPLATE_V5 + registry.STRUCTURED_OUTPUT_CONTRACT
    )
    assert spec.template == (
        registry.POLICY_TEMPLATE_V6 + registry.STRUCTURED_OUTPUT_CONTRACT
    )


def test_policy_v5_rules_cover_lists_numbers_and_previous_answers():
    for template in (
        registry.POLICY_SPEC.template,
        registry.STRUCTURED_POLICY_SPEC.template,
    ):
        assert registry.POLICY_V5_LIST_RULE in template
        assert registry.POLICY_V5_PREVIOUS_ANSWER_RULE in template
        assert "پرسشِ متقابلِ صرف" in template
        assert "صفر تا ۲۰" in template
    assert registry.POLICY_V5_PREVIOUS_ANSWER_RULE not in registry.POLICY_TEMPLATE_V4


def test_policy_v6_rules_cover_evidence_before_clarify_and_no_citation_refusals():
    for template in (
        registry.POLICY_SPEC.template,
        registry.STRUCTURED_POLICY_SPEC.template,
    ):
        assert registry.POLICY_V6_CLARIFY_RULE in template
        assert registry.POLICY_V6_NO_CITATION_RULE in template
        assert "پیش از پرسش شفاف\u200cساز" in template
        assert "هیچ [i] نده و استناد نکن" in template
    assert registry.POLICY_V6_CLARIFY_RULE not in registry.POLICY_TEMPLATE_V5
    assert registry.POLICY_V6_NO_CITATION_RULE not in registry.POLICY_TEMPLATE_V5


def test_status_and_source_data_rules_are_in_both_live_templates():
    assert registry.STATUS_VALIDITY_RULE
    assert registry.SOURCE_DATA_RULE
    for template in (registry.CITATION_SPEC.template, registry.POLICY_SPEC.template):
        assert registry.STATUS_VALIDITY_RULE in template
        assert registry.SOURCE_DATA_RULE in template
    assert registry.STATUS_VALIDITY_RULE not in registry.CITATION_TEMPLATE_LEGACY_V1
    assert registry.SOURCE_DATA_RULE not in registry.CITATION_TEMPLATE_V3


def test_citation_spec_renders_the_existing_placeholders():
    rendered = registry.REGISTRY.render(
        "citation.live", context="[1] متن", question="سوال؟"
    )
    assert "[1] متن" in rendered
    assert "سوال؟" in rendered
    assert "{context}" not in rendered
    assert "{question}" not in rendered


def test_registry_rejects_unknown_ids_and_duplicates():
    with pytest.raises(KeyError):
        registry.get_prompt_spec("does.not.exist")

    spec = registry.CITATION_SPEC
    with pytest.raises(ValueError):
        registry.PromptRegistry((spec, spec))


def test_spec_validation_rejects_empty_values():
    counter = registry.LIVE_TOKEN_COUNTER
    with pytest.raises(ValueError):
        registry.PromptSpec("", "v1", "t", 10, counter)
    with pytest.raises(ValueError):
        registry.PromptSpec("id", "", "t", 10, counter)
    with pytest.raises(ValueError):
        registry.PromptSpec("id", "v1", "", 10, counter)
    with pytest.raises(ValueError):
        registry.PromptSpec("id", "v1", "t", 0, counter)
    with pytest.raises(TypeError):
        registry.PromptSpec("id", "v1", "t", 10, "not-callable")


def test_token_counters_preserve_their_legacy_formulas():
    sample = "متن فارسی برای شمارش توکن"
    ceil_counter = registry.TokenCounter("ceil", 2.0)
    floor_counter = registry.TokenCounter("floor", 4.0)
    assert ceil_counter(sample) == max(1, math.ceil(len(sample) / 2.0))
    assert floor_counter(sample) == max(1, len(sample) // 4)
    assert ceil_counter("") == 0
    assert floor_counter("") == 0
    # The live counter is the project's conservative estimator at the default
    # chars-per-token setting.
    live_counter = registry.TokenCounter(
        "ceil", config.TOKEN_ESTIMATE_CHARS_PER_TOKEN
    )
    assert live_counter(sample) == token_budget.estimate_tokens(sample)
    assert registry.CITATION_SPEC.token_counter(sample) == token_budget.estimate_tokens(sample)


def test_registry_text_is_byte_identical_to_the_live_modules():
    from agentic_v2 import policy_prompt
    from services import generation_service

    assert registry.CITATION_SPEC.template == generation_service.CITATION_TEMPLATE
    assert registry.POLICY_SPEC.template == policy_prompt.POLICY_TEMPLATE
    assert registry.CONDENSE_TEMPLATE_LEGACY_V1 == policy_prompt.CONDENSE_TEMPLATE
    assert registry.TABLE_DIRECTIVE == generation_service._TABLE_DIRECTIVE
    assert registry.TABLE_DIRECTIVE == policy_prompt._TABLE_DIRECTIVE
    assert registry.ABSTENTION_PHRASE == generation_service.ABSTENTION_PHRASE


def test_consumers_alias_the_registry_instead_of_copying_text():
    from agentic_v2 import policy_prompt
    from services import generation_service

    assert generation_service.CITATION_TEMPLATE is registry.CITATION_SPEC.template
    assert policy_prompt.POLICY_TEMPLATE is registry.POLICY_SPEC.template
    assert policy_prompt.CONDENSE_TEMPLATE is registry.CONDENSE_TEMPLATE_LEGACY_V1
    assert generation_service._TABLE_DIRECTIVE is registry.TABLE_DIRECTIVE
    assert policy_prompt._TABLE_DIRECTIVE is registry.TABLE_DIRECTIVE
    assert generation_service.ABSTENTION_PHRASE is registry.ABSTENTION_PHRASE
    assert policy_prompt.EXACT_ABSTENTION is registry.ABSTENTION_PHRASE


def test_c1_c2_and_markdown_specs_are_byte_identical_to_the_live_modules():
    from agentic_v2 import citation_verifier, evidence
    from prompts import markdown_prompt

    assert evidence.PROMPT is registry.EVIDENCE_SUFFICIENCY_SPEC.template
    assert citation_verifier.LlmVerifier.PROMPT is registry.CITATION_VERIFY_SPEC.template
    assert markdown_prompt.MARKDOWN_PROMPT is registry.MARKDOWN_SPEC.template

    for module, spec in (
        (evidence, registry.EVIDENCE_SUFFICIENCY_SPEC),
        (citation_verifier, registry.CITATION_VERIFY_SPEC),
        (markdown_prompt, registry.MARKDOWN_SPEC),
    ):
        assert module.PROMPT_ID == spec.id
        assert module.PROMPT_VERSION == spec.version
        assert module.PROMPT_SHA256 == spec.template_sha256
        assert module.prompt_metadata() == spec.metadata()


def test_c2_verification_result_binds_prompt_identity():
    import asyncio

    from agentic_v2 import citation_verifier

    source = {"doc_name": "x", "excerpt": "متن ماده یک."}
    result = asyncio.run(
        citation_verifier.verify_answer(
            "پاسخ [1].",
            [source],
            verifier=citation_verifier.FakeVerifier(default_status="supported"),
        )
    )
    assert result["prompt"] == {
        "id": registry.CITATION_VERIFY_SPEC.id,
        "version": registry.CITATION_VERIFY_SPEC.version,
        "sha256": registry.CITATION_VERIFY_SPEC.template_sha256,
    }
    message = citation_verifier.summary_message(result)
    assert "prompt_id=citation.verify" in message
    assert "prompt_version=citation-verify-v1" in message
