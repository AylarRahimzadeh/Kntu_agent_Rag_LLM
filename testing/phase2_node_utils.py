# -*- coding: utf-8 -*-
"""Shared node-aware helpers for Phase 2 retrieval/reranking experiments.

Kept dependency-free so the same rules can be ported to the serving engine or
used by the offline evaluation harness.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Sequence

from testing.node_aware_metrics import fold_match_text

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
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


def _extract_lessons(text: str) -> List[str]:
    lessons: List[str] = []
    for tail in _LESSON_RE.findall(text):
        tokens = tail.strip(" «»\"“”").split()
        picked: List[str] = []
        for token in tokens:
            cleaned = token.strip("«»\"“”()[]،؛:.")
            if not cleaned or cleaned in _LESSON_STOP:
                break
            # Stop when a question/verb starts mid-token with punctuation.
            if any(mark in token for mark in ("؟", "?", "،", ";", "؛")):
                break
            picked.append(cleaned)
            if len(picked) >= 5:
                break
        value = " ".join(picked).strip()
        if value and len(value) <= 60:
            lessons.append(value)
    return lessons


def _ascii_digits(value: str) -> str:
    return str(value or "").translate(_FA_DIGITS)


def match_key(value: str) -> str:
    """Display/punctuation-insensitive key for entity matching."""
    folded = fold_match_text(value).lower()
    return "".join(ch for ch in folded if ch.isalnum())


def compact_node_path(path: str, max_chars: int = 180) -> str:
    """Shorten a hierarchy path for cross-encoder passage context.

    Drops the synthetic long ``جدول: ...`` header segment (which adds column
    tokens but little discrimination) and keeps the document title plus the
    terminal structural segments.
    """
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
        # Keep the tail (the actual node/entity) anchored at the end.
        tail_budget = max(20, max_chars - min(70, len(filtered[0])))
        out = filtered[0][:70] + " > ... > " + out[-tail_budget:]
    return out


def extract_node_intent(question: str) -> Dict[str, Any]:
    """Extract explicit structural/entity intent from a Persian question."""
    text = str(question or "")
    articles = [int(_ascii_digits(m)) for m in _ARTICLE_RE.findall(text)]
    notes = [int(_ascii_digits(m)) for m in _NOTE_RE.findall(text)]
    clauses = [int(_ascii_digits(m)) for m in _CLAUSE_RE.findall(text)]
    quoted = [m.strip() for m in _QUOTED_RE.findall(text) if m.strip()]
    # «درس X» / "درس الکترونیک ۳" style questions (no quotes).  When an
    # explicit quoted entity is present it is already complete, so skip the
    # noisier unquoted fragment extraction.
    lessons: List[str] = [] if quoted else _extract_lessons(text)
    # De-duplicate while preserving order.
    def _dedupe(values: Iterable[str]) -> List[str]:
        seen = set()
        result = []
        for value in values:
            key = match_key(value)
            if key and key not in seen:
                seen.add(key)
                result.append(value)
        return result

    return {
        "articles": sorted(set(articles)),
        "notes": sorted(set(notes)),
        "clauses": sorted(set(clauses)),
        "quoted": _dedupe(quoted),
        "lessons": _dedupe(lessons),
    }


def _has_numbered_segment(folded_path: str, marker: str, number: int) -> bool:
    # Compare digit-normalized text without the zero padding.
    pattern = re.compile(marker + r"\s*0*" + str(number) + r"(?![0-9])")
    return bool(pattern.search(folded_path))


def node_match_score(
    source: Dict[str, Any], intent: Dict[str, Any]
) -> float:
    """Score how well a source's hierarchy/text matches explicit query intent.

    Returns a value in [0, 1] (0 when the question has no explicit structural
    or entity intent).  Used as a small additive bonus on top of the
    cross-encoder score, not as a replacement.
    """
    articles = intent.get("articles") or []
    notes = intent.get("notes") or []
    clauses = intent.get("clauses") or []
    quoted = intent.get("quoted") or []
    lessons = intent.get("lessons") or []
    if not (articles or notes or clauses or quoted or lessons):
        return 0.0

    path = str(source.get("node_path") or "")
    folded_path = fold_match_text(path).lower()
    folded_text = fold_match_text(source.get("excerpt") or "").lower()
    path_key = match_key(path)
    text_key = match_key(source.get("excerpt") or "")
    segments = [part.strip() for part in path.split(">") if part.strip()]
    terminal = segments[-1] if segments else ""
    terminal_key = match_key(terminal)
    # If the last segment is a synthetic generic table header, use the
    # preceding segment as the entity (table rows store entity before header).
    if terminal.startswith("جدول:") and len(segments) >= 2:
        terminal = segments[-2]
        terminal_key = match_key(terminal)
    if terminal.startswith("جدول:") and len(segments) >= 3:
        terminal = segments[-3]
        terminal_key = match_key(terminal)

    score = 0.0
    if articles:
        matched = any(
            _has_numbered_segment(folded_path, "ماده", n)
            for n in articles
        )
        score += 1.0 if matched else 0.0
    if notes:
        matched = any(
            _has_numbered_segment(folded_path, "تبصره", n)
            for n in notes
        )
        score += 0.8 if matched else 0.0
    if clauses:
        matched = any(
            _has_numbered_segment(folded_path, "بند", n)
            for n in clauses
        )
        score += 0.5 if matched else 0.0

    entity_terms = list(quoted) + list(lessons)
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

    if not (articles or notes or clauses or entity_terms):
        return 0.0
    # Normalize by the strongest possible structural signals so score <= 1.
    denom = max(1.0, (1.0 if articles else 0.0) + (0.8 if notes else 0.0)
                + (0.5 if clauses else 0.0) + (1.0 if entity_terms else 0.0))
    return min(1.0, score / denom)


def dedup_key(source: Dict[str, Any], *, by_path: bool = False) -> str:
    doc = str(source.get("doc_id") or "")
    if by_path:
        return doc + "|" + match_key(source.get("node_path") or "")
    return doc + "|" + match_key(source.get("excerpt") or "")


def select_topk(
    ranked_sources: Sequence[Dict[str, Any]],
    k: int,
    *,
    dedup_text: bool = False,
    dedup_path: bool = False,
) -> List[Dict[str, Any]]:
    """Take top-k, optionally collapsing exact duplicates."""
    if not (dedup_text or dedup_path):
        return list(ranked_sources[:k])
    seen = set()
    picked: List[Dict[str, Any]] = []
    for source in ranked_sources:
        keys = []
        if dedup_text:
            keys.append(("t", dedup_key(source, by_path=False)))
        if dedup_path:
            keys.append(("p", dedup_key(source, by_path=True)))
        if any(key in seen for key in keys):
            continue
        for key in keys:
            seen.add(key)
        picked.append(source)
        if len(picked) >= k:
            break
    return picked
