# -*- coding: utf-8 -*-
"""PE-T25 — one citation parser/renderer for every supported bracket shape.

Supported shapes (ASCII/Persian/Arabic digits, optional ``منبع``):
    [1]  [1][3]  [1, 2]  [۱، ۲]  [منبع ۱]  [منبع 1, 2]  [ 1 , 2 ]

The parser reports valid and out-of-range indices plus the raw matches; the
renderer renumbers every mapped shape while leaving a bracket that contains an
unmapped index untouched (a hallucinated number must never be silently
re-pointed at a real source card).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple

logger = logging.getLogger(__name__)

_NUM = r"-?[0-9۰-۹٠-٩]+"
_CITE_BRACKET_RE = re.compile(
    r"\[\s*(?:منبع\s*)?" + _NUM + r"(?:\s*[,،]\s*(?:منبع\s*)?" + _NUM + r")*\s*\]"
)
_NUM_RE = re.compile(_NUM)

_DIGIT_MAP = {ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}
_DIGIT_MAP.update({ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")})
_TO_PERSIAN = {ord(str(i)): "۰۱۲۳۴۵۶۷۸۹"[i] for i in range(10)}


@dataclass(frozen=True)
class CitationMatch:
    """One bracket occurrence in the text."""

    raw: str
    start: int
    end: int
    indices: Tuple[int, ...]


@dataclass(frozen=True)
class CitationParseResult:
    """Structured result of :func:`parse_citations`."""

    valid_indices: Tuple[int, ...]
    invalid_indices: Tuple[int, ...]
    raw_matches: Tuple[str, ...]
    matches: Tuple[CitationMatch, ...]

    @property
    def all_indices(self) -> Tuple[int, ...]:
        return tuple(match for item in self.matches for match in item.indices)

    @property
    def has_out_of_range(self) -> bool:
        return bool(self.invalid_indices)


def _indices_in(raw: str) -> Tuple[int, ...]:
    out: List[int] = []
    for token in _NUM_RE.finditer(raw or ""):
        try:
            out.append(int(token.group(0).translate(_DIGIT_MAP)))
        except ValueError:
            continue
    return tuple(out)


def parse_citations(text: str, num_sources: int) -> CitationParseResult:
    """Parse every citation-shaped bracket in ``text``.

    ``valid_indices`` are unique in first-appearance order; ``invalid_indices``
    preserve duplicates so a log can show repeated hallucinated numbers.
    """
    valid: List[int] = []
    invalid: List[int] = []
    raw_matches: List[str] = []
    matches: List[CitationMatch] = []
    for match in _CITE_BRACKET_RE.finditer(text or ""):
        indices = _indices_in(match.group(0))
        if not indices:
            continue
        raw_matches.append(match.group(0))
        matches.append(
            CitationMatch(
                raw=match.group(0),
                start=match.start(),
                end=match.end(),
                indices=indices,
            )
        )
        for number in indices:
            if 1 <= number <= num_sources:
                if number not in valid:
                    valid.append(number)
            else:
                invalid.append(number)
    return CitationParseResult(
        valid_indices=tuple(valid),
        invalid_indices=tuple(invalid),
        raw_matches=tuple(raw_matches),
        matches=tuple(matches),
    )


def strip_citations(text: str) -> str:
    """Remove every citation-shaped bracket from text (non-answer decisions)."""
    return _CITE_BRACKET_RE.sub("", text or "")


def render_citation(
    indices: Iterable[int],
    *,
    source_word: bool = False,
    separator: str = ", ",
    persian_digits: bool = True,
) -> str:
    """Render a canonical bracket from already-mapped 1-based indices."""
    values: List[str] = []
    for number in indices:
        text = str(int(number))
        values.append(text.translate(_TO_PERSIAN) if persian_digits else text)
    body = separator.join(values)
    return "[منبع {}]".format(body) if source_word else "[{}]".format(body)


def renumber_citations(answer: str, cited: Sequence[int]) -> str:
    """Rewrite mapped citations to the filtered source-card numbering.

    ``cited`` is the ordered list of original source IDs that survived the
    cited-only filter. Mapping ``cited[j] -> j+1`` is applied to every supported
    bracket shape. A bracket containing any unmapped/out-of-range number is left
    untouched (and logged) so a hallucinated citation cannot point at a wrong
    card.
    """
    if not cited:
        return answer
    mapping = {old: new for new, old in enumerate(cited, start=1)}
    if all(old == new for old, new in mapping.items()):
        return answer  # already contiguous from 1 — nothing to rewrite

    def _sub(match: "re.Match[str]") -> str:
        raw = match.group(0)
        indices = _indices_in(raw)
        if not indices or any(number not in mapping for number in indices):
            logger.debug("citation.renumber.left_unmapped raw=%s", raw)
            return raw
        separator = "، " if "،" in raw else ", "
        rendered = render_citation(
            (mapping[number] for number in indices),
            source_word=("منبع" in raw),
            separator=separator,
            persian_digits=True,
        )
        return rendered

    return _CITE_BRACKET_RE.sub(_sub, answer or "")


__all__ = [
    "CitationMatch",
    "CitationParseResult",
    "parse_citations",
    "render_citation",
    "renumber_citations",
    "strip_citations",
]
