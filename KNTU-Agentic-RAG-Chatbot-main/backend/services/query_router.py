# -*- coding: utf-8 -*-
"""C4 deterministic pre-router.

Handles the four unambiguous buckets without an LLM or retrieval call:

* empty question  → clarify
* greeting/thanks → social
* clearly off-topic question → redirect
* retrieval returned zero sources → decline

Everything else returns ``None`` and continues through the normal pipeline.
The classifier is deliberately conservative: an in-scope keyword cancels an
out-of-scope match, so a real academic question is never redirected by one
incidental word.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence

from prompts import registry as prompt_registry

ROUTER_VERSION = "c4-router-v1"
ROUTES = ("empty", "social", "out_of_scope", "no_source")

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_AR_TO_FA = str.maketrans({"ي": "ی", "ك": "ک"})
_PUNCT_ONLY = re.compile(r"^[\s؟?!.،,;:…\-_/\\]+$")
_SOCIAL_START = re.compile(
    r"^(?:سلام|درود|سلام\s+علیکم|وقت\s+بخیر|صبح\s+بخیر|ظهر\s+بخیر|عصر\s+بخیر|شب\s+بخیر)"
    r"(?:\s|$|[،,!؟?])"
)
_SOCIAL_FULL = re.compile(
    r"^(?:سلام|درود|سلام\s+علیکم|وقت\s+بخیر|صبح\s+بخیر|ظهر\s+بخیر|عصر\s+بخیر|شب\s+بخیر|"
    r"ممنون|مرسی|متشکرم|تشکر|سپاسگزارم|خداحافظ|خدانگهدار|بدرود|خوبی|چطوری|"
    r"حالت\s+چطوره|چه\s+خبر|تو\s+کی\s+هستی|شما\s+کی\s+هستید|اسمت\s+چیه)[\s!،.؟?]*$"
)
_SOCIAL_THANKS = re.compile(r"^(?:ممنون|مرسی|متشکرم|تشکر|سپاسگزارم)")
_SOCIAL_FAREWELL = re.compile(r"^(?:خداحافظ|خدانگهدار|بدرود)")
_SOCIAL_IDENTITY = re.compile(
    r"^(?:تو\s+کی\s+هستی|شما\s+کی\s+هستید|اسمت\s+چیه|چه\s+کاری\s+می\s*تونی\s+بکنی)"
)

# Strong off-topic phrases. Matched only when no in-scope keyword is present.
# Deliberately phrase-level: broad words like "هوا"/"بازی"/"ماشین" also occur
# in legitimate course names ("هواپیما", "بازیابی", "ماشین حساب").
_OUT_OF_SCOPE = (
    "آب و هوا", "وضعیت هوا", "دمای هوا", "هوای امروز", "هوای فردا",
    "هوا فردا", "هوا چطور", "باران", "برف",
    "فوتبال", "والیبال", "بسکتبال", "لیگ",
    "فیلم سینمایی", "سریال تلویزیونی", "سینما", "موسیقی", "آهنگ", "کنسرت",
    "انتخابات", "رئیس جمهور", "مجلس", "سیاست کشور",
    "بورس", "بیت کوین", "بیتکوین", "ارز دیجیتال", "قیمت دلار", "قیمت طلا", "سکه",
    "دستور پخت", "آشپزی", "رستوران",
    "پزشک", "دارو", "بیماری", "کرونا", "درمان", "علائم",
    "هک", "کد نویسی", "کدنویسی",
    "هتل", "بلیط", "تور", "گردشگری",
    "قیمت خودرو", "خرید خودرو", "قیمت بنزین",
    "فال", "طالع", "جادو",
    "دانلود", "اینستاگرام", "تلگرام", "واتساپ", "یوتیوب",
)

# Any of these means the question is in the university/education domain.
_IN_SCOPE = (
    "دانشگاه", "دانشجو", "دانشجوی", "آموزش", "آموزشی", "مقرره", "مقررات",
    "آیین", "آئین", "شیوه", "دستورالعمل", "ضوابط", "الحاقیه",
    "دوره", "مقطع", "کارشناسی", "ارشد", "دکتری", "دکترا",
    "واحد", "درس", "دروس", "امتحان", "آزمون", "نمره", "معدل",
    "پایان نامه", "پایان‌نامه", "رساله", "پروژه", "سمینار",
    "انتقال", "مهمان", "مهمانی", "مرخصی", "حذف", "مشروط", "شهریه",
    "ثبت نام", "ثبت‌نام", "نیمسال", "ترم", "استاد", "هیئت علمی",
    "دانشکده", "کتابخانه", "خوابگاه", "کارپوشه", "سامانه", "پردیس",
    "کمیسیون", "استعداد درخشان", "شاهد", "ایثارگر", "دستیار آموزشی",
    "مهندسی", "رشته", "گرایش", "دانش‌آموخته", "فارغ‌التحصیل", "فارغ التحصیل",
    "فرم", "کاربرگ", "گواهی", "مدرک", "مدارک", "ثبت",
)

_ANSWERS = {
    "empty": (
        "سؤال شما خالی است. لطفاً سؤال خود را دربارهٔ مقررات آموزشی دانشگاه "
        "بنویسید تا بتوانم کمک کنم."
    ),
    "social": (
        "سلام! در زمینهٔ مقررات آموزشی دانشگاه در خدمت شما هستم. "
        "سؤال خود را دربارهٔ مقاطع، دروس، امتحانات یا فرآیندهای آموزشی بپرسید."
    ),
    "out_of_scope": (
        "فقط در حوزهٔ مقررات آموزشی دانشگاه می‌توانم کمک کنم. "
        "لطفاً سؤال خود را دربارهٔ مقررات، مقاطع یا فرآیندهای آموزشی بپرسید."
    ),
    "no_source": (
        prompt_registry.ABSTENTION_PHRASE
        + " اگر سؤال دیگری دربارهٔ مقررات آموزشی دارید، بپرسید."
    ),
}
_DECISIONS = {
    "empty": "clarify",
    "social": "social",
    "out_of_scope": "redirect",
    "no_source": "decline",
}


@dataclass(frozen=True)
class RouteDecision:
    route: str
    decision: str
    answer_markdown: str
    confidence: float = 1.0
    source: str = "deterministic_router"
    risk_flags: tuple[str, ...] = ()


def normalize_question(value: Any) -> str:
    text = str(value or "").translate(_AR_TO_FA).translate(_FA_DIGITS)
    text = text.replace("\u200c", " ")
    return " ".join(text.split()).strip()


def _has_any(text: str, words: Sequence[str]) -> bool:
    return any(word in text for word in words)


def _is_social(text: str) -> bool:
    if _SOCIAL_FULL.match(text):
        return True
    if len(text) > 40 and not _SOCIAL_THANKS.match(text):
        return False
    if _SOCIAL_START.match(text) and not _has_any(text, _IN_SCOPE):
        return True
    if _SOCIAL_THANKS.match(text) and len(text) <= 60 and not _has_any(text, _IN_SCOPE):
        return True
    if _SOCIAL_FAREWELL.match(text) and len(text) <= 30:
        return True
    if _SOCIAL_IDENTITY.match(text):
        return True
    return False


def classify_question(question: Any) -> Optional[str]:
    """Return ``empty``/``social``/``out_of_scope`` or ``None`` to continue."""
    text = normalize_question(question)
    if not text or _PUNCT_ONLY.match(text):
        return "empty"
    if _is_social(text):
        return "social"
    if _has_any(text, _OUT_OF_SCOPE) and not _has_any(text, _IN_SCOPE):
        return "out_of_scope"
    return None


def classify_no_source(sources: Optional[Sequence[Any]]) -> Optional[str]:
    return "no_source" if not sources else None


def resolve_route(question: Any, mode: str) -> Optional[str]:
    """Apply the C4 mode; ``shadow`` classifies but never short-circuits."""
    mode = str(mode or "enforce").strip().lower()
    if mode not in ("off", "shadow", "enforce"):
        mode = "enforce"
    if mode == "off":
        return None
    return classify_question(question)


def is_enforced(mode: str) -> bool:
    return str(mode or "").strip().lower() == "enforce"


def decision_for_route(route: str) -> RouteDecision:
    if route not in ROUTES:
        raise ValueError("unknown route: {}".format(route))
    return RouteDecision(
        route=route,
        decision=_DECISIONS[route],
        answer_markdown=_ANSWERS[route],
        confidence=1.0,
        risk_flags=(route,),
    )


def policy_metadata(decision: RouteDecision) -> Dict[str, Any]:
    return {
        "decision": decision.decision,
        "confidence": decision.confidence,
        "policy_version": ROUTER_VERSION,
        "mode": "deterministic",
        "degraded": False,
        "risk_flags": list(decision.risk_flags),
    }


__all__ = [
    "ROUTER_VERSION",
    "ROUTES",
    "RouteDecision",
    "classify_no_source",
    "classify_question",
    "decision_for_route",
    "is_enforced",
    "normalize_question",
    "policy_metadata",
    "resolve_route",
]
