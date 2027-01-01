"""
RAG Service — the chat seam between the frontend and the engine.

Behaviour:
    * When a remote RAG service is configured AND reachable, retrieval runs
      remotely (`/search` → real reranked sources) and generation runs LOCALLY
      via LM Studio (`generation_service`), streamed token-by-token.
    * If LM Studio is down but retrieval worked, the answer degrades to an
      offline notice that still lists the real sources.
    * Otherwise (no remote, or remote unreachable) it transparently falls back
      to the built-in keyword mock, so the app still runs standalone.

`answer_events` is the streaming core (meta/token/final); `get_answer` drains it
for the legacy non-streaming path. The return shape (answer / sources /
agent_steps) is stable across both.

`agent_mode` routes here as before:
    - "rag"   → single-pass retrieve → rerank → (generate)
    - "multi" → planner → retriever → synthesizer (agent_steps trace returned)
"""

from __future__ import annotations

import itertools
import logging
import os
import time
from typing import Any, Dict, List, Optional

import config
from services import forms_service, generation_service, observability, query_expansion, query_router, rag_remote, settings_service, system_events, token_budget
from agentic_v2 import citation_verifier as cv

logger = logging.getLogger(__name__)

# User-visible message when the chat turn fails unexpectedly mid-stream.
ERROR_MESSAGE = "خطایی در تولید پاسخ رخ داد. لطفاً دوباره تلاش کنید."

# Each entry is a self-contained mock grounded answer. Answers are written in
# Markdown so the frontend renderer shows headings / bold / lists / quotes.
_MOCK_RESPONSES = [
    {
        "keywords": ["واحد", "فارغ", "فارغ‌التحصیل", "گذراندن", "میانگین کل", "۱۳۰", "130"],
        "answer": (
            "بر اساس **آیین‌نامه آموزشی دوره کارشناسی**، شرایط فراغت از تحصیل به شرح زیر است:\n\n"
            "- گذراندن حداقل **۱۳۰ واحد درسی** طبق برنامه مصوب شورای آموزشی\n"
            "- کسب **میانگین کل حداقل ۱۲** از ۲۰\n"
            "- گذراندن تمام دروس **اجباری** رشته\n\n"
            "> در صورتی که میانگین کل دانشجو در پایان دوره کمتر از ۱۲ باشد، مطابق تبصره‌ها امکان "
            "گذراندن درس‌های جبرانی بررسی می‌شود."
        ),
        "sources": [
            {
                "doc_name": "آیین‌نامه آموزشی.md",
                "excerpt": "ماده ۱: حداقل واحد لازم برای فارغ‌التحصیلی دانشجویان کارشناسی ۱۳۰ واحد می‌باشد.",
                "node_path": "فصل ۱ ‹ ماده ۱",
                "score": 0.94,
                "retriever": "rerank",
            },
            {
                "doc_name": "آیین‌نامه آموزشی.md",
                "excerpt": "تبصره ۲: میانگین کل دانشجو در هنگام فراغت از تحصیل نباید کمتر از ۱۲ باشد.",
                "node_path": "فصل ۱ ‹ ماده ۱ ‹ تبصره ۲",
                "score": 0.88,
                "retriever": "hybrid",
            },
        ],
    },
    {
        "keywords": ["انتقال", "مهمان", "مهمانی", "دانشگاه مبدأ", "دانشگاه مقصد"],
        "answer": (
            "طبق **مقررات انتقال و مهمانی**:\n\n"
            "1. انتقال دانشجو منوط به **موافقت دانشگاه مبدأ و مقصد** و تأیید گروه آموزشی است.\n"
            "2. انتقال پس از گذراندن **حداقل یک نیمسال تحصیلی** امکان‌پذیر است.\n"
            "3. مهمان شدن در دانشگاه دیگر برای حداکثر دو نیمسال و با حفظ سنوات مجاز است.\n\n"
            "درخواست باید پیش از شروع ثبت‌نام نیمسال به اداره آموزش ارائه شود."
        ),
        "sources": [
            {
                "doc_name": "مقررات انتقال و مهمانی.md",
                "excerpt": "ماده ۵: انتقال دانشجو منوط به موافقت دانشگاه مبدأ و مقصد است.",
                "node_path": "فصل ۲ ‹ ماده ۵",
                "score": 0.91,
                "retriever": "rerank",
            },
            {
                "doc_name": "مقررات انتقال و مهمانی.md",
                "excerpt": "ماده ۶: مهمان شدن دانشجو حداکثر برای دو نیمسال تحصیلی مجاز است.",
                "node_path": "فصل ۲ ‹ ماده ۶",
                "score": 0.83,
                "retriever": "dense",
            },
        ],
    },
    {
        "keywords": ["حذف", "حذف اضطراری", "حذف درس", "هفته", "اضطراری"],
        "answer": (
            "درباره **حذف درس**:\n\n"
            "- حذف عادی درس از **هفته سوم تا پایان هفته دهم** نیمسال امکان‌پذیر است.\n"
            "- دانشجو مجاز است در هر نیمسال حداکثر **دو درس** را حذف کند، مشروط بر اینکه "
            "تعداد واحدهای باقی‌مانده از **۱۲ واحد** کمتر نشود.\n"
            "- **حذف اضطراری** تنها در موارد خاص و با تأیید **استاد راهنما و اداره آموزش** انجام می‌شود."
        ),
        "sources": [
            {
                "doc_name": "آیین‌نامه آموزشی.md",
                "excerpt": "ماده ۱۲: حذف درس پس از هفته سوم تا پایان هفته دهم امکان‌پذیر است.",
                "node_path": "فصل ۳ ‹ ماده ۱۲",
                "score": 0.92,
                "retriever": "rerank",
            },
            {
                "doc_name": "آیین‌نامه آموزشی.md",
                "excerpt": "تبصره ۱: حذف اضطراری منوط به تأیید استاد راهنما و اداره آموزش است.",
                "node_path": "فصل ۳ ‹ ماده ۱۲ ‹ تبصره ۱",
                "score": 0.85,
                "retriever": "hybrid",
            },
        ],
    },
    {
        "keywords": ["مشروط", "مشروطی", "میانگین نیمسال", "کمیسیون"],
        "answer": (
            "**وضعیت مشروطی** بر اساس آیین‌نامه:\n\n"
            "- دانشجویی که **میانگین نیمسال** وی کمتر از **۱۲** باشد، مشروط تلقی می‌شود.\n"
            "- دانشجو حق دارد **حداکثر دو بار** در طول دوره مشروط شود.\n"
            "- در صورت **مشروطی سوم**، پرونده به **کمیسیون موارد خاص** ارجاع می‌شود.\n\n"
            "> دانشجوی مشروط در نیمسال بعد مجاز به انتخاب بیش از **۱۴ واحد** نیست."
        ),
        "sources": [
            {
                "doc_name": "آیین‌نامه مشروطی.md",
                "excerpt": "ماده ۸: دانشجویی که میانگین نیمسالی وی کمتر از ۱۲ باشد مشروط تلقی می‌شود.",
                "node_path": "فصل ۴ ‹ ماده ۸",
                "score": 0.93,
                "retriever": "rerank",
            },
            {
                "doc_name": "آیین‌نامه مشروطی.md",
                "excerpt": "تبصره ۳: دانشجوی مشروط در نیمسال بعد مجاز به انتخاب بیش از ۱۴ واحد نیست.",
                "node_path": "فصل ۴ ‹ ماده ۸ ‹ تبصره ۳",
                "score": 0.80,
                "retriever": "dense",
            },
        ],
    },
    {
        "keywords": ["مرخصی", "مرخصی تحصیلی", "سنوات", "نیمسال"],
        "answer": (
            "**مرخصی تحصیلی** طبق مقررات:\n\n"
            "- برای هر دانشجو حداکثر **دو نیمسال** در طول دوره مجاز است.\n"
            "- درخواست باید **پیش از شروع ثبت‌نام** هر نیمسال به اداره آموزش ارائه شود.\n"
            "- مدت مرخصی **جزو سنوات مجاز** تحصیلی محسوب می‌شود (مگر موارد خاص پزشکی).\n\n"
            "صدور مرخصی منوط به تأیید **استاد راهنما** است."
        ),
        "sources": [
            {
                "doc_name": "مقررات مرخصی تحصیلی.md",
                "excerpt": "ماده ۳: مرخصی تحصیلی حداکثر دو نیمسال در طول دوره مجاز است.",
                "node_path": "فصل ۱ ‹ ماده ۳",
                "score": 0.90,
                "retriever": "rerank",
            },
            {
                "doc_name": "مقررات مرخصی تحصیلی.md",
                "excerpt": "تبصره ۱: مدت مرخصی جزء سنوات مجاز تحصیلی محسوب می‌شود.",
                "node_path": "فصل ۱ ‹ ماده ۳ ‹ تبصره ۱",
                "score": 0.82,
                "retriever": "hybrid",
            },
        ],
    },
]

