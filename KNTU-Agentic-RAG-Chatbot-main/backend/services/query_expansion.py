# -*- coding: utf-8 -*-
"""Backend-side retrieval query expansion for known Persian phrase variants.

The index keeps literal Persian tokens (no stemmer/lemmatizer), so a question
using «استعداد درخشان» may miss the regulation titled «آیین‌نامه استعدادهای
درخشان», or a question using «معدل / مشروطی» may miss chunks that only contain
«میانگین / مشروط».  This module appends canonical variants to the retrieval
query only; the policy prompt still receives the user's original wording.
"""
from __future__ import annotations

import re
from typing import List

_FOLD = str.maketrans(
    {
        "ي": "ی",
        "ى": "ی",
        "ك": "ک",
        "ۀ": "ه",
        "ة": "ه",
        "\u200c": " ",
        # Arabic-Indic and Persian digits -> ASCII digits.
        "٠": "0",
        "١": "1",
        "٢": "2",
        "٣": "3",
        "٤": "4",
        "٥": "5",
        "٦": "6",
        "٧": "7",
        "٨": "8",
        "٩": "9",
        "۰": "0",
        "۱": "1",
        "۲": "2",
        "۳": "3",
        "۴": "4",
        "۵": "5",
        "۶": "6",
        "۷": "7",
        "۸": "8",
        "۹": "9",
    }
)

# A phrase starts/ends at a non-word boundary so «مشروط» is not considered
# already present when the user wrote «مشروطی», and vice-versa.
_BOUNDARY = r"\u0600-\u06FFA-Za-z0-9_"

# (compiled matcher on folded text, canonical variant to append)
_EXPANSIONS = (
    (re.compile(r"استعداد\s+درخشان"), "استعدادهای درخشان"),
    (re.compile(r"استعدادهای\s+درخشان"), "استعداد درخشان"),
    (re.compile(r"(?<![" + _BOUNDARY + r"])معدل"), "میانگین"),
    # «معدل مشروطی» ↔ «میانگین نمرات قابل قبول ... مشروط» in the regulations.
    (
        re.compile(
            r"(?=[\s\S]*?(?<![" + _BOUNDARY + r"])معدل)"
            r"(?=[\s\S]*?(?<![" + _BOUNDARY + r"])مشروطی)"
        ),
        "نمرات",
    ),
    (
        re.compile(
            r"(?=[\s\S]*?(?<![" + _BOUNDARY + r"])معدل)"
            r"(?=[\s\S]*?(?<![" + _BOUNDARY + r"])مشروطی)"
        ),
        "قابل قبول",
    ),
    (re.compile(r"(?<![" + _BOUNDARY + r"])مشروطی"), "مشروط"),
)


def _fold(text: str) -> str:
    value = str(text or "").translate(_FOLD).lower()
    return re.sub(r"\s+", " ", value)


def _contains_phrase(folded_text: str, phrase: str) -> bool:
    """True when ``phrase`` already occurs as a whole word/phrase."""
    folded_phrase = _fold(phrase).strip()
    if not folded_phrase:
        return False
    parts = [re.escape(part) for part in folded_phrase.split()]
    pattern = (
        r"(?<![" + _BOUNDARY + r"])"
        + r"\s+".join(parts)
        + r"(?![" + _BOUNDARY + r"])"
    )
    return re.search(pattern, folded_text) is not None


def expansion_terms(question: str) -> List[str]:
    """Return canonical variant phrases that should be added to the query."""
    folded = _fold(question)
    terms: List[str] = []
    for pattern, addition in _EXPANSIONS:
        if (
            pattern.search(folded)
            and not _contains_phrase(folded, addition)
            and addition not in terms
        ):
            terms.append(addition)
    return terms


def expand_search_query(question: str) -> str:
    """Return the original question plus any applicable canonical variants."""
    text = str(question or "").strip()
    if not text:
        return ""
    terms = expansion_terms(text)
    if not terms:
        return text
    return "{} {}".format(text, " ".join(terms))


__all__ = ["expand_search_query", "expansion_terms"]
