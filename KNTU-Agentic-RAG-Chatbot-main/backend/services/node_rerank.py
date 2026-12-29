# -*- coding: utf-8 -*-
"""Node-aware query intent, path context, and selection helpers (Phase 2).

Pure functions used by the agentic retrieval pipeline when the opt-in
``NODE_AWARE_RETRIEVAL`` flag is enabled.  Kept side-effect free so the rules
can be unit-tested offline; network calls stay in the pipeline.

Rules mirror the Phase 2 evaluation harness (``testing/phase2_node_utils.py``):
    * compact the hierarchy path for cross-encoder passage context;
    * extract explicit node/entity intent (ماده/تبصره/بند/«...»/درس X);
    * boost sources whose path/text matches that intent;
    * optionally collapse exact duplicate excerpts/paths after ranking.
"""
from __future__ import annotations

import html
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Sequence

_PERSIAN_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)
_PERSIAN_NUM = r"[0-9۰-۹٠-٩]+"

_ARTICLE_RE = re.compile(r"ماده\s*(" + _PERSIAN_NUM + r")")
_NOTE_RE = re.compile(r"تبصره\s*(" + _PERSIAN_NUM + r")")
_CLAUSE_RE = re.compile(r"(?:بند|جزء)\s*(" + _PERSIAN_NUM + r")")
_QUOTED_RE = re.compile(r"[«\"“]([^»\"”]{2,80})[»\"”]")
_LESSON_RE = re.compile(r"درس\s+([^\n،؟?\.]{2,80})")
_LESSON_STOP = {
    "و", "در", "به", "از", "با", "برای", "تا", "را", "که", "چه", "چند",
    "چقدر", "چیست", "چیه", "کدام", "است", "هست", "باشد", "دارد", "دارند",
    "می", "توان", "شود", "کرد", "کند", "گرفت", "باید", "یا", "برنامه",
    "پیشنهادی", "پیش‌نیاز", "پیشنیاز", "هم‌نیاز", "همنیاز", "تعداد",
    "واحد", "ساعت", "نیمسال", "نیم‌سال", "سال", "دوره", "مقطع", "رشته",
    "گرایش", "مورد", "زمان", "مدت", "حداقل", "حداکثر", "چگونه", "آیا",
    "منظور", "طبق", "هر", "یک", "این", "آن", "بیش", "کم", "می‌توان",
    "می‌شود", "گذرانده‌شده", "گذرانده", "می‌تواند", "کنم", "کنیم",
}


def fold_text(value: str) -> str:
    """Fold Arabic/Persian variants, digits, diacritics and spacing."""
    text = html.unescape(str(value or ""))
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_PERSIAN_DIGITS)
    text = (
        text.replace("ي", "ی").replace("ك", "ک")
        .replace("ة", "ه").replace("ۀ", "ه")
        .replace("أ", "ا").replace("إ", "ا")
        .replace("ؤ", "و").replace("ئ", "ی")
    )
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = (
        text.replace("\u200c", "")
        .replace("\u200f", " ")
        .replace("\u200e", " ")
        .replace("\u0640", "")
    )
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"[*_`]+", " ", text)
    text = text.replace("–", "-").replace("—", "-").replace("−", "-")
    return re.sub(r"\s+", " ", text).strip()


def match_key(value: str) -> str:
    folded = fold_text(value).lower()
    return "".join(ch for ch in folded if ch.isalnum())


def compact_node_path(path: str, max_chars: int = 180) -> str:
    segments = [part.strip() for part in str(path or "").split(">") if part.strip()]
    if not segments:
        return ""
    filtered = [seg for seg in segments if not seg.startswith("جدول:")]
    if not filtered:
        filtered = segments
    if len(filtered) > 3:
        filtered = [filtered[0], *filtered[-2:]]
    out = " > ".join(filtered)
    if len(out) > max_chars:
        tail_budget = max(20, max_chars - min(70, len(filtered[0])))
        out = filtered[0][:70] + " > ... > " + out[-tail_budget:]
    return out


def _extract_lessons(text: str) -> List[str]:
    lessons: List[str] = []
    for tail in _LESSON_RE.findall(text):
        tokens = tail.strip(" «»\"“”").split()
        picked: List[str] = []
        for token in tokens:
            cleaned = token.strip("«»\"“”()[]،؛:.")
            if not cleaned or cleaned in _LESSON_STOP:
                break
            if any(mark in token for mark in ("؟", "?", "،", ";", "؛")):
                break
            picked.append(cleaned)
            if len(picked) >= 5:
                break
        value = " ".join(picked).strip()
        if value and len(value) <= 60:
            lessons.append(value)
    return lessons


def _dedupe(values: Iterable[str]) -> List[str]:
    seen = set()
    result = []
    for value in values:
        key = match_key(value)
        if key and key not in seen:
            seen.add(key)
            result.append(value)
    return result


