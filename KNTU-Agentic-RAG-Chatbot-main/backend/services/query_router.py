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

# ---------------------------------------------------------------------------
# Adaptive rerank complexity classifier (deterministic, no LLM call).
#
# Classifies a retrieval question into simple / normal / complex so the
# agentic pipeline can size its rerank candidate pool and query count.  The
# classifier is deliberately conservative: any recognised hard signal (table
# intent, multi-part wording, comparison, enumeration, condition, multi-hop,
# arithmetic or a history-dependent follow-up) pins the question to
# ``complex``.  Only short, single-clause factual questions become ``simple``;
# everything else falls back to ``normal``.
# ---------------------------------------------------------------------------
COMPLEXITY_VERSION = "rerank-budget-v1"
COMPLEXITIES = ("simple", "normal", "complex")

_HISTORY_REFERENTIAL_RE = re.compile(
    r"(?<![\w])(?:این|آن|همان|همین|مگه|مگر|چرا|میگی|می‌گی|گفتی|گفتید|"
    r"جواب|پاسخ|همچنین|ادامه|دیگه|دیگر|همون|"
    r"این‌طور|آن‌طور|چیکار|بکنم|اونم|کدومش|کدامش|"
    r"جزوش|نرخش|مهلتش|شرایطش|مدتش|تعدادش|سقفش|مقدارش|حکمش|"
    r"وضعیتش|شرطش|قوانینش|مقرراتش|واحدش|واحدهایش|درسش|"
    r"نمره‌اش|شهریه‌اش|هزینه‌اش|پروژه‌اش|موضوعش|عنوانش)(?![\w])"
)
# Generic Persian possessive enclitic (e.g. «مهلتش», «نرخش») when attached to a
# longer token; excludes common non-possessive words ending in ش.
_NON_POSSESSIVE_SH = {
    "دانش", "کاهش", "افزایش", "بخش", "نقش", "خواهش", "تلاش", "گزارش",
    "آسایش", "نمایش", "پایش", "خوش", "آتش", "کاش", "معاش", "سرکش",
}
_HISTORY_POSSESSIVE_RE = re.compile(r"(?<![\w])([آ-یa-zA-Z]{3,}ش)(?![\w])")
_HISTORY_CONTINUATION_RE = re.compile(r"^\s*(?:و|یا|پس|اما|ولی|در\s*ضمن)\s+")

# Tokens that carry no standalone retrieval topic in a follow-up question.
# Used only to decide whether a dependent follow-up is elliptical enough to
# retrieve with the condensed query alone (single arm / single rerank query).
_FOLLOWUP_FILLER = {
    "از", "به", "با", "در", "را", "که", "و", "یا", "هم", "تا", "برای",
    "این", "آن", "همان", "همین", "دیگر", "دیگه", "همون", "بعد", "قبل",
    "پس", "اما", "ولی", "چه", "چند", "چقدر", "چقدره", "چیست", "چیه",
    "آیا", "کدام", "کدوم", "چگونه", "چطور", "چطوره", "چطوری", "چرا",
    "است", "هست", "باشد", "شود", "میشود", "می‌شود", "میشه", "می‌شه",
    "باید", "بکنم", "کنم", "دارد", "دارند", "بود", "کرد", "کند", "شده",
    "مورد", "باره", "درباره", "لطفا", "لطفاً", "یک", "او", "من", "ما",
    "شما", "آنها", "اینها", "چیکار", "چیکار", "یعنی", "حالا", "الان",
}
_FOLLOWUP_TOKEN_RE = re.compile(r"[آ-یA-Za-z0-9]+")


def is_elliptical_followup(question: Any) -> bool:
    """True when a dependent follow-up's raw wording is mostly referential.

    Such turns (e.g. «شرایطش چیه؟», «مهلتش چقدره؟», «و برای ارشد چطوره؟»)
    should retrieve with the condensed standalone query only: one search arm
    and one rerank query.  Turns with an explicit new topic (e.g. «واحدهای
    تابستان هم جزوش حساب میشه؟») stay on the dual-arm anchored path.
    """
    text = normalize_question(question)
    if not text:
        return False
    if len(text) <= 24:
        return True
    content = [
        token
        for token in _FOLLOWUP_TOKEN_RE.findall(text)
        if len(token) >= 2
        and token not in _FOLLOWUP_FILLER
        and not _INTERROGATIVE_RE.fullmatch(token)
    ]
    # Keep explicit topic pivots (e.g. «و دورهٔ دکترای پژوهش‌محور چطور؟»,
    # «و برای دستیار آموزشی شدن چه معدلی...») on the dual-arm path; they
    # carry a new domain topic that benefits from the raw arm.
    return len(content) <= 2

