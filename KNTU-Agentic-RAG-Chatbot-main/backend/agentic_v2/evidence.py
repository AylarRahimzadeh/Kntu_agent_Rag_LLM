# -*- coding: utf-8 -*-
"""C1 — evidence sufficiency for the current question.

A light LLM classifier answers one question: *do the retrieved sources contain
enough information to answer this question?*  It returns
``sufficient | partial | none`` plus a confidence, and never uses outside
knowledge.

Usage:
    assessment = await assess(question, sources)
    # mode=shadow  -> record only
    # mode=enforce -> none => decline, partial => clarify
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import config
from prompts import registry as prompt_registry
from services import llm_client

logger = logging.getLogger(__name__)

ALLOWED_LEVELS = ("sufficient", "partial", "none")

# Prompt identity for C1.  The frozen text lives in the prompt registry so
# evaluation reports bind to a versioned id instead of an unversioned constant.
_EVIDENCE_SPEC = prompt_registry.get_prompt_spec("evidence.sufficiency")
PROMPT_ID = _EVIDENCE_SPEC.id
PROMPT_VERSION = _EVIDENCE_SPEC.version
PROMPT_SHA256 = _EVIDENCE_SPEC.template_sha256
PROMPT = _EVIDENCE_SPEC.template


def prompt_metadata() -> Dict[str, str]:
    """Stable identity of the C1 evidence-sufficiency prompt."""
    return _EVIDENCE_SPEC.metadata()


@dataclass(frozen=True)
class EvidenceAssessment:
    level: str
    confidence: float
    reason: str
    assessor: str = "llm-lmstudio"


def _parse(text: str) -> Optional[Dict[str, Any]]:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    level = str(data.get("level") or "").strip().lower()
    if level not in ALLOWED_LEVELS:
        return None
    try:
        confidence = float(data.get("confidence"))
    except (TypeError, ValueError):
        confidence = 0.0
    return {
        "level": level,
        "confidence": max(0.0, min(1.0, confidence)),
        "reason": str(data.get("reason") or "")[:200],
    }


def _evidence_block(sources: Sequence[Dict[str, Any]], limit: int = 6) -> str:
    parts: List[str] = []
    for index, source in enumerate(list(sources)[:limit], start=1):
        parts.append(
            f"({index}) {str(source.get('excerpt') or '')[:1500]}"
        )
    return "\n\n".join(parts)


async def assess(
    question: str,
    sources: Sequence[Dict[str, Any]],
    *,
    timeout: float = 60.0,
) -> EvidenceAssessment:
    """Run the sufficiency classifier; fails *open* (no downgrade on errors)."""
    if not sources:
        return EvidenceAssessment("none", 1.0, "no sources retrieved")
    base = (getattr(config, "LMSTUDIO_BASE_URL", "") or "").rstrip("/")
    model = getattr(config, "LMSTUDIO_MODEL", "") or ""
    if not base or not model:
        return EvidenceAssessment("unknown", 0.0, "no assessor model configured")
    prompt = PROMPT.format(
        question=question[:1500], evidence=_evidence_block(sources)
    )
    try:
        text = await llm_client.chat(
            [{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=200,
            model=model,
            base_url=base,
            api_key=getattr(config, "LMSTUDIO_API_KEY", "") or "",
            timeout=timeout,
            retries=1,
            retry_backoff=1.0,
        )
    except Exception as exc:  # noqa: BLE001 — never break a turn
        logger.debug("evidence assessor failed: %s", exc)
        return EvidenceAssessment(
            "unknown", 0.0, f"assessor unavailable: {type(exc).__name__}"
        )
    parsed = _parse(text)
    if parsed is None:
        return EvidenceAssessment("unknown", 0.0, "unparseable assessor output")
    return EvidenceAssessment(
        parsed["level"], parsed["confidence"], parsed["reason"]
    )


def apply_sufficiency(decision, assessment: EvidenceAssessment, *, min_confidence: float = 0.6):
    """Downgrade an ``answer`` decision when the evidence is insufficient.

    ``unknown``/low-confidence assessments are ignored on purpose: C1 must not
    turn a verifier outage into false declines.
    """
    import copy

    if assessment.level == "unknown":
        return decision
    if assessment.confidence < float(min_confidence):
        return decision
    if decision.decision != "answer":
        return decision

    if assessment.level == "none":
        from agentic_v2 import policy_decision as pd

        return pd.safe_decline("insufficient_evidence")
    if assessment.level == "partial":
        updated = copy.deepcopy(decision)
        updated.decision = "clarify"
        updated.citations = []
        updated.followup_question = updated.followup_question or (
            "برای پاسخ دقیق، لطفاً سؤال را روشن‌تر بپرسید یا مقطع تحصیلی را ذکر کنید."
        )
        updated.risk_flags = list(dict.fromkeys(
            list(updated.risk_flags) + ["partial_evidence"]
        ))
        updated.repairs = list(dict.fromkeys(
            list(updated.repairs) + ["downgraded_to_clarify_insufficient_evidence"]
        ))
        return updated
    return decision


__all__ = [
    "ALLOWED_LEVELS",
    "EvidenceAssessment",
    "PROMPT",
    "PROMPT_ID",
    "PROMPT_SHA256",
    "PROMPT_VERSION",
    "apply_sufficiency",
    "assess",
    "prompt_metadata",
]
