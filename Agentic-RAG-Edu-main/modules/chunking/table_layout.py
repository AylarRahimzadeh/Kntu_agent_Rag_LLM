"""Markdown table layout helpers shared by the chunkers.

Why this module exists
----------------------
The legacy overflow path in the chunkers split text with a *word* tokenizer and
re-joined the tokens with single spaces.  For a Markdown table that is
catastrophic: every row newline disappears, rows are glued together, and the
header row is present only in the first part — so parts 2..n are unreadable
pipe soup that still costs the full token budget.

These helpers implement the table-aware rules:

1. **Row integrity** — a table is split between rows, never inside a row.
2. **Header repetition** — every part starts with the header (+ separator)
   row, so each part is a valid, self-contained Markdown table.
3. **Line-first splitting** — prose is packed by lines; only a single line
   that alone exceeds the budget is split at word boundaries.
4. **Embedding serialisation** — ``serialize_table_block`` turns a table into
   ``column: value | column: value`` lines, which embed/retrieve far better than
   raw pipes while ``Chunk.text`` keeps the pristine Markdown for the LLM.

The module is dependency-free on purpose (no hazm/torch/numpy) so it can be
unit-tested in any environment and reused by the web-app preview.
"""
from __future__ import annotations

from typing import Callable, Iterator, List, Sequence, Tuple

TokenFn = Callable[[str], int]


# ---------------------------------------------------------------------------
# Row detection
# ---------------------------------------------------------------------------

def is_table_row(line: str) -> bool:
    """A data/header row: first non-space character is a pipe."""
    return line.lstrip().startswith("|")


def is_separator_row(line: str) -> bool:
    """``|---|:--:|`` style row: pipes, dashes, colons and spaces only."""
    s = line.strip()
    if not s.startswith("|") or "-" not in s:
        return False
    return all(ch in "|-: \t" for ch in s)


def is_table_start(lines: Sequence[str], index: int) -> bool:
    """A table starts at a pipe row immediately followed by a separator row."""
    return (
        index + 1 < len(lines)
        and is_table_row(lines[index])
        and is_separator_row(lines[index + 1])
    )


def iter_table_blocks(lines: Sequence[str]) -> Iterator[Tuple[int, int]]:
    """Yield ``(start, end)`` half-open ranges of Markdown table blocks."""
    i = 0
    total = len(lines)
    while i < total:
        if is_table_start(lines, i):
            j = i + 2
            while j < total and (is_table_row(lines[j]) or is_separator_row(lines[j])):
                j += 1
            yield i, j
            i = j
        else:
            i += 1


def looks_like_table(text: str) -> bool:
    """True when the text contains at least one Markdown table row."""
    return any(is_table_row(line) for line in text.splitlines())


# ---------------------------------------------------------------------------
# Cell parsing / serialisation
# ---------------------------------------------------------------------------

def parse_cells(row: str) -> List[str]:
    """Split a Markdown row into trimmed cells (leading/trailing pipes dropped)."""
    s = row.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.strip() for cell in s.split("|")]


def header_cells(block: Sequence[str]) -> List[str]:
    """Header cells of a table block, or ``[]`` when the block is header-only."""
    return parse_cells(block[0]) if block else []


def serialize_table_block(block: Sequence[str]) -> str:
    """Render a table block as ``column: value | column: value`` lines.

    Used for the embedding string (``Chunk.vector_text``) only: the retrievable
    sentence keeps the column names next to each value, which is what makes a
    single row answerable ("نام درس: ریاضی ۲ | تعداد واحد: ۳ ...").
    Rows with no non-empty cell are skipped; unknown columns fall back to
    ``ستون N``.
    """
    if not block:
        return ""
    header = header_cells(block)
    start = 2 if len(block) > 1 and is_separator_row(block[1]) else 1
    lines: List[str] = []
    for row in block[start:]:
        if is_separator_row(row):
            continue
        cells = parse_cells(row)
        pairs: List[str] = []
        for idx, value in enumerate(cells):
            if not value:
                continue
            key = header[idx] if idx < len(header) and header[idx] else f"ستون {idx + 1}"
            pairs.append(f"{key}: {value}")
        if pairs:
            lines.append(" | ".join(pairs))
    return "\n".join(lines)


def serialize_tables_in_text(text: str) -> str:
    """Replace every table block in ``text`` with its serialised form."""
    lines = text.splitlines()
    out: List[str] = []
    i = 0
    total = len(lines)
    while i < total:
        if is_table_start(lines, i):
            j = i + 2
            while j < total and (is_table_row(lines[j]) or is_separator_row(lines[j])):
                j += 1
            out.append(serialize_table_block(lines[i:j]))
            i = j
        else:
            out.append(lines[i])
            i += 1
    return "\n".join(line for line in out if line is not None)