# Offline/mock regulation identity metadata. Keeps the year feature visible even
# when the RAG engine is unreachable (demo mode).
_MOCK_REGULATION_META = {
    "آیین‌نامه آموزشی.md": {
        "regulation_title": "آیین‌نامه آموزشی دوره کارشناسی",
        "regulation_key": "آیین‌نامه آموزشی دوره کارشناسی",
        "regulation_year": 1392,
        "approval_date": "1392/06/12",
        "issued_by": "شورای آموزشی دانشگاه",
    },
    "مقررات انتقال و مهمانی.md": {
        "regulation_title": "مقررات انتقال و مهمانی دانشجویان",
        "regulation_key": "مقررات انتقال و مهمانی دانشجویان",
        "regulation_year": 1394,
        "approval_date": "1394/03/18",
        "issued_by": "شورای آموزشی دانشگاه",
    },
    "آیین‌نامه مشروطی.md": {
        "regulation_title": "آیین‌نامه وضعیت مشروطی دانشجویان",
        "regulation_key": "آیین‌نامه وضعیت مشروطی دانشجویان",
        "regulation_year": 1396,
        "approval_date": "1396/08/02",
        "issued_by": "شورای آموزشی دانشگاه",
    },
    "مقررات مرخصی تحصیلی.md": {
        "regulation_title": "مقررات مرخصی تحصیلی",
        "regulation_key": "مقررات مرخصی تحصیلی",
        "regulation_year": 1395,
        "approval_date": "1395/05/11",
        "issued_by": "شورای آموزشی دانشگاه",
    },
}


def _augment_mock_source(source: Dict[str, Any]) -> Dict[str, Any]:
    item = dict(source)
    meta = _MOCK_REGULATION_META.get(item.get("doc_name", ""))
    if meta:
        item.update(meta)
    item["is_current"] = True
    return item


_cycle = itertools.cycle(_MOCK_RESPONSES)


def _match(question: str) -> dict:
    """Pick the most relevant mock by keyword overlap; fall back to round-robin."""
    q = question or ""
    best, best_hits = None, 0
    for entry in _MOCK_RESPONSES:
        hits = sum(1 for kw in entry["keywords"] if kw in q)
        if hits > best_hits:
            best, best_hits = entry, hits
    return best if best_hits > 0 else next(_cycle)