def extract_node_intent(question: str) -> Dict[str, Any]:
    text = str(question or "")
    articles = [int(x) for x in _ARTICLE_RE.findall(text)]
    notes = [int(x) for x in _NOTE_RE.findall(text)]
    clauses = [int(x) for x in _CLAUSE_RE.findall(text)]
    quoted = [m.strip() for m in _QUOTED_RE.findall(text) if m.strip()]
    lessons = [] if quoted else _extract_lessons(text)
    return {
        "articles": sorted(set(articles)),
        "notes": sorted(set(notes)),
        "clauses": sorted(set(clauses)),
        "quoted": _dedupe(quoted),
        "lessons": _dedupe(lessons),
    }


def _has_numbered_segment(folded_path: str, marker: str, number: int) -> bool:
    pattern = re.compile(marker + r"\s*0*" + str(number) + r"(?![0-9])")
    return bool(pattern.search(folded_path))


def node_match_score(source: Dict[str, Any], intent: Dict[str, Any]) -> float:
    articles = intent.get("articles") or []
    notes = intent.get("notes") or []
    clauses = intent.get("clauses") or []
    entity_terms = list(intent.get("quoted") or []) + list(intent.get("lessons") or [])
    if not (articles or notes or clauses or entity_terms):
        return 0.0

    path = str(source.get("node_path") or "")
    folded_path = fold_text(path).lower()
    path_key = match_key(path)
    text_key = match_key(source.get("excerpt") or "")
    segments = [part.strip() for part in path.split(">") if part.strip()]
    terminal = segments[-1] if segments else ""
    if terminal.startswith("جدول:") and len(segments) >= 2:
        terminal = segments[-2]
    if terminal.startswith("جدول:") and len(segments) >= 3:
        terminal = segments[-3]
    terminal_key = match_key(terminal)

    score = 0.0
    if articles:
        score += 1.0 if any(
            _has_numbered_segment(folded_path, "ماده", n) for n in articles
        ) else 0.0
    if notes:
        score += 0.8 if any(
            _has_numbered_segment(folded_path, "تبصره", n) for n in notes
        ) else 0.0
    if clauses:
        score += 0.5 if any(
            _has_numbered_segment(folded_path, "بند", n) for n in clauses
        ) else 0.0
    if entity_terms:
        best = 0.0
        for term in entity_terms:
            key = match_key(term)
            if not key:
                continue
            if terminal_key == key or terminal_key.startswith(key) or key in terminal_key:
                best = max(best, 1.0)
            elif key in path_key:
                best = max(best, 0.8)
            elif key in text_key:
                best = max(best, 0.5)
        score += best
    denom = max(
        1.0,
        (1.0 if articles else 0.0)
        + (0.8 if notes else 0.0)
        + (0.5 if clauses else 0.0)
        + (1.0 if entity_terms else 0.0),
    )
    return min(1.0, score / denom)


def build_passage(source: Dict[str, Any], *, path_context: bool, max_chars: int = 1200) -> str:
    excerpt = str(source.get("excerpt") or "")
    if not path_context:
        return excerpt[:max_chars]
    compact = compact_node_path(str(source.get("node_path") or ""))
    if not compact:
        return excerpt[:max_chars]
    return f"مسیر: {compact}\n{excerpt[:max_chars]}"


def dedup_key(source: Dict[str, Any], *, by_path: bool = False) -> str:
    doc = str(source.get("doc_id") or "")
    if by_path:
        return doc + "|" + match_key(source.get("node_path") or "")
    return doc + "|" + match_key(source.get("excerpt") or "")


def rank_sources(
    question: str,
    sources: Sequence[Dict[str, Any]],
    scores: Sequence[float],
    *,
    alpha: float = 0.0,
    top_k: int = 4,
    dedup_mode: str = "none",
) -> List[Dict[str, Any]]:
    """Order candidates by rerank score (+ optional node boost) & dedup."""
    intent = extract_node_intent(question)
    scored = []
    for source, raw_score in zip(sources, scores):
        raw = float(raw_score)
        boost = node_match_score(source, intent) if alpha else 0.0
        scored.append((raw + alpha * boost, raw, boost, source))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)

    seen = set()
    picked: List[Dict[str, Any]] = []
    for final_score, raw, boost, source in scored:
        keys = []
        if dedup_mode in ("text", "both"):
            keys.append(("t", dedup_key(source, by_path=False)))
        if dedup_mode in ("path", "both"):
            keys.append(("p", dedup_key(source, by_path=True)))
        if any(key in seen for key in keys):
            continue
        for key in keys:
            seen.add(key)
        out = dict(source)
        out["score"] = round(min(1.0, max(0.0, final_score)), 3)
        out["rerank_score"] = round(raw, 4)
        if alpha:
            out["node_boost"] = round(boost, 4)
        out["retriever"] = "rerank+node" if alpha else "rerank"
        picked.append(out)
        if len(picked) >= max(1, int(top_k)):
            break
    return picked
