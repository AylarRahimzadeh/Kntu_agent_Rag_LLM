# -*- coding: utf-8 -*-
"""PE-T25: one citation parser/renderer for all supported bracket shapes."""
from __future__ import annotations

import pytest

from agentic_v2 import citations
from agentic_v2 import policy_prompt as pp


@pytest.mark.parametrize(
    "text,num_sources,valid,invalid",
    [
        ("[1]", 3, [1], []),
        ("[1][3]", 3, [1, 3], []),
        ("[1, 2]", 3, [1, 2], []),
        ("[۱، ۲]", 3, [1, 2], []),
        ("[منبع ۱]", 3, [1], []),
        ("[منبع 1, 2]", 3, [1, 2], []),
        ("[ 1 , 2 ]", 3, [1, 2], []),
        ("[١، ٢]", 3, [1, 2], []),
        ("[منبع ١, ٢]", 3, [1, 2], []),
        ("[1, 2, 3]", 3, [1, 2, 3], []),
        ("[منبع 1, 2, 3]", 3, [1, 2, 3], []),
        ("[1][1]", 3, [1], []),
        ("[1, 99]", 3, [1], [99]),
        ("[0]", 3, [], [0]),
        ("[5]", 3, [], [5]),
        ("[-1]", 3, [], [-1]),
        ("هیچ ارجاعی نیست", 3, [], []),
    ],
)
def test_parse_citations_shapes(text, num_sources, valid, invalid):
    result = citations.parse_citations(text, num_sources)
    assert list(result.valid_indices) == valid
    assert list(result.invalid_indices) == invalid


@pytest.mark.parametrize(
    "text,expected_raw",
    [
        ("[1]", ["[1]"]),
        ("[1][3]", ["[1]", "[3]"]),
        ("[1, 2]", ["[1, 2]"]),
        ("[منبع ۱]", ["[منبع ۱]"]),
        ("متن [1] و [2, 3]", ["[1]", "[2, 3]"]),
    ],
)
def test_parse_citations_raw_matches(text, expected_raw):
    result = citations.parse_citations(text, 3)
    assert list(result.raw_matches) == expected_raw


def test_parse_citations_reports_positions_and_all_indices():
    result = citations.parse_citations("متن [1, 3] و [۲]", 3)
    assert len(result.matches) == 2
    assert result.matches[0].start < result.matches[1].start
    assert result.matches[0].indices == (1, 3)
    assert result.matches[1].indices == (2,)
    assert result.all_indices == (1, 3, 2)


def test_parse_citations_out_of_range_flag():
    assert citations.parse_citations("[1, 99]", 3).has_out_of_range is True
    assert citations.parse_citations("[1, 2]", 3).has_out_of_range is False


@pytest.mark.parametrize(
    "text,cited,expected",
    [
        ("[2]", [2, 4], "[۱]"),
        ("[2][4]", [2, 4], "[۱][۲]"),
        ("[2, 4]", [2, 4], "[۱, ۲]"),
        ("[۲، ۴]", [2, 4], "[۱، ۲]"),
        ("[منبع ۲]", [2, 4], "[منبع ۱]"),
        ("[منبع 2, 4]", [2, 4], "[منبع ۱, ۲]"),
        ("متن [2] و [4]", [2, 4], "متن [۱] و [۲]"),
        ("[5]", [2, 4], "[5]"),
        ("[2, 99]", [2, 4], "[2, 99]"),
        ("[1][2]", [1, 2], "[1][2]"),
        ("[1]", [], "[1]"),
        ("[منبع 4]", [2, 4], "[منبع ۲]"),
        ("[ 2 , 4 ]", [2, 4], "[۱, ۲]"),
        ("[۲ ، ۴]", [2, 4], "[۱، ۲]"),
    ],
)
def test_renumber_citations_shapes(text, cited, expected):
    assert citations.renumber_citations(text, cited) == expected


def test_render_citation_forms():
    assert citations.render_citation([1, 2]) == "[۱, ۲]"
    assert citations.render_citation([1, 2], source_word=True) == "[منبع ۱, ۲]"
    assert citations.render_citation([1, 2], persian_digits=False) == "[1, 2]"
    assert citations.render_citation([1, 2], separator="، ") == "[۱، ۲]"


def test_mapping_is_consistent_with_source_cards():
    sources = [{"doc_name": "s1"}, {"doc_name": "s2"}, {"doc_name": "s3"}]
    answer = "پاسخ [2][3] و [منبع 3]."
    parsed = citations.parse_citations(answer, len(sources))
    assert list(parsed.valid_indices) == [2, 3]
    shown = [sources[i - 1] for i in parsed.valid_indices]
    assert [source["doc_name"] for source in shown] == ["s2", "s3"]

    rewritten = citations.renumber_citations(answer, list(parsed.valid_indices))
    reparsed = citations.parse_citations(rewritten, len(shown))
    assert list(reparsed.valid_indices) == [1, 2]


def test_public_policy_prompt_api_is_preserved():
    answer = "پاسخ [2][4] و [منبع 4]."
    assert pp.cited_indices(answer, 4) == [2, 4]
    assert pp.hallucinated_indices("پاسخ [2][99]", 4) == [99]
    assert pp.renumber_citations(answer, [2, 4]) == "پاسخ [۱][۲] و [منبع ۲]."
    sources = [{"doc_name": "s1"}, {"doc_name": "s2"}, {"doc_name": "s3"}, {"doc_name": "s4"}]
    assert [s["doc_name"] for s in pp.filter_cited_sources(answer, sources)] == ["s2", "s4"]


def test_out_of_range_mixed_bracket_is_left_untouched():
    answer = "پاسخ [2, 99] و [2]."
    assert citations.renumber_citations(answer, [2, 4]) == "پاسخ [2, 99] و [۱]."
