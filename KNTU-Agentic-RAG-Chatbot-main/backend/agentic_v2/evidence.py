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

import httpx

import config

logger = logging.getLogger(__name__)

ALLOWED_LEVELS = ("sufficient", "partial", "none")

PROMPT = """تو یک ارزیاب شواهد هستی. فقط با توجه به «شواهد» تصمیم بگیر آیا برای
پاسخ دادن به «سؤال» اطلاعات کافی وجود دارد. از دانش بیرونی استفاده نکن.
خروجی فقط یک JSON:
{{"level": "sufficient|partial|none", "confidence": 0.0-1.0, "reason": "کوتاه"}}

- sufficient: شواهد مستقیماً و کامل به سؤال پاسخ می‌دهد.
- partial: بخشی از پاسخ در شواهد هست ولی برای پاسخ کامل کافی نیست.
- none: شواهد به سؤال ربطی ندارد یا پاسخ در آن نیست.

سؤال:
{question}

شواهد:
{evidence}
"""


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
    headers = {"Content-Type": "application/json"}
    api_key = getattr(config, "LMSTUDIO_API_KEY", "") or ""
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 200,
        "messages": [{"role": "user", "content": prompt}],
    }
    text = None
    last_exc: Exception = RuntimeError("not attempted")
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(
                    f"{base}/chat/completions", json=payload, headers=headers
                )
                response.raise_for_status()
                text = response.json()["choices"][0]["message"]["content"]
            break
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            if attempt == 0:
                import asyncio

                await asyncio.sleep(1.0)
                continue
            break
        except Exception as exc:  # noqa: BLE001 — never break a turn
            last_exc = exc
            break
    if text is None:
        logger.debug("evidence assessor failed: %s", last_exc)
        return EvidenceAssessment(
            "unknown", 0.0, f"assessor unavailable: {type(last_exc).__name__}"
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


__all__ = ["ALLOWED_LEVELS", "EvidenceAssessment", "apply_sufficiency", "assess"]