def table_vector_text(text: str, hierarchy_path: str) -> str:
    """Embedding string for a table chunk: breadcrumb + serialised rows."""
    body = serialize_tables_in_text(text).strip()
    return f"{hierarchy_path}:\n{body}" if hierarchy_path else body


# ---------------------------------------------------------------------------
# Splitting
# ---------------------------------------------------------------------------

def _split_words(text: str, budget: int, token_fn: TokenFn) -> List[str]:
    """Last-resort split of a single oversized line at whitespace boundaries."""
    words = text.split()
    if not words:
        return [text]
    parts: List[str] = []
    current: List[str] = []
    used = 0
    for word in words:
        cost = token_fn(word)
        if current and used + cost > budget:
            parts.append(" ".join(current))
            current = []
            used = 0
        current.append(word)
        used += cost
    if current:
        parts.append(" ".join(current))
    return parts or [text]


def split_table_block(block: Sequence[str], budget: int, token_fn: TokenFn) -> List[str]:
    """Split a table block between rows, repeating the header in every part.

    ``block[0]`` is the header row; ``block[1]`` is the separator when present.
    A part always contains header (+separator) followed by whole rows.  A single
    row that alone exceeds the remaining budget is word-split and every fragment
    is re-attached to the header, so no context is lost.
    """
    if not block:
        return []
    budget = max(1, budget)
    has_sep = len(block) > 1 and is_separator_row(block[1])
    prefix: List[str] = list(block[:2]) if has_sep else list(block[:1])
    rows: List[str] = list(block[2:] if has_sep else block[1:])
    prefix_text = "\n".join(prefix)
    prefix_tokens = token_fn(prefix_text)

    parts: List[str] = []
    current: List[str] = list(prefix)
    used = prefix_tokens

    def flush() -> None:
        nonlocal current, used
        if len(current) > len(prefix):
            parts.append("\n".join(current))
        current = list(prefix)
        used = prefix_tokens

    for row in rows:
        row_tokens = token_fn(row) + 1  # +1 for the newline
        if used + row_tokens <= budget:
            current.append(row)
            used += row_tokens
            continue

        if len(current) > len(prefix):
            flush()

        room = budget - prefix_tokens
        if room <= 0 or row_tokens > room:
            # The row cannot fit even on its own → split it by words.
            for fragment in _split_words(row, max(1, room), token_fn):
                fragment_tokens = token_fn(fragment) + 1
                if used + fragment_tokens > budget and len(current) > len(prefix):
                    flush()
                current.append(fragment)
                used += fragment_tokens
        else:
            current.append(row)
            used += row_tokens

    if len(current) > len(prefix):
        parts.append("\n".join(current))

    # A table with no data rows still deserves one chunk.
    return parts or [prefix_text]


def split_content_with_tables(text: str, budget: int, token_fn: TokenFn) -> List[str]:
    """Split content into budget-sized parts, preserving tables and line breaks.

    Prose is packed line-by-line (never mid-line unless a single line is itself
    oversized).  A table that fits in the remaining room is appended to the
    current part; otherwise the current part is closed and the table is split
    with :func:`split_table_block` so the header repeats in every fragment.
    """
    if not text:
        return []
    budget = max(1, budget)
    lines = text.splitlines()
    total = len(lines)

    parts: List[str] = []
    current: List[str] = []
    used = 0

    def flush() -> None:
        nonlocal current, used
        if current:
            parts.append("\n".join(current))
        current = []
        used = 0

    i = 0
    while i < total:
        if is_table_start(lines, i):
            j = i + 2
            while j < total and (is_table_row(lines[j]) or is_separator_row(lines[j])):
                j += 1
            block = lines[i:j]
            block_parts = split_table_block(block, budget, token_fn)

            if len(block_parts) == 1:
                block_tokens = token_fn(block_parts[0]) + 1
                if current and used + block_tokens > budget:
                    flush()
                if not current:
                    # A table always starts its own part: it must not be glued
                    # to unrelated prose that precedes the header.
                    parts.append(block_parts[0])
                else:
                    current.append(block_parts[0])
                    used += block_tokens
            else:
                flush()
                parts.extend(block_parts)
            i = j
            continue

        line = lines[i]
        line_tokens = token_fn(line) + 1
        if used + line_tokens <= budget:
            current.append(line)
            used += line_tokens
        else:
            flush()
            if line_tokens > budget:
                parts.extend(_split_words(line, budget, token_fn))
            else:
                current = [line]
                used = line_tokens
        i += 1

    flush()
    return [part for part in parts if part.strip()]