def _agent_steps(question: str, source_count: int) -> list[dict]:
    """Synthetic multi-agent trace, shown in the UI to illustrate the agentic flow."""
    snippet = (question or "").strip()
    if len(snippet) > 40:
        snippet = snippet[:40] + "…"
    return [
        {"name": "تحلیل پرسش", "detail": f"تجزیه و تشخیص نیت کاربر: «{snippet}»"},
        {"name": "بازنویسی پرس‌وجو", "detail": "تولید پرس‌وجوهای جایگزین برای پوشش بهتر اسناد"},
        {"name": "بازیابی ترکیبی", "detail": "جست‌وجوی BM25 و برداری و ادغام با RRF"},
        {"name": "بازرتبه‌بندی", "detail": f"رتبه‌بندی مجدد و انتخاب {source_count} منبع برتر با Cross-Encoder"},
        {"name": "تولید پاسخ", "detail": "ترکیب منابع و تولید پاسخ مستند با ذکر مواد قانونی"},
    ]


def _mock_answer(question: str, agent_mode: str, student_facts: Optional[dict] = None) -> dict:
    """Built-in keyword-matched mock — the standalone / offline fallback."""
    entry = _match(question)
    answer = entry["answer"]
    sources = [_augment_mock_source(s) for s in entry["sources"]]

    # Keep the regulation identity visible in the offline demo too.
    primary = sources[0] if sources else {}
    if primary.get("regulation_title") and primary.get("regulation_year"):
        answer = (
            f"> **مبنای پاسخ:** {primary['regulation_title']} "
            f"(مصوب {str(primary['regulation_year']).translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))})\n\n"
            + answer
        )

    # Inject Memory awareness into Mock responder
    if student_facts:
        facts_summary = " ،".join([f"{k}: {v}" for k, v in student_facts.items()])
        answer = f"*[بر اساس حافظه دانشجو: {facts_summary}]*\n\n" + answer

    agent_steps = None
    if agent_mode == "multi":
        agent_steps = _agent_steps(question, len(sources))
        answer = answer + (
            "\n\n---\n*این پاسخ در حالت **چند-عاملی** تولید شده است: پرسش تحلیل و بازنویسی شد، "
            "منابع به‌صورت ترکیبی بازیابی و بازرتبه‌بندی شدند، سپس پاسخ نهایی سنتز شد.*"
        )

    return {"answer": answer, "sources": sources, "agent_steps": agent_steps}


