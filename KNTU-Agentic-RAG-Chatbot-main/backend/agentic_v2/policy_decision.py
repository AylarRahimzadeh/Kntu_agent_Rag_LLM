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
from services import source_metadata, system_events

from agentic_v2 import citations as citation_parser

logger = logging.getLogger(__name__)

SCHEMA_VERSION = "policy-decision-v1"
REPAIR_INSTRUCTION = (
    "خروجی قبلی JSON معتبر نبود. فقط یک شیء JSON معتبر با همان schema برگردان؛ "
    "بدون code fence و بدون هیچ متن اضافه."
)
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

# Persian free-text refusal variants emitted by the live policy prompt
# (rule 4 asks the model to say «در مستندات فعلی نیست», not the exact frozen
# ABSTENTION_PHRASE).  Detection is intentionally limited to uncited answers so
# a grounded answer that contains «وجود ندارد [1]» is never downgraded.
_FA_NORMALIZE = str.maketrans({
    "ي": "ی",
    "ك": "ک",
    "\u200c": " ",
    "\u200e": " ",
    "\u200f": " ",
})
_REFUSAL_PATTERNS = (
    re.compile(
        r"در\s+مستندات(?:\s+(?:فعلی|موجود|آموزشی))?"
        r"[^.!؟?\n]{0,180}?"
        r"(?:وجود\s+ندارد|وجود\s+ندارند|یافت\s+نشد|یافت\s+نشده|"
        r"موجود\s+نیست|ارائه\s+نشده|در\s+دسترس\s+نیست|"
        r"مشخص\s+نشده|ذکر\s+نشده|بیان\s+نشده|نیست)"
    ),
    re.compile(
        r"(?:اطلاعاتی|اطلاعات|پاسخ|جواب|موردی|مطلبی)"
        r"[^.!؟?\n]{0,140}?"
        r"(?:وجود\s+ندارد|یافت\s+نشد|موجود\s+نیست|"
        r"در\s+دسترس\s+نیست|ارائه\s+نشده|مشخص\s+نشده|"
        r"ندارم|ندارد)"
    ),
    re.compile(
        r"(?:پاسخ|اطلاعات)\s+این\s+(?:سوال|پرسش)"
        r"[^.!؟?\n]{0,90}?"
        r"(?:یافت\s+نشد|وجود\s+ندارد|موجود\s+نیست|در\s+دسترس\s+نیست)"
    ),
)
_HANDOFF_RE = re.compile(
    r"(?:با|به)\s+(?:واحد|اداره|دفتر|معاونت|امور\s+دانشجویی|آموزش\s+دانشکده)"
    r"[^.!؟?\n]{0,120}?(?:تماس|مراجعه|پیگیری)|"
    r"(?:تماس|مراجعه)\s+(?:بگیرد|بگیرید|بگیر|کنید|کن)"
)


def _normalize_fa_text(value: Any) -> str:
    text = str(value or "").translate(_FA_NORMALIZE)
    return re.sub(r"\s+", " ", text).strip()


def _is_refusal_text(text: str) -> bool:
    normalised = _normalize_fa_text(text)
    return any(pattern.search(normalised) for pattern in _REFUSAL_PATTERNS)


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

    has_exact_abstention = (
        prompt_registry.ABSTENTION_PHRASE in text
        or prompt_registry.ABSTENTION_PHRASE in _normalize_fa_text(text)
    )
    if has_exact_abstention or (_is_refusal_text(text) and not citations):
        decision = "decline"
        confidence = 0.8
        risk_flags.append("abstention_phrase" if has_exact_abstention else "refusal_pattern")
    elif citations:
        decision = "answer"
        confidence = min(0.9, 0.5 + 0.1 * len(citations))
    elif _SOCIAL_RE.search(question or "") and len(text) <= 240:
        decision = "social"
        confidence = 0.7
    elif _REDIRECT_RE.search(text) or _HANDOFF_RE.search(_normalize_fa_text(text)):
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


def _with_risk_flags(
    decision: PolicyDecision, extra: Sequence[str]
) -> List[str]:
    return list(dict.fromkeys(list(decision.risk_flags) + list(extra)))


STALE_ONLY_MESSAGE = (
    "پاسخ قابل اتکا نیست: منبعی که پیدا شد منسوخ یا منقضی است. "
    "لطفاً آخرین نسخهٔ آیین‌نامه را از آموزش بگیرید یا سؤال را دقیق‌تر بپرسید."
)
STALE_DISCLAIMER = (
    "⚠️ بخشی از این پاسخ بر اساس سند منسوخ/قدیمی است؛ "
    "آخرین نسخه را از آموزش بررسی کنید."
)
SENSITIVE_DISCLAIMER = (
    "این پاسخ فقط راهنمای اطلاعاتی است و جای تصمیم رسمی واحد آموزش/حقوقی را "
    "نمی‌گیرد."
)
SENSITIVE_TOPICS = (
    "انضباط", "تنبیه", "اخراج", "تعلیق", "شهریه", "بورس", "وام",
    "شکایت", "حقوقی", "قضایی", "خسارت", "مجازات",
)


