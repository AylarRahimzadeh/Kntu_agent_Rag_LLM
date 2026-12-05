"""
Fact Extractor — Persian Regex and Heuristics for Student Fact Extraction.
"""

from __future__ import annotations

import re
from typing import Dict, Optional


# Common Persian Regex Patterns for Student Facts
PATTERNS = {
    "term": [
        r"ترم\s*([1-9]|۱۰|10|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه)",
        r"ترم\s*(اول|دوم|سوم|چهارم|پنجم|ششم|هفتم|هشتم|نهم|دهم)",
    ],
    "entry_year": [
        r"(ورودی سال|ورودی|سال)\s*([0-9]{4})",
        r"\b(139[0-9]|140[0-9])\b",
    ],
    "conditional": [
        r"(مشروط|مشروطی|مشروط شدم|مشروط شده)",
    ],
    "units_passed": [
        r"(\d{1,3})\s*واحد\s*(پاس|گذراندم|گذروندم|گذرانده)",
    ],
    "major": [
        r"رشته\s*([\u0600-\u06FF\s]{3,30})",
    ],
}

PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ENGLISH_DIGITS = "0123456789"
PER2ENG = str.maketrans(PERSIAN_DIGITS, ENGLISH_DIGITS)


def normalize_digits(s: str) -> str:
    return s.translate(PER2ENG) if s else ""


def extract_facts_regex(text: str) -> Dict[str, str]:
    """Extract known student facts from user message using Persian regex patterns."""
    facts = {}
    if not text or not text.strip():
        return facts

    normalized_text = normalize_digits(text)

    # Check Term
    for pat in PATTERNS["term"]:
        match = re.search(pat, text) or re.search(pat, normalized_text)
        if match:
            raw_val = match.group(1).strip()
            val = normalize_digits(raw_val)
            facts["term"] = f"ترم {val}"
            break

    # Check Entry Year
    for pat in PATTERNS["entry_year"]:
        match = re.search(pat, text) or re.search(pat, normalized_text)
        if match:
            val = match.group(2) if len(match.groups()) > 1 else match.group(1)
            facts["entry_year"] = normalize_digits(val.strip())
            break

    # Check Conditional status
    for pat in PATTERNS["conditional"]:
        if re.search(pat, text):
            facts["status"] = "سابقه مشروطی دارد"
            break

    # Check Units Passed
    for pat in PATTERNS["units_passed"]:
        match = re.search(pat, text) or re.search(pat, normalized_text)
        if match:
            facts["units_passed"] = normalize_digits(match.group(1))
            break

    # Check Major
    for pat in PATTERNS["major"]:
        match = re.search(pat, text)
        if match:
            facts["major"] = match.group(1).strip()
            break

    return facts


# ---------------------------------------------------------------------------
# Auto-capture (post-turn memory)
# ---------------------------------------------------------------------------

#: Fact keys the auto-capture pipeline is allowed to persist.  Anything else
#: the regexes happen to return is ignored.
MEMORY_KEYS = frozenset({"term", "entry_year", "status", "units_passed", "major"})

#: A fact is only captured from the student's own *statement*, never from a
#: question about the rules ("ترم ۵ چند واحد دارد؟" must not become memory),
#: so at least one first-person cue is required.
_FIRST_PERSON_CUES = (
    "من ", "منم", "هستم", "هستیم", "دارم", "داریم", "شدم", "شدیم",
    "گذراندم", "گذروندم", "ورودی", "رشته‌ام", "رشته ام", "دانشجوی",
)

_MAJOR_PREFIX_RE = re.compile(r"^(من|منم|من‌ام)\s+")
_MAJOR_SUFFIX_RE = re.compile(
    r"\s*(است|هستم|هست|می‌باشد|می‌باشم|ام|می‌خوانم|می‌خونم)$"
)


def _clean_major(value: str) -> str:
    """Trim the conversational scaffolding around a major name."""
    text = re.split(r"[،,.\n؟?]", value or "")[0].strip()
    text = _MAJOR_PREFIX_RE.sub("", text)
    text = _MAJOR_SUFFIX_RE.sub("", text)
    return text.strip()


def extract_facts_for_memory(text: str) -> Dict[str, str]:
    """Conservative auto-capture extractor used after a chat turn.

    Differs from :func:`extract_facts_regex` in two ways:

    1. **Gate** — only messages with a first-person cue are considered, so a
       question about the regulations never turns into a stored fact.
    2. **Whitelist + clean-up** — only :data:`MEMORY_KEYS` survive and the
       ``major`` value is stripped of "من … است" scaffolding.
    """
    if not text or not text.strip():
        return {}

    stripped = text.strip()
    if stripped.endswith(("؟", "?")) and not re.search(
        r"(هستم|دارم|شدم|گذراندم|گذروندم)", stripped
    ):
        return {}  # a pure question about the rules, not a self-description

    if not any(cue in stripped for cue in _FIRST_PERSON_CUES):
        return {}

    facts = extract_facts_regex(stripped)
    captured: Dict[str, str] = {}
    for key, value in facts.items():
        if key not in MEMORY_KEYS or not value:
            continue
        clean = _clean_major(value) if key == "major" else value.strip()
        if key == "major" and len(clean) < 3:
            continue
        captured[key] = clean
    return captured
