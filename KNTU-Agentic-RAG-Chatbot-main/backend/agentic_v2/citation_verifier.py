# -*- coding: utf-8 -*-
"""PE-T31 — citation/claim verifier scaffold (log-only).

No LLM or NLI model is called here. The default ``NullVerifier`` returns
``unknown`` for every pair; a future real verifier can implement the same tiny
protocol. ``CITATION_VERIFIER_MODE`` is ``off`` by default; ``log`` runs the
verifier after generation and records the result without changing the answer or
any citation.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, Sequence

from agentic_v2 import citations

logger = logging.getLogger(__name__)

ALLOWED_STATUSES = ("supported", "unsupported", "unknown")
MAX_CLAIMS = 20
MAX_PAIRS = 40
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


def get_verifier(mode: Optional[str]) -> Optional[CitationVerifier]:
    """Factory: off → None, log → NullVerifier (no real model in this release)."""
    normalized = str(mode or "off").strip().lower()
    if normalized not in ("off", "log"):
        normalized = "off"
    if normalized == "off":
        return None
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
        "claim_count": len(units),
        "pair_count": pairs,
        "status_counts": status_counts,
        "results": results,
    }


def summary_message(verification: Dict[str, Any]) -> str:
    counts = verification.get("status_counts") or {}
    return (
        "citation verifier (log-only) name={} claims={} pairs={} "
        "supported={} unsupported={} unknown={}"
    ).format(
        verification.get("verifier"),
        verification.get("claim_count", 0),
        verification.get("pair_count", 0),
        counts.get("supported", 0),
        counts.get("unsupported", 0),
        counts.get("unknown", 0),
    )


__all__ = [
    "ALLOWED_STATUSES",
    "ClaimUnit",
    "CitationVerifier",
    "FakeVerifier",
    "MAX_CLAIMS",
    "MAX_PAIRS",
    "NullVerifier",
    "VerificationResult",
    "extract_claim_units",
    "get_verifier",
    "summary_message",
    "verify_answer",
]