_TABLE_LIKE_RE = re.compile(
    r"جمع\s+واحد|چند\s+واحد|تعداد\s+واحد|واحد\s+است|واحد\s+را|"
    r"پیش\s*نیاز|پیشنیاز|هم\s*نیاز|همنیاز|"
    r"برنامه\s+پیشنهادی|نیم\s*سال(?:ی)?\s+پیشنهاد|"
    r"کد\s+درس|نام\s+درس|"
    r"درس\s*[«\"“][^»\"”]{1,80}[»\"”]|"
    r"دروس\s+(?:عمومی|پایه|تخصصی|اختیاری|اجباری|الزامی)"
)
_MULTI_PART_RE = re.compile(
    r"(?:^|\s)و\s+(?:چه|چند|چقدر|آیا|با|در|چگونه|چطور|کجا|کدام|کی)(?![\w])|"
    r"همچنین|علاوه\s+بر|به\s+علاوه|هم\s+.*\s+و\s+هم"
)
_INTERROGATIVE_RE = re.compile(
    r"(?<![\w])(?:چه|چند|چقدر|چقدره|چیست|چیه|کدام|آیا|چگونه|چطور|چطوری|"
    r"کجا|کیست|کی|چرا)(?![\w])"
)
_COMPARISON_RE = re.compile(
    r"تفاوت|فرق|مقایسه|بهتر|کدام\s+بیشتر|کدام\s+کمتر|"
    r"بیشتر\s+است\s+یا|کمتر\s+است\s+یا|نسبت\s+به|در\s+مقابل|در\s+برابر|"
    r"یا\s+نه|حداقل\s+و\s+حداکثر|حداکثر\s+و\s+حداقل|چه\s+تفاوتی"
)
_ENUMERATION_RE = re.compile(
    r"لیست|فهرست|چه\s+کسانی|چه\s+موارد|چه\s+اقلام|موارد|شرایط|شروط|"
    r"اقسام|انواع|دسته|همه|تمام|شامل\s+چه|عبارتند\s+از|"
    r"ذکر\s+کنید|نام\s+ببرید|توضیح|جزئیات|مراحل|فرآیند|فرایند|رویه|"
    r"نحوه|چگونه|چطور|چطوری|از\s+چه\s+طریق|به\s+چه\s+صورت|"
    r"چه\s+تسهیلات|چه\s+مدارک|چه\s+مدرک|چه\s+اقدامی|چه\s+نمره‌ای|"
    r"چه\s+تأثیری|چه\s+تاثیری"
)
_CONDITIONAL_RE = re.compile(
    r"(?<![\w])اگر(?![\w])|در\s+صورت|در\s+صورتی|چنانچه|هرگاه|"
    r"به\s+شرط|مشروط\s+به|(?<![\w])مگر(?![\w])|در\s+غیر\s+این\s+صورت|"
    r"چه\s+زمانی|در\s+چه\s+صورت|در\s+چه\s+موارد|در\s+چه\s+بازه|"
    r"با\s+چه\s+شرایطی|چه\s+شرایطی|با\s+چه\s+محدودیتی|چه\s+محدودیتی"
)
_MULTI_HOP_RE = re.compile(
    r"علاوه\s+بر|هم\s*زمان|پس\s+از|قبل\s+از|بعد\s+از|پیش\s+از|"
    r"چه\s+تأثیری|چه\s+تاثیری|تأثیر|تاثیر|منجر\s+به|منتهی\s+به|"
    r"رابطه\s+.*\s+با|ارتباط\s+.*\s+با|در\s+ارتباط\s+با|ملاک|مبنای"
)
_ARITHMETIC_RE = re.compile(
    r"محاسبه|جمع|مجموع|تفریق|کسر|ضرب|تقسیم|درصد|نسبت|ضریب|"
    r"چند\s+برابر|با\s+احتساب|احتساب|اضافه\s+می|کاهش\s+می|افزایش\s+می|"
    r"بیشتر\s+می\s+شود|کمتر\s+می\s+شود"
)
_NUMBER_RE = re.compile(r"[0-9]+")


