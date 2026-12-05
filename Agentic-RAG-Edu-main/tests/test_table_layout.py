"""Unit tests for the table-aware layout helpers.

Scope: `modules/chunking/table_layout.py` only — pure functions, no hazm, no
numpy, no model.  Run standalone (works in any Python environment):

    python tests/test_table_layout.py
    # or with pytest:
    pytest tests/test_table_layout.py -q

The rules under test are the ones that keep a Markdown table usable after
chunking:

  * parts never end/start in the middle of a row;
  * every part repeats the header (+ separator) row;
  * a single oversized row is word-split but still carries the header;
  * embedding serialisation is "column: value | column: value";
  * prose is packed by lines, not by an arbitrary character offset.
"""
from __future__ import annotations

import importlib.util
import os
import pathlib
import sys

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT))

# Load the module by path: importing the `modules.chunking` package would drag
# in `core.models` (numpy) and hazm, which this pure helper must not require.
_spec = importlib.util.spec_from_file_location(
    "table_layout", _REPO_ROOT / "modules" / "chunking" / "table_layout.py"
)
table_layout = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(table_layout)

is_separator_row = table_layout.is_separator_row
is_table_row = table_layout.is_table_row
looks_like_table = table_layout.looks_like_table
serialize_table_block = table_layout.serialize_table_block
split_content_with_tables = table_layout.split_content_with_tables
split_table_block = table_layout.split_table_block
table_vector_text = table_layout.table_vector_text

HEADER = "| نیمسال | نام درس | واحد |"
SEPARATOR = "| :--- | :--- | :--- |"
ROWS = [
    f"| نیمسال {i} | درس شماره {i} با نام نسبتاً طولانی | {i} |"
    for i in range(1, 41)
]


def _tokens(text: str) -> int:
    """Deterministic word-based estimator (no tokenizer dependency)."""
    return max(1, len(text.split()))


def _block(rows=None):
    return [HEADER, SEPARATOR] + list(ROWS if rows is None else rows)


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------

def test_detects_table_row_and_separator():
    assert is_table_row(HEADER)
    assert is_table_row("   | x | y |")
    assert is_separator_row(SEPARATOR)
    assert is_separator_row("|---|:--:|")
    assert not is_separator_row("| a | b |")
    assert not is_table_row("متن معمولی | داخل متن")


def test_looks_like_table():
    assert looks_like_table("مقدمه\n\n" + HEADER + "\n" + SEPARATOR)
    assert not looks_like_table("مقدمه بدون جدول\nخط دوم")


# ---------------------------------------------------------------------------
# Splitting
# ---------------------------------------------------------------------------

def test_table_split_repeats_header_in_every_part():
    parts = split_table_block(_block(), budget=40, token_fn=_tokens)
    assert len(parts) > 1
    for part in parts:
        lines = part.splitlines()
        assert lines[0] == HEADER
        assert lines[1] == SEPARATOR
        assert len(lines) >= 3  # at least one data row


def test_table_split_never_breaks_a_row():
    rows = set(ROWS)
    parts = split_table_block(_block(), budget=40, token_fn=_tokens)
    for part in parts:
        body = part.splitlines()[2:]
        assert body, "every part must carry at least one data row"
        for line in body:
            assert line in rows, f"broken row: {line!r}"


def test_table_split_keeps_all_rows_exactly_once():
    parts = split_table_block(_block(), budget=40, token_fn=_tokens)
    collected = []
    for part in parts:
        collected.extend(part.splitlines()[2:])
    assert collected == ROWS


def test_table_split_respects_budget_when_a_row_fits():
    budget = 40
    parts = split_table_block(_block(), budget=budget, token_fn=_tokens)
    for part in parts[:-1]:
        assert _tokens(part) <= budget + 2, f"part over budget: {_tokens(part)}"


def test_oversized_single_row_is_split_but_keeps_header():
    long_row = "| " + " | ".join(["کلمه"] * 200) + " |"
    block = [HEADER, SEPARATOR, long_row]
    parts = split_table_block(block, budget=30, token_fn=_tokens)
    assert len(parts) > 1
    for part in parts:
        lines = part.splitlines()
        assert lines[0] == HEADER
        assert lines[1] == SEPARATOR


def test_small_table_is_a_single_part():
    block = [HEADER, SEPARATOR, "| یک | درس | ۳ |"]
    parts = split_table_block(block, budget=200, token_fn=_tokens)
    assert len(parts) == 1
    assert parts[0].splitlines()[0] == HEADER


# ---------------------------------------------------------------------------
# Mixed content (prose + table)
# ---------------------------------------------------------------------------

def test_split_content_keeps_prose_and_table_together_when_it_fits():
    text = "مقدمه کوتاه.\n\n" + "\n".join([HEADER, SEPARATOR, "| یک | درس | ۳ |"])
    parts = split_content_with_tables(text, budget=200, token_fn=_tokens)
    assert len(parts) == 1
    assert "مقدمه کوتاه." in parts[0]
    assert HEADER in parts[0]


def test_split_content_separates_oversized_table_parts():
    text = "مقدمه.\n\n" + "\n".join(_block())
    parts = split_content_with_tables(text, budget=40, token_fn=_tokens)
    table_parts = [p for p in parts if HEADER in p]
    assert len(table_parts) > 1
    for part in table_parts:
        assert part.splitlines()[0] == HEADER or HEADER in part.splitlines()[0]


def test_split_content_packs_prose_by_lines():
    lines = [f"خط شماره {i} با چند کلمه توضیح" for i in range(30)]
    text = "\n".join(lines)
    parts = split_content_with_tables(text, budget=20, token_fn=_tokens)
    assert len(parts) > 1
    for part in parts:
        for line in part.splitlines():
            assert line in lines, f"broken line: {line!r}"


def test_pipe_rows_without_separator_are_still_packed_by_lines():
    """خروجی pypdf ممکن است سطر جداکننده نداشته باشد؛ نباید وسط سطر بریده شود."""
    rows = [f"| ردیف {i} | مقدار {i} |" for i in range(40)]
    parts = split_content_with_tables("\n".join(rows), budget=20, token_fn=_tokens)
    assert len(parts) > 1
    for part in parts:
        for line in part.splitlines():
            assert line in rows, f"broken row: {line!r}"


# ---------------------------------------------------------------------------
# Serialisation (embedding text)
# ---------------------------------------------------------------------------

def test_serialize_table_block_uses_column_names():
    block = [HEADER, SEPARATOR, "| نیمسال اول | ریاضی ۱ | ۳ |"]
    out = serialize_table_block(block)
    assert out == "نیمسال: نیمسال اول | نام درس: ریاضی ۱ | واحد: ۳"


def test_serialize_skips_empty_cells_and_secondary_separators():
    block = [HEADER, SEPARATOR, SEPARATOR, "| نیمسال دوم | | ۴ |"]
    out = serialize_table_block(block)
    assert out == "نیمسال: نیمسال دوم | واحد: ۴"


def test_table_vector_text_prefixes_breadcrumb():
    block = [HEADER, SEPARATOR, "| یک | درس | ۳ |"]
    vec = table_vector_text("\n".join(block), "سند > جدول دروس")
    assert vec.startswith("سند > جدول دروس:\n")
    assert "نام درس: درس" in vec
    # The embedding string must not carry raw table pipes between cells.
    body = vec.split("\n", 1)[1]
    assert "|" not in body.replace(" | ", "")


def main() -> int:
    import traceback

    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in tests:
        try:
            fn()
            passed += 1
        except Exception:
            failed += 1
            print(f"FAIL {fn.__name__}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {len(tests)} total")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