def _coerce_sources(raw: Any) -> List[Dict[str, Any]]:
    """Validate/normalise the remote source list into the frontend shape."""
    sources: List[Dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        try:
            score = float(item.get("score", 0.0))
        except (TypeError, ValueError):
            score = 0.0
        year = item.get("regulation_year")
        try:
            year = int(year) if year not in (None, "") else None
        except (TypeError, ValueError):
            year = None
        image_url = item.get("image_url")
        if image_url:
            image_url = str(image_url)
            if image_url.startswith("assets/"):
                image_url = "/static/" + image_url
        sources.append({
            "doc_name": str(item.get("doc_name", "")),
            "excerpt": str(item.get("excerpt", "")),
            "node_path": str(item.get("node_path", "")),
            "score": score,
            "retriever": str(item.get("retriever", "")),
            # Engine chunk identity — used by the agentic dual retrieval to
            # dedupe across the two search arms. None on older engines.
            "chunk_id": item.get("chunk_id"),
            "doc_id": item.get("doc_id"),
            # Regulation identity/validity metadata (None on older engines).
            "regulation_title": item.get("regulation_title"),
            "regulation_key": item.get("regulation_key"),
            "regulation_year": year,
            "approval_date": item.get("approval_date"),
            "amendment_date": item.get("amendment_date"),
            "issued_by": item.get("issued_by"),
            "is_current": item.get("is_current"),
            "status": item.get("status"),
            "effective_date": item.get("effective_date"),
            "valid_until": item.get("valid_until"),
            "parent_doc_id": item.get("parent_doc_id"),
            "superseded_by": item.get("superseded_by"),
            # Phase-3 source-card fields (None on older engines).
            "image_url": image_url,
            "page": item.get("page"),
            "article_no": item.get("article_no"),
            "note_no": item.get("note_no"),
            "chunk_kind": item.get("chunk_kind"),
            "topic": item.get("topic"),
            "doc_type": item.get("doc_type"),
            "status": item.get("status"),
            "degree": item.get("degree") or [],
            "year_label": item.get("year_label"),
            # Set by _search_real when the degree filter had to be relaxed.
            "filter_fallback": bool(item.get("filter_fallback", False)),
            # Node-coverage manifest — used by the no-regression harness for
            # node-level retrieval scoring (empty on older engines).
            "covered_node_ids": item.get("covered_node_ids") or [],
        })
    return sources


def _source_basis(source: Dict[str, Any]) -> str:
    """Human regulation identity for a source card/prompt."""
    title = (source.get("regulation_title") or source.get("doc_name") or "").strip()
    year = source.get("regulation_year")
    if title and year:
        return f"{title} (مصوب {year})"
    return title


def _offline_generation_answer(sources: List[Dict[str, Any]]) -> str:
    """Shown when retrieval succeeded but LM Studio (local generation) is down.

    Lists the REAL retrieved passages so the pipeline up to retrieval is still
    demonstrably live, and tells the admin generation is offline (start LM Studio).
    """
    reranked = any(s.get("retriever") == "rerank" for s in sources)
    verb = "بازیابی و بازرتبه‌بندی شد" if reranked else "بازیابی شد"
    top = sources[0]
    lines = "\n".join(
        f"{i}. **{_source_basis(s)}** — {s['node_path']}".rstrip(" —")
        for i, s in enumerate(sources, start=1)
    )
    return (
        "> **بازیابی از موتور RAG انجام شد، اما تولید پاسخ محلی (LM Studio) "
        "در دسترس نیست.** لطفاً سرور محلی مدل را روشن کنید.\n\n"
        f"تعداد **{len(sources)}** منبع مرتبط {verb}:\n\n"
        f"{lines}\n\n"
        "مرتبط‌ترین قطعه:\n\n"
        f"> {top['excerpt']}"
    )


# ---------------------------------------------------------------------------
# Event-stream core
#
# `answer_events` is the single source of truth for producing an answer. It is
# an async generator yielding typed events so BOTH the streaming endpoint
# (forwarded as SSE) and the legacy non-streaming `get_answer` (drained into a
# dict) share one code path:
#
#     ("meta",  {"sources": [...], "agent_steps": [...] | None})  — emitted once, first
#     ("token", "<text fragment>")                                — zero or more
#     ("final", {"answer": "<full assembled text>"})              — emitted once, last
# ---------------------------------------------------------------------------

#: Persian/English degree labels → engine metadata value.  Longest labels must
#: be checked first ("کارشناسی ارشد" contains "کارشناسی").
_DEGREE_LABELS: tuple[tuple[str, str], ...] = (
    ("کارشناسی ارشد", "master"),
    ("کارشناسی", "bachelor"),
    ("دکتری", "doctorate"),
    ("دکترا", "doctorate"),
    ("ارشد", "master"),
    ("bachelor", "bachelor"),
    ("master", "master"),
    ("doctorate", "doctorate"),
    ("phd", "doctorate"),
)


def _normalise_degree_text(value: object) -> str:
    """Normalise Persian/English degree text for substring matching."""
    text = str(value or "").lower()
    text = text.replace("\u200c", " ")  # ZWNJ -> space
    text = text.replace("ي", "ی").replace("ك", "ک")  # Arabic yeh/kaf -> Persian
    text = text.replace(".", "")  # "Ph.D." -> "phd"
    return " ".join(text.split())


def _match_degree(value: object) -> Optional[str]:
    """Longest-label-first degree match, shared by query and profile paths."""
    text = _normalise_degree_text(value)
    if not text:
        return None
    # "کارشناسی ارشد" must win over "کارشناسی".
    for label, degree in sorted(_DEGREE_LABELS, key=lambda item: len(item[0]), reverse=True):
        if _normalise_degree_text(label) in text:
            return degree
    return None


def _degrees_from_query(question: Optional[str]) -> List[str]:
    """Return every degree explicitly mentioned in the question, in order.

    Longest labels are matched first and their spans are masked, so
    «کارشناسی ارشد» is only counted as ``master`` and never also as
    ``bachelor``.  Repeated mentions collapse to one entry.
    """
    text = _normalise_degree_text(question)
    if not text:
        return []
    occupied: List[tuple[int, int]] = []
    matches: List[tuple[int, str]] = []
    for label, degree in sorted(
        _DEGREE_LABELS, key=lambda item: len(item[0]), reverse=True
    ):
        normalised_label = _normalise_degree_text(label)
        if not normalised_label:
            continue
        start = 0
        while True:
            index = text.find(normalised_label, start)
            if index < 0:
                break
            end = index + len(normalised_label)
            if all(end <= used_start or index >= used_end for used_start, used_end in occupied):
                occupied.append((index, end))
                matches.append((index, degree))
            start = index + 1
    degrees: List[str] = []
    for _index, degree in sorted(matches, key=lambda item: item[0]):
        if degree not in degrees:
            degrees.append(degree)
    return degrees


def _degree_from_query(question: Optional[str]) -> Optional[str]:
    """Extract an explicit degree from the user's question."""
    return _match_degree(question)


def _resolve_degree(
    question: Optional[str], student_facts: Optional[dict]
) -> Optional[str]:
    """Query wins over the profile; no evidence means no degree filter.

    A question that explicitly names more than one degree (for example
    «کارشناسی ارشد و کارشناسی») is multi-degree: no single-degree filter is
    imposed, and the profile must not narrow it either.
    """
    if len(_degrees_from_query(question)) > 1:
        return None
    return _degree_from_query(question) or _degree_from_facts(student_facts)


def _degree_from_facts(student_facts: Optional[dict]) -> Optional[str]:
    """Extract an explicit degree from StudentFact memory.

    Only the declared degree keys are used.  ``major``/``رشته`` is deliberately
    ignored: "مهندسی برق" does not tell us bachelor vs master, and guessing
    would hide the correct regulation behind a wrong filter.
    """
    if not student_facts:
        return None
    raw = ""
    for key in ("مقطع", "مقطع تحصیلی", "degree", "level"):
        value = student_facts.get(key)
        if value and str(value).strip():
            raw = str(value).strip()
            break
    if not raw:
        return None
    return _match_degree(raw)


def _degree_filter(degree: str) -> dict:
    """Chroma ``where`` filter for one degree.

    ``degree_bachelor/master/doctorate`` booleans make the two multi-degree
    documents exact; the primary/``degree_all`` clauses satisfy the Phase-3
    schema contract.
    """
    return {
        "$and": [
            {"status": "current"},
            {"$or": [
                {"degree_primary": {"$in": [degree]}},
                {"degree_all": True},
                {f"degree_{degree}": True},
            ]},
        ]
    }


async def _search_real(
    question: str,
    agent_mode: str,
    top_k: Optional[int] = None,
    student_facts: Optional[dict] = None,
    rerank: Optional[bool] = None,
):
    """Run remote retrieval; returns ``(sources, agent_steps, retrieval_meta)``.

    ``top_k`` overrides the engine's final cut (used by the agentic dual
    retrieval, which requests a per-search evidence budget of
    ``retrieval_top_k``); ``None`` keeps the engine as the authority
    (stable-pipeline behaviour, unchanged).

    Phase-3 degree filter: an explicit degree in the question wins over the
    student profile.  The first search is filtered by that degree; if it returns
    ZERO sources, only the degree part is relaxed (``status=current`` remains)
    and the fallback is marked in ``retrieval_meta`` and on every source.  A
    non-zero but short result is kept as-is so a master student is never shown
    a bachelor-only regulation just to fill the top-k.

    Multi-degree questions («کارشناسی ارشد و کارشناسی») deliberately skip the
    single-degree filter (search runs with ``status=current`` only) and record
    the detected degrees in ``retrieval_meta`` instead of imposing one.
    """
    query_degrees = _degrees_from_query(question)
    degree_multi = len(query_degrees) > 1
    degree = _resolve_degree(question, student_facts)
    filters = _degree_filter(degree) if degree else {"status": "current"}
    degree_candidates = query_degrees or ([degree] if degree else [])
    search_question = query_expansion.expand_search_query(question)

    async def _call_search(filters_: dict) -> Dict[str, Any]:
        # `rerank` is forwarded only when the caller decides; omitting it keeps
        # the engine's admin setting (and keeps older fakes/clients compatible).
        kwargs: Dict[str, Any] = {"filters": filters_}
        if rerank is not None:
            kwargs["rerank"] = rerank
        return await rag_remote.search(
            search_question, top_k=top_k, agent_mode=agent_mode, **kwargs
        )

    _search_started = time.perf_counter()
    data = await _call_search(filters)
    observability.log_stage("search", time.perf_counter() - _search_started, top_k=top_k)
    # The engine keeps settings in memory and resets to defaults on a Kaggle
    # restart. A new boot id means that happened — re-push the admin's settings
    # and retry, so the answer reflects the panel rather than the engine defaults.
    if settings_service.note_engine_boot(data.get("boot_id")):
        if settings_service.sync_to_remote():
            data = await _call_search(filters)

    sources = _coerce_sources(data.get("sources"))
    retrieval_meta: Dict[str, Any] = {
        "degree": degree,
        "degree_multi": degree_multi,
        "degree_candidates": degree_candidates,
        "filters_applied": filters,
        "filter_fallback": False,
        "filtered_count": len(sources),
        "query_expanded": search_question != question,
    }

    if degree and not degree_multi and not sources:
        fallback_filters = {"status": "current"}
        fallback_started = time.perf_counter()
        data = await _call_search(fallback_filters)
        observability.log_stage(
            "search.degree_fallback",
            time.perf_counter() - fallback_started,
            top_k=top_k,
        )
        sources = _coerce_sources(data.get("sources"))
        for source in sources:
            source["filter_fallback"] = True
        retrieval_meta.update({
            "filters_applied": fallback_filters,
            "filter_fallback": True,
            "fallback_reason": "degree_filter_zero_results",
            "filtered_count": len(sources),
        })

    # Prefer a real agent trace from the engine; synthesise one only if the
    # remote didn't provide it (so the multi-agent view still renders).
    agent_steps = data.get("agent_steps")
    if agent_mode == "multi" and not agent_steps:
        agent_steps = _agent_steps(question, len(sources))
    return sources, agent_steps, retrieval_meta


async def _generate_events(
    question: str,
    sources,
    agent_steps,
    student_facts=None,
    *,
    stream: bool = True,
    retrieval_meta: Optional[dict] = None,
):
    """Emit meta → tokens → final for the REAL pipeline (retrieval + LM Studio).

    Phase 7.4: every event carries ``mock: False`` — real retrieval ran, so
    this turn must never render the mock banner, even when generation itself
    degraded to the offline notice (real sources, LLM down).

    ``stream=False`` uses the reliable non-streaming completion (the legacy
    ``POST /api/chat/query`` path). Streaming falls back to it when the stream
    ends without a single token, which happens under concurrent SSE connections
    on some LM Studio/ngrok setups.
    """
    yield (
        "meta",
        {
            "sources": sources,
            "agent_steps": agent_steps,
            "mock": False,
            "retrieval": retrieval_meta,
            "prompt": generation_service.prompt_metadata(),
        },
    )

    # No relevant chunk found → abstain without spending an LLM call.
    if not sources:
        text = generation_service.ABSTENTION_PHRASE
        yield ("token", text)
        yield (
            "final",
            {
                "answer": text,
                "mock": False,
                "prompt": generation_service.prompt_metadata(),
                "truncated": False,
                "finish_reason": None,
                "usage": {
                    "prompt_tokens": token_budget.estimate_tokens(question),
                    "completion_tokens": token_budget.estimate_tokens(text),
                    "model": config.LMSTUDIO_MODEL,
                    "estimated": True,
                },
            },
        )
        return

    settings = settings_service.load_settings()
    temperature = float(settings.get("temperature", 0.2))
    max_tokens = min(
        int(settings.get("max_tokens", 1024)), int(config.CHAT_MAX_OUTPUT_TOKENS)
    )

    accumulated: List[str] = []
    got_any = False
    gen_started = time.perf_counter()
    finish_state: Dict[str, Any] = {}

    if not stream:
        try:
            text = await generation_service.generate_nonstream(
                question,
                sources,
                temperature=temperature,
                max_tokens=max_tokens,
                student_facts=student_facts,
                finish_state=finish_state,
            )
        except generation_service.GenerationUnavailable:
            text = ""
        if not text:
            text = _offline_generation_answer(sources)
        accumulated = [text]
        got_any = True
        yield ("token", text)
    else:
        try:
            async for tok in generation_service.stream_generate(
                question,
                sources,
                temperature=temperature,
                max_tokens=max_tokens,
                student_facts=student_facts,
                finish_state=finish_state,
            ):
                got_any = True
                accumulated.append(tok)
                yield ("token", tok)
        except generation_service.GenerationUnavailable as exc:
            if getattr(exc, "reason", None) == "first_token_timeout":
                observability.incr("stream_first_token_timeout")
            if got_any:
                # The stream broke partway; keep the partial answer and flag it.
                note = "\n\n> ⚠️ ارتباط با مدل تولید پاسخ وسط پاسخ‌دهی قطع شد."
                accumulated.append(note)
                yield ("token", note)

        if not got_any:
            # Empty stream (HTTP 200 + zero tokens) or pre-token timeout: fall
            # back to non-streaming instead of returning a blank answer.
            observability.incr("stream_empty_fallback")
            logger.warning("Stream produced no tokens — retrying non-streaming.")
            try:
                text = await generation_service.generate_nonstream(
                    question,
                    sources,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    student_facts=student_facts,
                    finish_state=finish_state,
                )
            except generation_service.GenerationUnavailable:
                text = ""
            if not text:
                text = _offline_generation_answer(sources)
            accumulated = [text]
            yield ("token", text)

    text = "".join(accumulated)
    observability.log_stage("generation", time.perf_counter() - gen_started)
    prompt_estimate = token_budget.estimate_tokens(question) + sum(
        token_budget.estimate_tokens(source.get("excerpt") or "") for source in sources
    )
    finish_reason = finish_state.get("finish_reason")
    truncated = finish_reason in ("length", "max_tokens")
    if truncated:
        system_events.record(
            "generation_truncated",
            "پاسخ مدل به سقف max_tokens رسید و ممکن است ناقص باشد. "
            "finish_reason={} max_tokens={}.".format(finish_reason, max_tokens),
        )
    verification = None
    if str(getattr(config, "CITATION_VERIFIER_MODE", "off")).lower() == "log":
        verifier = cv.get_verifier("log")
        verification = await cv.verify_answer(text, sources, verifier=verifier)
        system_events.record(
            "citation_verification", cv.summary_message(verification)
        )
    final_payload = {
        "answer": text,
        "mock": False,
        "prompt": generation_service.prompt_metadata(),
        "truncated": truncated,
        "finish_reason": finish_reason,
        "usage": token_budget.usage_payload(
            finish_state,
            prompt_estimate=prompt_estimate,
            answer=text,
            model=config.LMSTUDIO_MODEL,
        ),
    }
    if verification is not None:
        final_payload["citation_verification"] = verification
    yield ("final", final_payload)


def _agentic_v2_enabled(settings: Optional[dict] = None) -> bool:
    """Feature flag for the evidence-first agentic pipeline (agentic_v2/).

    Precedence: the ``AGENTIC_V2`` env var, WHEN SET, is an operational
    override (emergency rollback without touching the panel). Otherwise the
    admin-facing settings key ``agentic_v2_enabled`` decides — persisted in
    rag_settings.json, default ON, and flipped LIVE from the settings page.

    Phase 1: the chat router passes the turn's settings snapshot so the routing
    decision cannot change mid-turn; direct callers without a snapshot still
    read the live file (backwards compatible).
    """
    env = os.environ.get("AGENTIC_V2", "").strip().lower()
    if env:
        return env in ("1", "true", "on", "yes")
    if settings is not None:
        return bool(settings.get("agentic_v2_enabled", True))
    try:
        return bool(settings_service.load_settings().get("agentic_v2_enabled", True))
    except Exception:  # noqa: BLE001 — a settings hiccup must not kill the chat
        return True


async def _raw_answer_events(
    question: str,
    session_id: int,
    agent_mode: str = "rag",
    student_facts: Optional[dict] = None,
    *,
    stream: bool = True,
    history: Optional[list] = None,
    settings: Optional[dict] = None,
):
    """Yield (meta/token/final) events for a question.

    Phase 1: the caller preloads ``history`` (and ``settings``) from a short
    Session and releases it before this coroutine runs. No database handle is
    accepted here, so RAG/LLM cannot accidentally touch the app DB.

    With the v2 gate ON (default in this release via the admin setting
    ``agentic_v2_enabled``; the ``AGENTIC_V2`` env override wins when set) the
    turn is handled by the evidence-first agentic pipeline
    (``agentic_v2/pipeline.py``); otherwise the stable linear pipeline below
    runs: tries the remote engine (real retrieval) + the generation endpoint,
    and on any remote failure or when no remote is configured falls back to
    the built-in keyword mock so the app never breaks during a demo.
    """
    v2_enabled = (
        _agentic_v2_enabled(settings)
        if settings is not None
        else _agentic_v2_enabled()
    )
    if v2_enabled:
        try:
            from agentic_v2 import pipeline as _v2
        except ImportError:
            logger.warning("v2 gate is enabled but the agentic_v2 package is missing — "
                           "falling back to the stable pipeline.")
        else:
            async for event in _v2.answer_events(
                question, session_id, agent_mode, student_facts=student_facts,
                stream=stream, history=history, settings=settings,
            ):
                yield event
            return

    # C4: deterministic pre-router for the stable path too.
    router_mode = str(
        getattr(config, "DETERMINISTIC_ROUTER_MODE", "enforce")
    ).strip().lower()
    if router_mode not in ("off", "shadow", "enforce"):
        router_mode = "enforce"
    pre_route = query_router.resolve_route(question, router_mode)
    if pre_route and router_mode == "enforce":
        decision = query_router.decision_for_route(pre_route)
        prompt_meta = generation_service.prompt_metadata()
        observability.incr("router_{}".format(pre_route))
        yield (
            "meta",
            {
                "sources": [],
                "agent_steps": None,
                "mock": False,
                "retrieval": {"router": pre_route},
                "prompt": prompt_meta,
                "router": {"route": pre_route, "version": query_router.ROUTER_VERSION},
            },
        )
        yield ("token", decision.answer_markdown)
        yield (
            "final",
            {
                "answer": decision.answer_markdown,
                "sources": [],
                "mock": False,
                "policy": query_router.policy_metadata(decision),
                "prompt": prompt_meta,
                "truncated": False,
                "finish_reason": None,
                "usage": {
                    "prompt_tokens": token_budget.estimate_tokens(question),
                    "completion_tokens": token_budget.estimate_tokens(
                        decision.answer_markdown
                    ),
                    "model": "deterministic-router",
                    "estimated": True,
                },
                "router": {"route": pre_route, "version": query_router.ROUTER_VERSION},
            },
        )
        return
    if pre_route and router_mode == "shadow":
        logger.info("C4 router shadow: %s", pre_route)

    if rag_remote.is_enabled():
        try:
            sources, agent_steps, retrieval_meta = await _search_real(
                question, agent_mode, student_facts=student_facts
            )
        except rag_remote.RemoteUnavailable:
            logger.warning("Remote RAG unavailable — serving mock answer.")
        else:
            async for event in _generate_events(
                question,
                sources,
                agent_steps,
                student_facts=student_facts,
                stream=stream,
                retrieval_meta=retrieval_meta,
            ):
                yield event
            return

    mock = _mock_answer(question, agent_mode, student_facts=student_facts)
    yield ("meta", {"sources": mock["sources"], "agent_steps": mock.get("agent_steps"),
                    "mock": True})
    yield ("token", mock["answer"])
    yield ("final", {"answer": mock["answer"], "mock": True})


async def _form_aware_events(
    events,
    question: str,
    student_facts: Optional[dict] = None,
):
    """Enrich the final event with deterministic form attachments/offers.

    Runs after both pipelines (agentic-v2 and the stable path), so citation
    filtering and answer text are already final. For an indirect question about
    a form, the offer sentence is appended to the answer and emitted as a final
    token before the ``final`` event so streaming and history match.
    """
    sources: List[Dict[str, Any]] = []
    async for kind, payload in events:
        if kind == "meta":
            sources = payload.get("sources") or []
            yield kind, payload
            continue
        if kind != "final":
            yield kind, payload
            continue

        cited_only = payload.get("sources") is not None
        final_sources = payload.get("sources") if cited_only else sources
        try:
            enriched = forms_service.build_turn_forms(
                question,
                answer=payload.get("answer") or "",
                sources=final_sources,
                cited_sources_only=bool(cited_only),
                student_facts=student_facts,
            )
        except Exception:  # noqa: BLE001 — forms must never break a chat turn
            logger.exception("form attachment enrichment failed; answer unchanged")
            enriched = {"attachments": [], "form_offers": [], "offer_text": ""}

        new_payload = dict(payload)
        offer_text = (enriched.get("offer_text") or "").strip()
        if offer_text:
            answer = (new_payload.get("answer") or "").rstrip()
            new_payload["answer"] = (
                (answer + "\n\n" + offer_text) if answer else offer_text
            )
            yield ("token", ("\n\n" if answer else "") + offer_text)
        if cited_only:
            new_payload["sources"] = final_sources
        new_payload["attachments"] = enriched.get("attachments") or []
        new_payload["form_offers"] = enriched.get("form_offers") or []
        yield ("final", new_payload)


_FORM_PROMPT_META = {"id": "forms.direct", "version": "forms-v1"}


def _format_direct_form_answer(attachments: List[Dict[str, Any]]) -> str:
    if len(attachments) == 1:
        form = attachments[0]
        ext = (form.get("file_ext") or "").replace(".", "").upper()
        raw_label = str(form.get("version_label") or "").strip()
        label = f" ({raw_label})" if raw_label and raw_label not in str(form.get("title") or "") else ""
        lines = [
            "فایل فرم «{title}»{label} برایتان ارسال شد. (فرمت {ext})".format(
                title=form.get("title") or "",
                label=label,
                ext=ext or "فایل",
            )
        ]
        others = form.get("other_versions") or []
        if others:
            labels = "، ".join(
                str(item.get("version_label") or item.get("title") or "")
                for item in others
            )
            lines.append(
                "نسخهٔ دیگری از این فرم نیز موجود است ({labels})؛ "
                "در صورت تمایل می‌توانید از کارت پیوست دریافت کنید.".format(
                    labels=labels
                )
            )
        return "\n\n".join(lines)
    lines = ["فایل فرم‌های زیر برایتان ارسال شد:"]
    for form in attachments:
        ext = (form.get("file_ext") or "").replace(".", "").upper()
        lines.append(
            "- «{title}» (فرمت {ext})".format(
                title=form.get("title") or "", ext=ext or "فایل"
            )
        )
    for form in attachments:
        others = form.get("other_versions") or []
        if others:
            labels = "، ".join(
                str(item.get("version_label") or item.get("title") or "")
                for item in others
            )
            lines.append(
                "نسخهٔ دیگری از «{title}» نیز موجود است ({labels}).".format(
                    title=form.get("title") or "", labels=labels
                )
            )
    return "\n".join(lines)


async def _events_for_attachments(attachments: List[Dict[str, Any]], question: str):
    """Deterministic streaming events for already-resolved form attachments."""
    answer = _format_direct_form_answer(attachments)
    meta = {
        "sources": [],
        "agent_steps": None,
        "mock": False,
        "retrieval": {"router": "direct_form"},
        "prompt": _FORM_PROMPT_META,
    }
    policy = {
        "decision": "answer",
        "confidence": 1.0,
        "policy_version": "forms.v1",
        "mode": "deterministic",
        "degraded": False,
        "risk_flags": ["direct_form_request"],
    }
    usage = {
        "prompt_tokens": token_budget.estimate_tokens(question),
        "completion_tokens": token_budget.estimate_tokens(answer),
        "model": "deterministic-forms",
        "estimated": True,
    }

    async def _events():
        yield ("meta", meta)
        yield ("token", answer)
        yield (
            "final",
            {
                "answer": answer,
                "sources": [],
                "mock": False,
                "prompt": _FORM_PROMPT_META,
                "policy": policy,
                "truncated": False,
                "finish_reason": None,
                "usage": usage,
                "attachments": attachments,
                "form_offers": [],
            },
        )

    return _events()


_AFFIRMATIVE_TOKENS = {
    "بله",
    "اره",
    "آره",
    "بلی",
    "باشه",
    "حتما",
    "حتماً",
    "لطفا",
    "لطفاً",
    "میخوام",
    "می",
    "خوام",
    "میخواهم",
    "می",
    "خواهم",
    "بفرست",
    "بفرستید",
    "بده",
    "بدهید",
    "ارسال",
    "کن",
    "کنید",
    "فایل",
    "فایلش",
    "رو",
    "را",
    "دریافت",
}


def _is_affirmative_form_reply(question: Any) -> bool:
    tokens = forms_service.normalize_text(question).split()
    if not tokens or len(tokens) > 5:
        return False
    if not all(token in _AFFIRMATIVE_TOKENS for token in tokens):
        return False
    return any(
        token
        in {"بله", "اره", "آره", "بلی", "باشه", "حتما", "بفرست", "بفرستید", "بده", "بدهید", "دریافت"}
        or token.startswith("بفرست")
        for token in tokens
    )


def _pending_form_offers(history: Optional[list]) -> List[Dict[str, Any]]:
    if not history:
        return []
    last = history[-1]
    if not isinstance(last, dict) or last.get("role") != "assistant":
        return []
    offers = last.get("form_offers") or []
    return [dict(item) for item in offers if isinstance(item, dict)]


async def _direct_form_events(question: str, student_facts: Optional[dict] = None):
    """Deterministic streaming events for an explicit form request.

    Returns an async generator, or ``None`` when the request is not an explicit
    form request that maps to a registry form.  Bypassing retrieval/LLM here
    guarantees the file is sent and the answer never says "download it from
    the website" or abstains.
    """
    try:
        result = forms_service.build_turn_forms(
            question, sources=[], student_facts=student_facts
        )
    except Exception:  # noqa: BLE001 — forms must never break a chat turn
        logger.exception("direct form detection failed")
        return None
    attachments = result.get("attachments") or []
    if not attachments:
        return None
    return await _events_for_attachments(attachments, question)


async def answer_events(
    question: str,
    session_id: int,
    agent_mode: str = "rag",
    student_facts: Optional[dict] = None,
    *,
    stream: bool = True,
    history: Optional[list] = None,
    settings: Optional[dict] = None,
):
    """Public event stream: raw pipeline + deterministic form enrichment."""
    direct_events = await _direct_form_events(question, student_facts=student_facts)
    if direct_events is not None:
        async for event in direct_events:
            yield event
        return
    if _is_affirmative_form_reply(question):
        pending = _pending_form_offers(history)
        if pending:
            accepted_events = await _events_for_attachments(pending, question)
            async for event in accepted_events:
                yield event
            return
    async for event in _form_aware_events(
        _raw_answer_events(
            question,
            session_id,
            agent_mode,
            student_facts=student_facts,
            stream=stream,
            history=history,
            settings=settings,
        ),
        question,
        student_facts=student_facts,
    ):
        yield event


async def get_answer(
    question: str,
    session_id: int,
    agent_mode: str = "rag",
    student_facts: Optional[dict] = None,
    *,
    history: Optional[list] = None,
    settings: Optional[dict] = None,
) -> dict:
    """Non-streaming answer — drains :func:`answer_events` into a single dict.

    Kept for the legacy `POST /chat/query` path; the live chat now uses the
    streaming endpoint, but this guarantees the same answer/sources contract.
    """
    sources: List[Dict[str, Any]] = []
    agent_steps = None
    answer = ""
    mock = False  # Phase 7.4: True when the turn was served by the keyword mock
    usage = None
    prompt = None
    policy = None
    retrieval = None
    truncated = False
    finish_reason = None
    citation_verification = None
    attachments: List[Dict[str, Any]] = []
    form_offers: List[Dict[str, Any]] = []
    async for kind, payload in answer_events(
        question, session_id, agent_mode, student_facts=student_facts,
        stream=False, history=history, settings=settings,
    ):
        if kind == "meta":
            sources = payload["sources"]
            agent_steps = payload.get("agent_steps")
            mock = bool(payload.get("mock", False))
            if payload.get("prompt") is not None:
                prompt = payload["prompt"]
            if payload.get("policy") is not None:
                policy = payload["policy"]
            if payload.get("retrieval") is not None:
                retrieval = payload["retrieval"]
        elif kind == "final":
            answer = payload["answer"]
            # v2 reveals the cited-only sources on `final`; the stable pipeline
            # doesn't send this key, so meta's sources stand.
            if payload.get("sources") is not None:
                sources = payload["sources"]
            if payload.get("mock") is not None:
                mock = bool(payload.get("mock"))
            if payload.get("usage") is not None:
                usage = payload["usage"]
            if payload.get("prompt") is not None:
                prompt = payload["prompt"]
            if payload.get("policy") is not None:
                policy = payload["policy"]
            if payload.get("truncated") is not None:
                truncated = bool(payload.get("truncated"))
            if payload.get("finish_reason") is not None:
                finish_reason = payload.get("finish_reason")
            if payload.get("citation_verification") is not None:
                citation_verification = payload["citation_verification"]
            if payload.get("attachments") is not None:
                attachments = payload["attachments"]
            if payload.get("form_offers") is not None:
                form_offers = payload["form_offers"]
            if payload.get("retrieval") is not None:
                retrieval = payload["retrieval"]
    return {"answer": answer, "sources": sources, "agent_steps": agent_steps,
            "mock": mock, "usage": usage, "prompt": prompt, "policy": policy,
            "retrieval": retrieval,
            "truncated": truncated, "finish_reason": finish_reason,
            "citation_verification": citation_verification,
            "attachments": attachments, "form_offers": form_offers}
