# -*- coding: utf-8 -*-
"""C2: LLM claim/source verifier (LM Studio) — log-only.

No network: the completion call is injected, so these tests pin the parsing,
the fail-open behaviour and the factory wiring.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from agentic_v2 import citation_verifier as cv  # noqa: E402

SOURCE = {
    "doc_name": "شیوه‌نامه",
    "excerpt": "حداقل واحد لازم برای فارغ‌التحصیلی کارشناسی ۱۴۰ واحد است.",
}


def _verify(verifier, claim="حداقل واحد کارشناسی ۱۴۰ واحد است.", source=SOURCE):
    return asyncio.run(verifier.verify(claim, source))


def test_parse_accepts_allowed_statuses():
    parsed = cv.LlmVerifier._parse('{"status": "supported", "reason": "ok"}')
    assert parsed == {"status": "supported", "reason": "ok"}


def test_parse_rejects_invalid_status_and_garbage():
    assert cv.LlmVerifier._parse('{"status": "maybe"}') is None
    assert cv.LlmVerifier._parse("no json here") is None


def test_llm_verifier_returns_supported(monkeypatch):
    verifier = cv.LlmVerifier(base_url="http://x/v1", model="m")

    async def fake_complete(prompt):
        assert "۱۴۰" in prompt
        return '{"status": "supported", "reason": "same number"}'

    monkeypatch.setattr(verifier, "_complete", fake_complete)
    result = _verify(verifier)
    assert result.status == "supported"
    assert result.verifier_name == "llm-lmstudio"


def test_llm_verifier_fails_open(monkeypatch):
    verifier = cv.LlmVerifier(base_url="http://x/v1", model="m")

    async def boom(prompt):
        raise RuntimeError("tunnel down")

    monkeypatch.setattr(verifier, "_complete", boom)
    result = _verify(verifier)
    assert result.status == "unknown"
    assert "unavailable" in result.reason


def test_factory_prefers_llm_when_configured(monkeypatch):
    monkeypatch.setattr(config, "LMSTUDIO_BASE_URL", "http://127.0.0.1:1234/v1")
    monkeypatch.setattr(config, "LMSTUDIO_MODEL", "gemma")
    assert isinstance(cv.get_verifier("log"), cv.LlmVerifier)


def test_factory_falls_back_to_null_without_lmstudio(monkeypatch):
    monkeypatch.setattr(config, "LMSTUDIO_BASE_URL", "")
    monkeypatch.setattr(config, "LMSTUDIO_MODEL", "")
    assert isinstance(cv.get_verifier("log"), cv.NullVerifier)


def test_verify_answer_counts_pairs_and_statuses():
    sources = [SOURCE, dict(SOURCE, excerpt="متن نامرتبط")]

    async def run():
        return await cv.verify_answer(
            "واحد کارشناسی ۱۴۰ است [1]. این هم ادعای دوم [2].",
            sources,
            verifier=cv.FakeVerifier(statuses=["supported", "unsupported"]),
        )

    result = asyncio.run(run())
    assert result["claim_count"] == 2
    assert result["pair_count"] == 2
    assert result["status_counts"]["supported"] == 1
    assert result["status_counts"]["unsupported"] == 1
