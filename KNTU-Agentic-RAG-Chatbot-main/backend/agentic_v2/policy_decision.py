# -*- coding: utf-8 -*-
"""PE-T20 — structured policy decision schema + safe parser/validator.

The live policy call still produces free text.  This module provides a
structured *view* of that turn:

* :class:`PolicyDecision` is the canonical schema.
* :func:`parse_policy_decision` reads a JSON object from model text (including
  fenced JSON and surrounding prose), repairs common issues, filters
  out-of-range citations, and falls back to a safe ``decline`` with
  ``degraded=True`` when it cannot produce a valid decision.
* :func:`decision_from_answer` deterministically derives the same schema from
  the current free-text answer, so shadow mode works without changing the live
  prompt or adding an LLM call.

Nothing in this module mutates the live answer.  Shadow mode only logs.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator

from prompts import registry as prompt_registry
from services import system_events

logger = logging.getLogger(__name__)

SCHEMA_VERSION = "policy-decision-v1"
ALLOWED_DECISIONS: Tuple[str, ...] = (
    "answer",
    "clarify",
    "decline",
    "redirect",
    "social",
)

#: Common aliases a small model may emit instead of the canonical labels.
_DECISION_ALIASES = {
    "respond": "answer",
    "grounded_answer": "answer",
    "complete": "answer",
    "guide": "clarify",
    "clarification": "clarify",
    "ask": "clarify",
    "partial": "clarify",
    "honest_no": "decline",
    "no_answer": "decline",
    "abstain": "decline",
    "not_found": "decline",
    "out_of_scope": "redirect",
    "off_topic": "redirect",
    "irrelevant": "redirect",
    "greeting": "social",
    "smalltalk": "social",
    "chitchat": "social",
}

_SAFE_MESSAGES = {
    "social": "سلام! در زمینه مقررات آموزشی دانشگاه در خدمت شما هستم.",
    "decline": prompt_registry.ABSTENTION_PHRASE,
    "redirect": "فقط در حوزه مقررات آموزشی دانشگاه می‌توانم کمک کنم.",
    "clarify": "برای پاسخ دقیق‌تر، لطفاً مقطع، رشته یا سال تحصیلی خود را مشخص کنید.",
}

_CONTROL_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200e\u200f\u202a-\u202e]"
)
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)
_NUM_RE = re.compile(r"-?\d+")
_DIGIT_MAP = {ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}
_DIGIT_MAP.update({ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")})

_SOCIAL_RE = re.compile(
    r"^\s*(?:سلام|درود|ممنون|متشکرم|مرسی|خداحافظ|خدانگهدار|وقت\s*بخیر|صبح\s*بخیر)"
)
_REDIRECT_RE = re.compile(
    r"خارج\s+از\s+حوزه|فقط\s+در\s+حوزه|بی‌ربط|بی\s*ربط|موضوع\s+دانشگاه\s+نیست"
)


class PolicyDecision(BaseModel):
    """Canonical structured policy output (PP-T10 / PE-T20)."""

    model_config = ConfigDict(extra="ignore")

    decision: Literal["answer", "clarify", "decline", "redirect", "social"]
    answer_markdown: str = ""
    citations: List[int] = Field(default_factory=list)
    confidence: float = 0.0
    missing_info: List[str] = Field(default_factory=list)
    followup_question: Optional[str] = None
    risk_flags: List[str] = Field(default_factory=list)
    # Telemetry-only fields (not part of the roadmap's user-facing JSON shape).
    degraded: bool = False
    source: str = "model_json"
    repairs: List[str] = Field(default_factory=list)

    @field_validator("confidence")
    @classmethod
    def _clamp_confidence(cls, value: Any) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, min(1.0, number))


def _clean_text(value: Any, max_chars: int, *, allow_newlines: bool = False) -> str:
    if value is None:
        return ""
    text = _CONTROL_RE.sub("", str(value))
    if allow_newlines:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    else:
        text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    text = text.strip()
    if len(text) > max_chars:
        text = text[: max(0, max_chars - 1)].rstrip() + "…"
    return text


def _to_int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, str):
        translated = value.translate(_DIGIT_MAP)
        match = _NUM_RE.search(translated)
        if match:
            try:
                return int(match.group(0))
            except ValueError:
                return None
    return None


def _to_float(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        translated = value.translate(_DIGIT_MAP).strip().replace("٪", "")
        try:
            return float(translated)
        except ValueError:
            return None
    return None


def _string_list(value: Any, *, max_items: int = 10, max_chars: int = 64) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items: Sequence[Any] = re.split(r"[,،]", value)
    elif isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        return []
    out: List[str] = []
    for item in items:
        text = _clean_text(item, max_chars=max_chars)
        if text and text not in out:
            out.append(text)
        if len(out) >= max_items:
            break
    return out


def _normalize_decision(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = _clean_text(value, max_chars=32).lower()
    text = _DECISION_ALIASES.get(text, text)
    return text if text in ALLOWED_DECISIONS else None


def extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    """Extract the first useful JSON object from model text.

    Handles ```json fenced blocks, leading/trailing prose, and multiple
    objects (preferring one that contains ``decision``).
    """
    raw = (text or "").strip()
    if not raw:
        return None

    candidates: List[str] = [match.group(1).strip() for match in _FENCE_RE.finditer(raw)]
    candidates.append(raw)

    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except (TypeError, ValueError):
            data = None
        if isinstance(data, dict):
            return data

        decoder = json.JSONDecoder()
        fallback: Optional[Dict[str, Any]] = None
        for index, char in enumerate(candidate):
            if char != "{":
                continue
            try:
                data, _end = decoder.raw_decode(candidate[index:])
            except (TypeError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            if "decision" in data:
                return data
            if fallback is None:
                fallback = data
        if fallback is not None:
            return fallback
    return None


def _extract_citations_from_answer(answer: str, num_sources: int) -> Tuple[List[int], List[int]]:
    """Return (valid, hallucinated) indices using the production parser."""
    try:
        from agentic_v2 import policy_prompt as pp

        return (
            pp.cited_indices(answer, num_sources),
            pp.hallucinated_indices(answer, num_sources),
        )
    except Exception:  # noqa: BLE001 — telemetry must never break a turn
        return [], []


def _citations_from_value(value: Any) -> List[int]:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        values = list(value)
    elif isinstance(value, str):
        translated = value.translate(_DIGIT_MAP)
        values = _NUM_RE.findall(translated)
    else:
        values = [value]
    out: List[int] = []
    for item in values:
        number = _to_int(item)
        if number is not None and number not in out:
            out.append(number)
    return out


def _filter_citations(values: List[int], num_sources: int) -> Tuple[List[int], List[int]]:
    valid: List[int] = []
    invalid: List[int] = []
    for number in values:
        if 1 <= number <= num_sources:
            if number not in valid:
                valid.append(number)
        else:
            invalid.append(number)
    return valid, invalid


def safe_decline(reason: str) -> PolicyDecision:
    """Deterministic safe fallback: decline + degraded, never a guess."""
    return PolicyDecision(
        decision="decline",
        answer_markdown=prompt_registry.ABSTENTION_PHRASE,
        citations=[],
        confidence=0.0,
        missing_info=[],
        followup_question=None,
        risk_flags=[reason],
        degraded=True,
        source="fallback",
        repairs=[],
    )


def _decision_from_payload(
    data: Dict[str, Any], num_sources: int, question: str = ""
) -> Optional[PolicyDecision]:
    decision = _normalize_decision(data.get("decision"))
    if decision is None:
        return None

    repairs: List[str] = []
    risk_flags = _string_list(data.get("risk_flags"), max_items=12, max_chars=64)
    missing_info = _string_list(data.get("missing_info"), max_items=10, max_chars=64)

    raw_answer = data.get("answer_markdown")
    answer = _clean_text(raw_answer, 20000, allow_newlines=True)
    if raw_answer is None:
        repairs.append("missing_answer_markdown")
    if not answer:
        if decision == "answer":
            return safe_decline("missing_answer_markdown")
        answer = _SAFE_MESSAGES.get(decision, prompt_registry.ABSTENTION_PHRASE)
        repairs.append("filled_answer_markdown")

    raw_citations = data.get("citations")
    citation_values = _citations_from_value(raw_citations)
    citations, invalid = _filter_citations(citation_values, num_sources)
    if raw_citations is None:
        repairs.append("missing_citations")
    if invalid:
        risk_flags.append("citation_out_of_range")
        repairs.append("filtered_out_of_range_citations")

    text_citations, _ = _extract_citations_from_answer(answer, num_sources)
    added_from_text = False
    for number in text_citations:
        if number not in citations:
            citations.append(number)
            added_from_text = True
    if added_from_text:
        repairs.append("citations_merged_from_answer")

    raw_confidence = data.get("confidence")
    confidence = _to_float(raw_confidence)
    if confidence is None:
        confidence = 0.5
        repairs.append("missing_or_invalid_confidence")
    confidence = max(0.0, min(1.0, confidence))

    if data.get("missing_info") is None:
        repairs.append("missing_missing_info")
    if data.get("followup_question") is None:
        repairs.append("missing_followup_question")
    if data.get("risk_flags") is None:
        repairs.append("missing_risk_flags")

    followup = _clean_text(data.get("followup_question"), 500)
    followup = followup or None

    if decision == "answer" and not citations:
        risk_flags.append("answer_without_citation")
    if decision in ("social", "decline", "redirect") and citations:
        risk_flags.append("citations_on_non_answer")
    if prompt_registry.ABSTENTION_PHRASE in answer and decision != "decline":
        risk_flags.append("abstention_phrase_with_non_decline")

    # Deduplicate while keeping insertion order.
    risk_flags = list(dict.fromkeys(risk_flags))
    repairs = list(dict.fromkeys(repairs))

    return PolicyDecision(
        decision=decision,
        answer_markdown=answer,
        citations=citations,
        confidence=confidence,
        missing_info=missing_info,
        followup_question=followup,
        risk_flags=risk_flags,
        degraded=False,
        source="model_json",
        repairs=repairs,
    )


def try_parse_policy_decision(
    raw: str, num_sources: int, question: str = ""
) -> Optional[PolicyDecision]:
    """Parse a JSON decision, or return ``None`` when no usable JSON exists."""
    data = extract_json_object(raw)
    if data is None:
        return None
    return _decision_from_payload(data, num_sources, question)


def parse_policy_decision(
    raw: str, num_sources: int, question: str = ""
) -> PolicyDecision:
    """Parse/repair a model JSON decision; always returns a valid fallback."""
    if not (raw or "").strip():
        return safe_decline("empty_output")
    data = extract_json_object(raw)
    if data is None:
        return safe_decline("policy_parse_failed")
    decision = _decision_from_payload(data, num_sources, question)
    if decision is None:
        return safe_decline("invalid_decision")
    return decision


def _last_question_sentence(text: str) -> Optional[str]:
    parts = re.split(r"(?<=[؟?])\s+", text or "")
    for part in reversed(parts):
        if "?" in part or "؟" in part:
            cleaned = _clean_text(part, 500)
            return cleaned or None
    return None


def decision_from_answer(
    answer: str, question: str, num_sources: int
) -> PolicyDecision:
    """Deterministic shadow adapter for the current free-text live answer."""
    text = _clean_text(answer, 20000, allow_newlines=True)
    if not text:
        return safe_decline("empty_answer")

    citations, invalid = _extract_citations_from_answer(text, num_sources)
    risk_flags: List[str] = []
    if invalid:
        risk_flags.append("citation_out_of_range")

    if prompt_registry.ABSTENTION_PHRASE in text:
        decision = "decline"
        confidence = 0.8
        risk_flags.append("abstention_phrase")
    elif citations:
        decision = "answer"
        confidence = min(0.9, 0.5 + 0.1 * len(citations))
    elif _SOCIAL_RE.search(question or "") and len(text) <= 240:
        decision = "social"
        confidence = 0.7
    elif _REDIRECT_RE.search(text):
        decision = "redirect"
        confidence = 0.6
    else:
        decision = "clarify"
        confidence = 0.45
        if not citations:
            risk_flags.append("answer_without_citation")
        if "?" in text or "؟" in text:
            risk_flags.append("followup_present")

    followup = _last_question_sentence(text) if decision == "clarify" else None
    risk_flags = list(dict.fromkeys(risk_flags))

    return PolicyDecision(
        decision=decision,
        answer_markdown=text,
        citations=citations,
        confidence=confidence,
        missing_info=[],
        followup_question=followup,
        risk_flags=risk_flags,
        degraded=False,
        source="postprocess",
        repairs=[],
    )


def shadow_decision(answer: str, question: str, num_sources: int) -> PolicyDecision:
    """Prefer a real model JSON envelope; otherwise derive from free text."""
    parsed = try_parse_policy_decision(answer, num_sources, question)
    if parsed is not None:
        return parsed
    return decision_from_answer(answer, question, num_sources)


def log_policy_decision(
    decision: PolicyDecision,
    *,
    mode: str,
    policy_id: str,
    policy_version: str,
) -> None:
    """Log structured policy telemetry; degraded outcomes also hit system_events."""
    logger.info(
        "policy.decision mode=%s policy_id=%s policy_version=%s schema_version=%s "
        "decision=%s confidence=%.3f citations=%s degraded=%s source=%s "
        "risk_flags=%s repairs=%s answer_chars=%d",
        mode,
        policy_id,
        policy_version,
        SCHEMA_VERSION,
        decision.decision,
        decision.confidence,
        decision.citations,
        decision.degraded,
        decision.source,
        decision.risk_flags,
        decision.repairs,
        len(decision.answer_markdown),
    )
    if decision.degraded:
        system_events.record(
            "structured_policy_degraded",
            "خروجی structured policy معتبر نبود؛ fallback امن (decline) ثبت شد. "
            "mode={} decision={} confidence={:.2f} risk_flags={}".format(
                mode,
                decision.decision,
                decision.confidence,
                ",".join(decision.risk_flags) or "-",
            ),
            level="error",
        )


__all__ = [
    "ALLOWED_DECISIONS",
    "PolicyDecision",
    "SCHEMA_VERSION",
    "decision_from_answer",
    "extract_json_object",
    "log_policy_decision",
    "parse_policy_decision",
    "safe_decline",
    "shadow_decision",
    "try_parse_policy_decision",
]