@dataclass(frozen=True)
class ComplexityDecision:
    """Deterministic rerank-budget classification result."""

    complexity: str
    reasons: tuple[str, ...] = ()
    table_intent: bool = False
    history_dependency: str = "none"  # none | self_contained | dependent
    word_count: int = 0
    char_length: int = 0
    version: str = COMPLEXITY_VERSION


def classify_history_dependency(
    question: Any, history: Optional[Sequence[Any]] = None
) -> str:
    """Return ``none`` / ``self_contained`` / ``dependent`` for a follow-up.

    Mirrors :func:`agentic_v2.pipeline.policy_history` so the retrieval budget
    and the policy-history gate agree on when a turn truly depends on history.
    """
    if not history:
        return "none"
    text = normalize_question(question)
    if not text:
        return "dependent"
    words = text.split()
    if len(words) <= 3 or len(text) <= 24:
        return "dependent"
    if _HISTORY_CONTINUATION_RE.match(text):
        return "dependent"
    if _HISTORY_REFERENTIAL_RE.search(text):
        return "dependent"
    for token in _HISTORY_POSSESSIVE_RE.findall(text):
        if token not in _NON_POSSESSIVE_SH:
            return "dependent"
    return "self_contained"


def classify_rerank_complexity(
    question: Any, history: Optional[Sequence[Any]] = None
) -> ComplexityDecision:
    """Classify a retrieval question for adaptive rerank budgeting.

    Conservative by design: any suspicious multi-part/table/conditional/
    multi-hop/arithmetic wording becomes ``complex``; only short single-ask
    factual questions without hard signals become ``simple``.
    """
    raw = str(question or "")
    text = normalize_question(raw)
    words = text.split() if text else []
    word_count = len(words)
    char_length = len(text)
    table_intent = bool(text) and prompt_registry.wants_table(text)
    history_dependency = classify_history_dependency(raw, history)

    reasons: list[str] = []
    if table_intent:
        reasons.append("table_intent")
    if text and _TABLE_LIKE_RE.search(text):
        reasons.append("table_like")
    if text and (raw.count("\n") >= 1 or text.count("؟") + text.count("?") >= 2):
        reasons.append("multi_part")
    elif text and (
        _MULTI_PART_RE.search(text)
        or len(_INTERROGATIVE_RE.findall(text)) >= 2
    ):
        reasons.append("multi_part")
    if text and _COMPARISON_RE.search(text):
        reasons.append("comparison")
    if text and _ENUMERATION_RE.search(text):
        reasons.append("enumeration")
    if text and _CONDITIONAL_RE.search(text):
        reasons.append("conditional")
    if text and _MULTI_HOP_RE.search(text):
        reasons.append("multi_hop")
    if text and (
        _ARITHMETIC_RE.search(text)
        or len(_NUMBER_RE.findall(text)) >= 3
    ):
        reasons.append("numeric_multi_step")
    if word_count > 15 or char_length > 105:
        reasons.append("long_question")
    if history_dependency == "dependent":
        reasons.append("followup_dependent")

    if reasons:
        complexity = "complex"
    elif char_length <= 55 and word_count <= 7:
        complexity = "simple"
    else:
        complexity = "normal"
    return ComplexityDecision(
        complexity=complexity,
        reasons=tuple(reasons),
        table_intent=table_intent,
        history_dependency=history_dependency,
        word_count=word_count,
        char_length=char_length,
    )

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
    "COMPLEXITIES",
    "COMPLEXITY_VERSION",
    "ROUTER_VERSION",
    "ROUTES",
    "ComplexityDecision",
    "RouteDecision",
    "classify_history_dependency",
    "classify_no_source",
    "classify_question",
    "classify_rerank_complexity",
    "decision_for_route",
    "is_elliptical_followup",
    "is_enforced",
    "normalize_question",
    "policy_metadata",
    "resolve_route",
]
