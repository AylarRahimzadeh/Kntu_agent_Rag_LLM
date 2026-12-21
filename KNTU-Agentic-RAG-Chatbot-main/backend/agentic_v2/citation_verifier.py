# -*- coding: utf-8 -*-
"""PE-T31 — citation/claim verifier scaffold (log-only).

No LLM or NLI model is called here. The default ``NullVerifier`` returns
``unknown`` for every pair; a future real verifier can implement the same tiny
protocol. ``CITATION_VERIFIER_MODE`` is ``off`` by default; ``log`` runs the
verifier after generation and records the result without changing the answer or
any citation.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, Sequence

import config
from agentic_v2 import citations
from prompts import registry as prompt_registry
from services import llm_client

logger = logging.getLogger(__name__)

ALLOWED_STATUSES = ("supported", "unsupported", "unknown")
MAX_CLAIMS = 20
MAX_PAIRS = 40

# Prompt identity for C2.  The frozen text lives in the prompt registry so the
# C2 verification report binds to a versioned id instead of a class attribute.
_CITATION_VERIFY_SPEC = prompt_registry.get_prompt_spec("citation.verify")
PROMPT_ID = _CITATION_VERIFY_SPEC.id
PROMPT_VERSION = _CITATION_VERIFY_SPEC.version
PROMPT_SHA256 = _CITATION_VERIFY_SPEC.template_sha256


def prompt_metadata() -> Dict[str, str]:
    """Stable identity of the C2 citation-verification prompt."""
    return _CITATION_VERIFY_SPEC.metadata()
_SENTENCE_RE = re.compile(r"[^.!?؟\n]+[.!?؟]?", re.UNICODE)


@dataclass(frozen=True)
class VerificationResult:
    status: str
    reason: str
    verifier_name: str

    def __post_init__(self) -> None:
        if self.status not in ALLOWED_STATUSES:
            raise ValueError("invalid verification status: {}".format(self.status))

    def as_dict(self) -> Dict[str, str]:
        return {
            "status": self.status,
            "reason": self.reason,
            "verifier_name": self.verifier_name,
        }


class CitationVerifier(Protocol):
    name: str

    async def verify(
        self, claim: str, source: Dict[str, Any]
    ) -> VerificationResult:
        ...


class NullVerifier:
    """Default scaffold: every pair is ``unknown``; no model is loaded."""

    name = "null"

    async def verify(
        self, claim: str, source: Dict[str, Any]
    ) -> VerificationResult:
        return VerificationResult(
            status="unknown",
            reason="no citation verifier is configured",
            verifier_name=self.name,
        )


class FakeVerifier:
    """Deterministic verifier for tests (no network/model)."""

    def __init__(
        self,
        *,
        name: str = "fake",
        default_status: str = "unknown",
        statuses: Optional[Sequence[str]] = None,
        reason: str = "fake verifier",
    ) -> None:
        self.name = name
        self.default_status = default_status
        self._statuses = list(statuses or [])
        self.reason = reason

    async def verify(
        self, claim: str, source: Dict[str, Any]
    ) -> VerificationResult:
        status = self._statuses.pop(0) if self._statuses else self.default_status
        return VerificationResult(
            status=status,
            reason=self.reason,
            verifier_name=self.name,
        )


@dataclass(frozen=True)
class ClaimUnit:
    claim: str
    indices: tuple


def extract_claim_units(answer: str, num_sources: int) -> List[ClaimUnit]:
    """Split the answer into sentence-like claims that carry valid citations."""
    units: List[ClaimUnit] = []
    for match in _SENTENCE_RE.finditer(answer or ""):
        sentence = match.group(0).strip()
        if not sentence:
            continue
        parsed = citations.parse_citations(sentence, num_sources)
        if parsed.valid_indices:
            units.append(ClaimUnit(claim=sentence, indices=parsed.valid_indices))
        if len(units) >= MAX_CLAIMS:
            break
    return units


class LlmVerifier:
    """LLM claim/source verifier (LM Studio, OpenAI-compatible).

    Log-only in this release: it never edits the answer. One short completion
    per (claim, cited source) pair; any transport/parse failure becomes
    ``unknown`` so verification can never break a chat turn.
    """

    name = "llm-lmstudio"

    PROMPT = _CITATION_VERIFY_SPEC.template

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 60.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    async def _complete(self, prompt: str) -> str:
        return await llm_client.chat(
            [{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=160,
            model=self.model,
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=self.timeout,
            retries=1,
            retry_backoff=1.0,
            require_choices=True,
        )

    async def verify(
        self, claim: str, source: Dict[str, Any]
    ) -> VerificationResult:
        evidence = str(source.get("excerpt") or "")
        prompt = self.PROMPT.format(claim=claim[:1500], evidence=evidence[:3000])
        try:
            text = await self._complete(prompt)
        except Exception as exc:  # noqa: BLE001 — never break the turn
            logger.debug("citation verifier call failed: %s", exc)
            return VerificationResult(
                status="unknown",
                reason=f"verifier unavailable: {type(exc).__name__}",
                verifier_name=self.name,
            )
        parsed = self._parse(text)
        if parsed is None:
            return VerificationResult(
                status="unknown",
                reason="unparseable verifier output",
                verifier_name=self.name,
            )
        return VerificationResult(
            status=parsed["status"],
            reason=str(parsed.get("reason") or "")[:200],
            verifier_name=self.name,
        )

    @staticmethod
    def _parse(text: str) -> Optional[dict]:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(text[start:end + 1])
        except ValueError:
            return None
        status = str(data.get("status") or "").strip().lower()
        if status not in ALLOWED_STATUSES:
            return None
        return {"status": status, "reason": data.get("reason")}


def get_verifier(mode: Optional[str]) -> Optional[CitationVerifier]:
    """Factory: off → None; log → LLM verifier when LM Studio is configured."""
    normalized = str(mode or "off").strip().lower()
    if normalized not in ("off", "log"):
        normalized = "off"
    if normalized == "off":
        return None
    base_url = (getattr(config, "LMSTUDIO_BASE_URL", "") or "").rstrip("/")
    model = getattr(config, "LMSTUDIO_MODEL", "") or ""
    if base_url and model:
        return LlmVerifier(
            base_url=base_url,
            model=model,
            api_key=getattr(config, "LMSTUDIO_API_KEY", "") or "",
        )
    return NullVerifier()


async def verify_answer(
    answer: str,
    sources: Sequence[Dict[str, Any]],
    *,
    verifier: CitationVerifier,
) -> Dict[str, Any]:
    """Run the verifier over claim/citation pairs; never edits the answer."""
    source_list = list(sources or [])
    units = extract_claim_units(answer, len(source_list))
    results: List[Dict[str, Any]] = []
    status_counts = {status: 0 for status in ALLOWED_STATUSES}
    pairs = 0
    for unit in units:
        for index in unit.indices:
            if pairs >= MAX_PAIRS:
                break
            source = source_list[index - 1]
            result = await verifier.verify(unit.claim, source)
            status_counts[result.status] = status_counts.get(result.status, 0) + 1
            results.append(
                {
                    "claim": unit.claim,
                    "source_index": index,
                    "source_doc": source.get("doc_name") or source.get("regulation_title"),
                    "status": result.status,
                    "reason": result.reason,
                    "verifier_name": result.verifier_name,
                }
            )
            pairs += 1
        if pairs >= MAX_PAIRS:
            break
    return {
        "mode": "log",
        "verifier": verifier.name,
        "prompt": {
            "id": PROMPT_ID,
            "version": PROMPT_VERSION,
            "sha256": PROMPT_SHA256,
        },
        "claim_count": len(units),
        "pair_count": pairs,
        "status_counts": status_counts,
        "results": results,
    }


def summary_message(verification: Dict[str, Any]) -> str:
    counts = verification.get("status_counts") or {}
    prompt = verification.get("prompt") or {}
    return (
        "citation verifier (log-only) name={} claims={} pairs={} "
        "supported={} unsupported={} unknown={} prompt_id={} prompt_version={}"
    ).format(
        verification.get("verifier"),
        verification.get("claim_count", 0),
        verification.get("pair_count", 0),
        counts.get("supported", 0),
        counts.get("unsupported", 0),
        counts.get("unknown", 0),
        prompt.get("id", PROMPT_ID),
        prompt.get("version", PROMPT_VERSION),
    )


__all__ = [
    "ALLOWED_STATUSES",
    "ClaimUnit",
    "CitationVerifier",
    "FakeVerifier",
    "LlmVerifier",
    "MAX_CLAIMS",
    "MAX_PAIRS",
    "NullVerifier",
    "PROMPT_ID",
    "PROMPT_SHA256",
    "PROMPT_VERSION",
    "VerificationResult",
    "extract_claim_units",
    "get_verifier",
    "prompt_metadata",
    "summary_message",
    "verify_answer",
]