def enforce_policy_decision(
    decision: PolicyDecision,
    sources: Optional[List[Dict[str, Any]]] = None,
    *,
    min_confidence: float = 0.6,
    missing_citation_action: str = "clarify",
    today: Optional[Any] = None,
    question: Optional[str] = None,
) -> PolicyDecision:
    """Apply deterministic enforcement to a parsed structured decision.

    - degraded output → safe decline;
    - answer without a valid citation → clarify or decline;
    - low-confidence answer → clarify (or decline when there is no answer);
    - social/decline/redirect → all citations removed;
    - stale/expired cited sources → ``stale_source`` risk flag.
    """
    if decision.degraded:
        return safe_decline("degraded_policy_output")

    source_list = list(sources or [])
    num_sources = len(source_list)
    risk_flags = list(decision.risk_flags)
    repairs = list(decision.repairs)
    answer = decision.answer_markdown
    selected = [number for number in decision.citations if 1 <= number <= num_sources]

    def _rebuild(
        new_decision: str,
        new_answer: Optional[str] = None,
        new_citations: Optional[List[int]] = None,
        new_followup: Optional[str] = None,
        extra_risks: Optional[Sequence[str]] = None,
        extra_repairs: Optional[Sequence[str]] = None,
    ) -> PolicyDecision:
        risks = list(dict.fromkeys(
            risk_flags + list(extra_risks or [])
        ))
        return PolicyDecision(
            decision=new_decision,
            answer_markdown=answer if new_answer is None else new_answer,
            citations=list(selected if new_citations is None else new_citations),
            confidence=decision.confidence,
            missing_info=list(decision.missing_info),
            followup_question=(
                decision.followup_question if new_followup is None else new_followup
            ),
            risk_flags=risks,
            degraded=False,
            source=decision.source,
            repairs=list(dict.fromkeys(repairs + list(extra_repairs or []))),
        )

    # Non-answer decisions never carry citations or source cards.
    if decision.decision in ("social", "decline", "redirect"):
        cleaned = citation_parser.strip_citations(answer)
        if not cleaned.strip():
            cleaned = _SAFE_MESSAGES.get(decision.decision, prompt_registry.ABSTENTION_PHRASE)
        return _rebuild(
            decision.decision,
            new_answer=cleaned,
            new_citations=[],
            extra_risks=["citations_removed_for_non_answer"]
            if decision.citations else None,
            extra_repairs=["stripped_non_answer_citations"]
            if decision.citations else None,
        )

    if decision.decision == "clarify":
        text_citations = list(
            citation_parser.parse_citations(answer, num_sources).valid_indices
        )
        allowed = [number for number in selected if number in text_citations]
        if not allowed:
            allowed = text_citations
        return _rebuild(
            "clarify",
            new_citations=allowed,
            new_answer=answer or _SAFE_MESSAGES["clarify"],
        )

    # decision == "answer"
    if decision.confidence < float(min_confidence):
        risk_flags.append("low_confidence")
        if not answer.strip():
            return safe_decline("low_confidence_without_answer")
        text_citations = list(
            citation_parser.parse_citations(answer, num_sources).valid_indices
        )
        low_conf_citations = [
            number for number in selected if number in text_citations
        ]
        return _rebuild(
            "clarify",
            new_answer=answer,
            new_citations=low_conf_citations,
            new_followup=decision.followup_question or _SAFE_MESSAGES["clarify"],
            extra_risks=["low_confidence"],
            extra_repairs=["downgraded_answer_to_clarify"],
        )

    # An answer is grounded only when the answer TEXT carries at least one valid
    # citation that maps to a source card. JSON citations alone are not enough.
    text_citations = list(
        citation_parser.parse_citations(answer, num_sources).valid_indices
    )
    selected = [number for number in selected if number in text_citations]

    if not selected:
        risk_flags.append("answer_without_citation")
        if str(missing_citation_action).lower() == "decline":
            return safe_decline("answer_without_citation")
        return _rebuild(
            "clarify",
            new_answer=answer or _SAFE_MESSAGES["clarify"],
            new_citations=[],
            new_followup=decision.followup_question or _SAFE_MESSAGES["clarify"],
            extra_risks=["answer_without_citation"],
            extra_repairs=["downgraded_answer_to_clarify"],
        )

    stale = []
    for number in selected:
        source = source_list[number - 1]
        if source_metadata.validity_state(source, today=today) in ("stale", "expired"):
            stale.append(number)
    if stale:
        risk_flags.append("stale_source")
        # C3: never answer from stale evidence alone.
        if len(stale) == len(selected):
            return _rebuild(
                "decline",
                new_answer=STALE_ONLY_MESSAGE,
                new_citations=[],
                extra_risks=["stale_source", "only_stale_sources"],
                extra_repairs=["declined_stale_only"],
            )

    final_answer = answer
    repairs = []
    if stale:
        final_answer = STALE_DISCLAIMER + "\n\n" + final_answer
        repairs.append("stale_disclaimer_added")
    if question and any(topic in question for topic in SENSITIVE_TOPICS):
        final_answer = final_answer.rstrip() + "\n\n" + SENSITIVE_DISCLAIMER
        repairs.append("sensitive_disclaimer_added")

    return _rebuild(
        "answer",
        new_answer=final_answer if repairs else None,
        new_citations=selected,
        extra_risks=["stale_source"] if stale else None,
        extra_repairs=(
            ["enforced_citation_presence"] if selected else []
        ) + repairs,
    )


def policy_metadata(
    decision: PolicyDecision,
    *,
    policy_version: str,
    mode: str,
) -> Dict[str, Any]:
    """Small metadata dict persisted on ChatTurn and returned on done/query."""
    return {
        "decision": decision.decision,
        "confidence": float(decision.confidence),
        "policy_version": policy_version,
        "mode": mode,
        "degraded": bool(decision.degraded),
        "risk_flags": list(decision.risk_flags),
    }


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
    "REPAIR_INSTRUCTION",
    "SCHEMA_VERSION",
    "decision_from_answer",
    "enforce_policy_decision",
    "extract_json_object",
    "log_policy_decision",
    "parse_policy_decision",
    "policy_metadata",
    "safe_decline",
    "shadow_decision",
    "try_parse_policy_decision",
]
