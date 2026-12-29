# -*- coding: utf-8 -*-
"""Backend-side retrieval query expansion for known Persian phrase variants.

The index keeps literal Persian tokens (no stemmer/lemmatizer), so a question
using «استعداد درخشان» may miss the regulation titled «آیین‌نامه استعدادهای
درخشان».  This module appends canonical variants to the retrieval query only;
the policy prompt still receives the user's original wording.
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
    }
)

# (compiled matcher on folded text, canonical variant to append)
_EXPANSIONS = (
    (re.compile(r"استعداد\s+درخشان"), "استعدادهای درخشان"),
    (re.compile(r"استعدادهای\s+درخشان"), "استعداد درخشان"),
)


def _fold(text: str) -> str:
    value = str(text or "").translate(_FOLD)
    return re.sub(r"\s+", " ", value)


def expansion_terms(question: str) -> List[str]:
    """Return canonical variant phrases that should be added to the query."""
    folded = _fold(question)
    terms: List[str] = []
    for pattern, addition in _EXPANSIONS:
        if pattern.search(folded) and addition not in folded and addition not in terms:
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
