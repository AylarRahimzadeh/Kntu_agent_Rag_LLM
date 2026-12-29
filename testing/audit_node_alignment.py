# -*- coding: utf-8 -*-
"""Phase 0: audit gold node-path alignment and node-aware baseline outcomes.

This script does NOT modify the corpus or index.  It answers three questions
for every ``{doc, node}`` reference in the frozen B1 evaluation set:

1. Where does the gold node come from in the source document?
   - a Markdown heading, article metadata/title, outline/section, table
     header/row/cell, numbered/bold list label, plain body text, or a
     semantic alias that is not literal source text;
2. Does the current engine metadata (effective ``hierarchy_path`` after the
   Phase-3 fallback) already expose this node, and which current chunks carry
   the matching content?
3. What happened in the frozen baseline retrieval run and end-to-end run
   (node hit, path-only miss, wrong node in the right document, wrong doc)?

Outputs (under ``--out-dir``):
- ``gold_node_alignment.json``  full per-reference evidence and provenance
- ``gold_node_alignment.csv``   flat review sheet (UTF-8 with BOM)
- ``gold_node_alignment.md``    summary, cross-tabs and manual-review list
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "Agentic-RAG-Edu-main"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

from modules.chunking.table_layout import (  # noqa: E402
    header_cells,
    is_separator_row,
    iter_table_blocks,
    parse_cells,
)

DEFAULT_GOLD = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "b1_production_167_reviewed.jsonl"
)
DEFAULT_DOC_MAP = (
    ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
    / "production_doc_map.json"
)
DEFAULT_MANIFEST = ROOT / "dataset-audit" / "manifest.csv"
DEFAULT_KNOWLEDGE = ROOT / "dataset-audit" / "knowledge"
DEFAULT_TABLE_CHUNKS = (
    ROOT / "dataset-audit" / "knowledge_table" / "chunks_table.jsonl"
)
DEFAULT_MD_ROOT = ROOT / "final_database_md"
DEFAULT_RETRIEVAL_RUN = (
    ROOT / "testing" / "reports" / "b1_retrieval_table_engine_20261221"
)
DEFAULT_E2E_RUN = ROOT / "testing" / "reports" / "b2_b3_20261221_valid"

_PERSIAN_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)
_ARABIC_FOLD = str.maketrans(
    {
        "ي": "ی",
        "ك": "ک",
        "ة": "ه",
        "ۀ": "ه",
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ؤ": "و",
        "ئ": "ی",
        "ى": "ی",
    }
)


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def sha256_file(path: Path) -> Optional[str]:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def fold_text(value: Any) -> str:
    """Unify Persian/Arabic forms, digits, markdown noise and whitespace."""
    text = html.unescape(str(value or ""))
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_PERSIAN_DIGITS).translate(_ARABIC_FOLD)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = (
        text.replace("\u200c", "")
        .replace("\u200f", " ")
        .replace("\u200e", " ")
        .replace("\u0640", "")
    )
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"[*_`]+", " ", text)
    text = (
        text.replace("–", "-")
        .replace("—", "-")
        .replace("−", "-")
        .replace("ـ", "")
    )
    return re.sub(r"\s+", " ", text).strip()


def key_of(value: Any) -> str:
    """Comparison key: only letters/digits, no spaces/punctuation/dashes."""
    folded = fold_text(value).lower()
    return "".join(ch for ch in folded if ch.isalnum())


def tokens_of(value: Any) -> List[str]:
    return re.findall(r"[0-9a-z\u0600-\u06ff]+", fold_text(value).lower())


def eval_norm(value: Any) -> str:
    """Exact normalisation used by testing/b1_real_eval.py (node_hit)."""
    ascii_text = str(value or "").translate(_PERSIAN_DIGITS)
    return re.sub(r"[\s\u200c\u200f\u200e]+", "", ascii_text)


def display_clean(value: Any) -> str:
    """Human-readable text without markdown decoration, digits preserved."""
    text = html.unescape(str(value or ""))
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"[*_`]+", "", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def split_segments(node: str) -> List[str]:
    return [part.strip() for part in re.split(r"\s*>\s*", str(node or "")) if part.strip()]


def to_int_or_zero(value: Any) -> int:
    if value in (None, "", "-"):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def fa_int(value: int) -> str:
    return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def engine_fallback_path(record: Dict[str, Any]) -> str:
    """Replicate Phase3Indexer's hierarchy_path fallback exactly."""
    breadcrumb = str(record.get("hierarchy_path") or "").strip()
    if breadcrumb:
        return breadcrumb
    title = str(record.get("title") or "").strip()
    parts = [title] if title else []
    article_no = to_int_or_zero(record.get("article_no"))
    note_no = to_int_or_zero(record.get("note_no"))
    if article_no:
        parts.append(f"ماده {fa_int(article_no)}")
    if note_no:
        parts.append(f"تبصره {fa_int(note_no)}")
    return " > ".join(parts)


def parse_article_no(segment: str) -> Optional[int]:
    match = re.search(r"ماده\s*([0-9]+)", fold_text(segment))
    return int(match.group(1)) if match else None


def parse_note_no(segment: str) -> Optional[int]:
    folded = fold_text(segment)
    if "تبصره" not in folded:
        return None
    match = re.search(r"تبصره\s*([0-9]+)", folded)
    return int(match.group(1)) if match else -1  # -1 = unnumbered


def parse_clause_label(segment: str) -> Optional[Tuple[int, int, str]]:
    folded = fold_text(segment).strip()
    match = re.fullmatch(r"([0-9]+)\s*([.\-])\s*([0-9]+)", folded)
    if not match:
        return None
    return int(match.group(1)), int(match.group(3)), match.group(2)


def article_title_from_segment(segment: str) -> str:
    folded = fold_text(segment)
    match = re.match(r"ماده\s*[0-9]+\s*[-.:]*\s*(.*)$", folded)
    return (match.group(1) if match else folded).strip(" -.:")


class DocStructure:
    """Source/document/chunk structure for one production document."""

    def __init__(
        self,
        doc_id: str,
        manifest_row: Dict[str, Any],
        md_lines: Sequence[str],
        article_record: Dict[str, Any],
        chunks: Sequence[Dict[str, Any]],
    ) -> None:
        self.doc_id = doc_id
        self.manifest_row = manifest_row
        self.title = display_clean(manifest_row.get("title") or doc_id)
        self.md_lines = list(md_lines)
        self.article_record = article_record or {}
        self.chunks = list(chunks)
        self.headings: List[Dict[str, Any]] = []
        self.line_records: List[Dict[str, Any]] = []
        self.tables: List[Dict[str, Any]] = []
        self._build_lines()
        self._build_tables()
        self._build_articles()

    def _build_lines(self) -> None:
        for line_no, raw in enumerate(self.md_lines, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            heading_match = re.match(r"^\s{0,3}(#{1,6})\s+(.*)$", raw)
            is_heading = bool(heading_match)
            level = len(heading_match.group(1)) if heading_match else 0
            if heading_match:
                clean = display_clean(heading_match.group(2))
                self.headings.append(
                    {
                        "line": line_no,
                        "level": level,
                        "text": clean,
                        "key": key_of(clean),
                    }
                )
            clean_line = display_clean(stripped)
            if not clean_line:
                continue
            # Extract bold/list labels as a separate structural hint.
            bold_labels = [
                display_clean(label)
                for label in re.findall(r"\*\*(.+?)\*\*", raw)
                if display_clean(label)
            ]
            list_label = None
            list_match = re.match(
                r"^\s*(?:[-*•]|(?:\d+|[۰-۹]+)[\.\)\-])\s+(.+)$", clean_line
            )
            if list_match:
                list_label = list_match.group(1).strip()
            self.line_records.append(
                {
                    "line": line_no,
                    "raw": raw,
                    "text": clean_line,
                    "key": key_of(clean_line),
                    "is_heading": is_heading,
                    "heading_level": level,
                    "bold_labels": bold_labels,
                    "bold_keys": [key_of(label) for label in bold_labels],
                    "list_label": list_label,
                    "list_key": key_of(list_label) if list_label else "",
                }
            )

    def _build_tables(self) -> None:
        heading_by_line = {heading["line"]: heading for heading in self.headings}
        for table_index, (start, end) in enumerate(
            iter_table_blocks(self.md_lines), start=1
        ):
            block = self.md_lines[start:end]
            if not block:
                continue
            table_heading = None
            for cursor in range(start - 1, -1, -1):
                candidate = heading_by_line.get(cursor + 1)
                if candidate is None:
                    continue
                # Course-level sub-headings (e.g. "چ) منابع علمی پیشنهادی:")
                # belong to the previous course, not to the next mini table.
                candidate_text = candidate["text"].strip()
                if re.match(r"^[\u0600-\u06FF]\s*[\)\]]\s*", candidate_text):
                    continue
                table_heading = candidate
                break
            preceding_text: List[str] = []
            for cursor in range(start - 1, max(-1, start - 6), -1):
                cleaned = display_clean(self.md_lines[cursor])
                if cleaned:
                    preceding_text.append(cleaned)
            headers = [display_clean(cell) for cell in header_cells(block)]
            has_sep = len(block) > 1 and is_separator_row(block[1])
            data_start = 2 if has_sep else 1
            raw_row_records: List[Dict[str, Any]] = []
            data_row_index = 0
            for offset, raw in enumerate(block[data_start:], start=data_start):
                if is_separator_row(raw):
                    continue
                data_row_index += 1
                line_no = start + offset + 1
                raw_cells = parse_cells(raw)
                row_cells = [display_clean(cell) for cell in raw_cells]
                if not any(row_cells):
                    continue
                raw_row_records.append(
                    {
                        "row_index": data_row_index,
                        "line": line_no,
                        "cells": row_cells,
                        "raw_cells": raw_cells,
                        "keys": [key_of(cell) for cell in row_cells],
                        "chunk_id": f"{self.doc_id}:tbl{table_index}:r{data_row_index}",
                        "is_subheader": False,
                    }
                )
            # Detect repeated "نام درس / تعداد واحد" sub-header rows used by
            # some 14-column paired tables (e.g. 005/008 curriculum docs).
            subheader_row = None
            for row in raw_row_records:
                nonempty_keys = [k for k in row["keys"] if k]
                if (
                    len(nonempty_keys) >= 4
                    and nonempty_keys.count("نامدرس") >= 2
                    and nonempty_keys.count("تعدادواحد") >= 2
                ):
                    row["is_subheader"] = True
                    subheader_row = row
                    break
            paired_columns = bool(
                subheader_row
                and headers
                and len(subheader_row["cells"]) == 2 * len(headers)
            )
            rows: List[Dict[str, Any]] = []
            cells: List[Dict[str, Any]] = []
            for row_record in raw_row_records:
                rows.append(row_record)
                if row_record["is_subheader"]:
                    continue
                for col_index, cell in enumerate(row_record["cells"]):
                    if not cell:
                        continue
                    raw_cell = row_record["raw_cells"][col_index]
                    parts = [
                        display_clean(part)
                        for part in re.split(r"<br\s*/?>", raw_cell, flags=re.I)
                        if display_clean(part)
                    ]
                    if paired_columns:
                        group_index = col_index // 2
                        header = (
                            headers[group_index]
                            if group_index < len(headers)
                            else ""
                        )
                        sub_header = (
                            subheader_row["cells"][col_index]
                            if col_index < len(subheader_row["cells"])
                            else ""
                        )
                    else:
                        group_index = col_index
                        header = headers[col_index] if col_index < len(headers) else ""
                        sub_header = ""
                    folded_cell = fold_text(cell)
                    is_packed = "نام درس" in folded_cell and (
                        len(parts) > 1 or folded_cell.count("نام درس") > 1
                    )
                    is_summary = "جمع واحد" in folded_cell
                    cells.append(
                        {
                            "row_index": row_record["row_index"],
                            "line": row_record["line"],
                            "col_index": col_index,
                            "group_index": group_index,
                            "header": header,
                            "sub_header": sub_header,
                            "text": cell,
                            "key": key_of(cell),
                            "folded": folded_cell,
                            "parts": parts,
                            "part_keys": [key_of(part) for part in parts],
                            "is_packed": is_packed,
                            "is_summary": is_summary,
                        }
                    )
            headers_folded = [fold_text(item) for item in headers]
            max_cells = max((len(row["cells"]) for row in rows), default=0)
            self.tables.append(
                {
                    "index": table_index,
                    "start_line": start + 1,
                    "end_line": end,
                    "heading": table_heading["text"] if table_heading else "",
                    "heading_key": table_heading["key"] if table_heading else "",
                    "heading_line": table_heading["line"] if table_heading else None,
                    "preceding_text": preceding_text,
                    "headers": headers,
                    "header_keys": [key_of(item) for item in headers_folded],
                    "header_join_key": "".join(key_of(item) for item in headers_folded),
                    "header_tokens": set(tokens_of(" ".join(headers_folded))),
                    "paired_columns": paired_columns,
                    "max_cells": max_cells,
                    "rows": rows,
                    "cells": cells,
                }
            )

    def _build_articles(self) -> None:
        record = self.article_record or {}
        self.articles: Dict[int, Dict[str, Any]] = {}
        for article in record.get("articles") or []:
            number = article.get("article_no")
            try:
                number = int(number)
            except (TypeError, ValueError):
                continue
            clauses = []
            for clause in article.get("clauses") or []:
                clauses.append(
                    {
                        "clause_no": clause.get("clause_no"),
                        "text": str(clause.get("text") or ""),
                        "key": key_of(clause.get("text") or ""),
                    }
                )
            self.articles[number] = {
                "title": display_clean(article.get("title") or ""),
                "title_key": key_of(article.get("title") or ""),
                "clauses": clauses,
            }
        self.sections = [
            {
                "title": display_clean(item.get("title") or ""),
                "key": key_of(item.get("title") or ""),
                "from_article": item.get("from_article"),
                "page": item.get("page"),
            }
            for item in record.get("sections") or []
            if display_clean(item.get("title") or "")
        ]
        self.outline = [
            {
                "title": display_clean(item.get("title") or ""),
                "key": key_of(item.get("title") or ""),
                "level": item.get("level"),
            }
            for item in record.get("outline") or []
            if display_clean(item.get("title") or "")
        ]
        self.chunk_by_id = {chunk["chunk_id"]: chunk for chunk in self.chunks}
        self.chunks_by_path: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for chunk in self.chunks:
            self.chunks_by_path[str(chunk.get("engine_path") or "")].append(chunk)


def _contains_match(short_key: str, long_key: str, min_len: int = 4) -> bool:
    if not short_key or not long_key:
        return False
    if short_key == long_key:
        return True
    if len(short_key) < min_len or len(long_key) < min_len:
        return False
    return short_key in long_key or long_key in short_key


def _token_overlap_score(needle: str, haystack: str) -> float:
    needle_tokens = {
        token for token in tokens_of(needle) if len(token) > 1 or token.isdigit()
    }
    if not needle_tokens:
        return 0.0
    hay_tokens = set(tokens_of(haystack))
    return round(len(needle_tokens & hay_tokens) / len(needle_tokens), 3)


def _match_table_header_list(
    segment: str, tables: Sequence[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Match synthetic ``جدول: header1 / header2`` node labels to tables."""
    folded = fold_text(segment)
    if "جدول" not in folded:
        return []
    body = folded.split(":", 1)[1].strip() if ":" in folded else folded
    body = re.sub(r"^جدول\s*", "", body).strip()
    if not body:
        return []
    phrases = [part.strip() for part in body.split("/") if part.strip()]
    if not phrases:
        return []
    phrase_keys = [key_of(phrase) for phrase in phrases]
    phrase_join = "".join(phrase_keys)
    phrase_tokens = set(tokens_of(body))
    phrase_numeric = sorted(token for token in phrase_tokens if token.isdigit())
    matches: List[Dict[str, Any]] = []
    for table in tables:
        header_join_key = table["header_join_key"]
        if not header_join_key:
            continue
        if header_join_key == phrase_join or header_join_key.startswith(phrase_join):
            matches.append(
                {
                    "table_index": table["index"],
                    "line": table["start_line"],
                    "heading": table["heading"],
                    "headers": table["headers"],
                    "match_kind": "header_list_exact",
                }
            )
            continue
        # Tolerate a minor lexical alias (e.g. missing "دروس" in a group
        # label) only when the token set is a subset/superset and numeric
        # tokens agree; this avoids matching "ریاضیات مهندسی" to "احتمال
        # مهندسی" or "مدارهای الکتریکی 1" to "... 2".
        header_tokens = table["header_tokens"]
        header_numeric = sorted(
            token for token in header_tokens if token.isdigit()
        )
        if phrase_numeric != header_numeric:
            continue
        is_subset = phrase_tokens <= header_tokens or header_tokens <= phrase_tokens
        if not is_subset or not phrase_tokens or not header_tokens:
            continue
        # Require meaningful length similarity so a tiny subset cannot match.
        if min(len(phrase_join), len(header_join_key)) < 0.75 * max(
            len(phrase_join), len(header_join_key)
        ):
            continue
        matches.append(
            {
                "table_index": table["index"],
                "line": table["start_line"],
                "heading": table["heading"],
                "headers": table["headers"],
                "match_kind": "header_list_alias",
            }
        )
    return matches


def _cell_matches_segment(
    segment: str, seg_key: str, cell: Dict[str, Any]
) -> Optional[str]:
    """Return a match kind when a gold segment names a table cell entity.

    Generic substring matching is deliberately avoided: a parent label such
    as ``دروس پایه`` must not match the summary cell
    ``جمع واحدهای دروس پایه``.  Prefix matching is allowed for cells like
    ``الکترونیک ۳ (۳)`` vs ``الکترونیک ۳`` and inside packed multi-course
    cells (``<br>`` separated ``نام درس`` entries) only.
    """
    if not seg_key or not cell.get("key"):
        return None
    cell_key = cell["key"]
    if seg_key == cell_key:
        return "cell_exact"
    if len(seg_key) >= 3 and cell_key.startswith(seg_key):
        return "cell_prefix"
    if cell.get("is_packed"):
        if any(
            key_of(part) == seg_key or key_of(part).startswith(seg_key)
            for part in cell.get("parts") or []
        ):
            return "packed_entry"
        if any(seg_key in key_of(part) for part in cell.get("parts") or []):
            return "packed_entry_inside"
    return None


def _segment_matches(gold_segment: str, path_segment: str) -> bool:
    gold_key = key_of(gold_segment)
    path_key = key_of(path_segment)
    if not gold_key or not path_key:
        return False
    if gold_key == path_key:
        return True
    # Path segments may append a title to the gold parent (e.g. gold
    # "ماده ۳" inside path "ماده ۳: منبع مالی ..."), but a shorter path
    # segment must not count as covering a richer gold label.
    if len(gold_key) >= 4 and path_key.startswith(gold_key):
        return True
    return False


def canonical_path_covers(gold_node: str, path: str) -> bool:
    """Segment-wise canonical coverage (ordered subsequence of path segments).

    Unlike the strict substring metric, this tolerates punctuation/digit
    variants and article-title text appended to a parent segment (e.g. gold
    ``ماده ۳`` inside path ``ماده ۳: منبع مالی ...``), while still requiring
    every gold segment to occur in order.
    """
    gold_segments = split_segments(gold_node)
    path_segments = split_segments(path)
    if not gold_segments or not path_segments:
        return False
    cursor = 0
    for gold in gold_segments:
        found = False
        for index in range(cursor, len(path_segments)):
            if _segment_matches(gold, path_segments[index]):
                cursor = index + 1
                found = True
                break
        if not found:
            return False
    return True


def _summary_cell_match(segment: str, cell: Dict[str, Any]) -> Optional[str]:
    if not cell.get("is_summary"):
        return None
    folded_cell = cell.get("folded") or ""
    seg_key = key_of(segment)
    if not seg_key:
        return None
    label_part = folded_cell.split(":", 1)[0]
    label_key = key_of(label_part)
    if label_key.startswith(seg_key):
        return "summary_prefix"
    seg_tokens = set(tokens_of(segment))
    label_tokens = set(tokens_of(label_part))
    if seg_tokens and seg_tokens <= label_tokens:
        return "summary_group_alias"
    return None


def analyze_reference(
    record: Dict[str, Any],
    rel: Dict[str, Any],
    doc_id: str,
    structure: DocStructure,
    retrieval_item: Optional[Dict[str, Any]],
    e2e_item: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    node = str(rel.get("node") or "")
    segments = split_segments(node)
    seg_keys = [key_of(segment) for segment in segments]
    evidence: List[Dict[str, Any]] = []
    match_categories: set[str] = set()
    matched_segments: List[str] = []
    unmatched_segments: List[str] = []
    fuzzy_aliases: List[Dict[str, Any]] = []

    tables = structure.tables
    table_row_matches: List[Dict[str, Any]] = []
    table_cell_matches: List[Dict[str, Any]] = []
    table_header_matches: List[Dict[str, Any]] = []
    summary_matches: List[Dict[str, Any]] = []
    source_line_matches: List[Dict[str, Any]] = []
    heading_matches: List[Dict[str, Any]] = []
    article_matches: List[Dict[str, Any]] = []
    outline_matches: List[Dict[str, Any]] = []
    clause_matches: List[Dict[str, Any]] = []
    chunk_text_matches: List[Dict[str, Any]] = []
    prematched_segments: set[str] = set()

    # --- synthetic table-header node (e.g. "جدول: ... / ...") -----------
    for segment in segments:
        header_hits = _match_table_header_list(segment, tables)
        if header_hits:
            table_header_matches.extend(header_hits)
            prematched_segments.add(segment)
            match_categories.add("table_header")
            evidence.append(
                {
                    "type": "table_header_list",
                    "segment": segment,
                    "matches": header_hits[:4],
                }
            )

    # A header-list node is often qualified by a parent segment that names
    # the table's section heading (e.g. "دروس پایه > جدول: ...").  Use that
    # parent to disambiguate tables that share identical column headers.
    if table_header_matches and len(segments) > 1:
        parent_segments = [
            segment
            for segment in segments
            if not fold_text(segment).startswith("جدول")
        ]
        if parent_segments:
            filtered_headers = []
            for hit in table_header_matches:
                table = next(
                    item for item in tables if item["index"] == hit["table_index"]
                )
                heading_key = key_of(table["heading"])
                if not heading_key:
                    continue
                for parent in parent_segments:
                    parent_key = key_of(parent)
                    if not parent_key:
                        continue
                    if (
                        heading_key.startswith(parent_key)
                        or parent_key in heading_key
                        or _contains_match(parent_key, heading_key, 4)
                    ):
                        filtered_headers.append(hit)
                        break
            if filtered_headers:
                table_header_matches = filtered_headers

    # --- row-level table matches: all segments in one row ----------------
    if len(segments) >= 2 and not table_header_matches:
        seg_key_pairs = [(segment, key_of(segment)) for segment in segments]
        for table in tables:
            rows_by_index = {row["row_index"]: row for row in table["rows"]}
            cells_by_row: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
            for cell in table["cells"]:
                if not cell["is_summary"]:
                    cells_by_row[cell["row_index"]].append(cell)
            for row_index, row_cells in cells_by_row.items():
                row = rows_by_index.get(row_index)
                if row is None or row.get("is_subheader"):
                    continue
                row_hit = []
                used_cols: set[int] = set()
                for segment, seg_key in seg_key_pairs:
                    matched_cell = None
                    match_kind = None
                    for cell in row_cells:
                        if cell["col_index"] in used_cols:
                            continue
                        kind = _cell_matches_segment(segment, seg_key, cell)
                        if kind:
                            matched_cell = cell
                            match_kind = kind
                            break
                    if matched_cell is not None:
                        used_cols.add(matched_cell["col_index"])
                        row_hit.append(
                            {
                                "segment": segment,
                                "col_index": matched_cell["col_index"],
                                "header": matched_cell["header"],
                                "cell": matched_cell["text"],
                                "match_kind": match_kind,
                            }
                        )
                if len(row_hit) == len(seg_key_pairs) and len(row_hit) >= 2:
                    for item in row_hit:
                        prematched_segments.add(item["segment"])
                    table_row_matches.append(
                        {
                            "table_index": table["index"],
                            "table_heading": table["heading"],
                            "line": table["start_line"],
                            "row_index": row["row_index"],
                            "chunk_id": row["chunk_id"],
                            "cells": row["cells"],
                            "matched_cells": row_hit,
                        }
                    )

    # --- summary rows ("جمع واحدها > group") ----------------------------
    if len(segments) >= 2:
        summary_parent = segments[0]
        summary_child = segments[-1]
        if "جمع" in fold_text(summary_parent) or "جمع واحد" in fold_text(summary_parent):
            for table in tables:
                rows_by_index = {row["row_index"]: row for row in table["rows"]}
                for cell in table["cells"]:
                    if not cell["is_summary"]:
                        continue
                    child_kind = _summary_cell_match(summary_child, cell)
                    parent_key = key_of(summary_parent)
                    label_part = (cell.get("folded") or "").split(":", 1)[0]
                    if not child_kind or parent_key not in key_of(label_part):
                        continue
                    row = rows_by_index.get(cell["row_index"])
                    if row is None:
                        continue
                    label_display = display_clean(cell["text"]).split(":", 1)[0]
                    group_label = re.sub(
                        r"^جمع\s+واحد(?:های|ها)?\s*", "", label_display
                    ).strip()
                    prematched_segments.add(summary_parent)
                    prematched_segments.add(summary_child)
                    summary_matches.append(
                        {
                            "table_index": table["index"],
                            "table_heading": table["heading"],
                            "row_index": cell["row_index"],
                            "line": cell["line"],
                            "chunk_id": row["chunk_id"],
                            "cell": cell["text"],
                            "column_header": cell["header"],
                            "group_label": group_label or str(summary_child),
                            "parent_segment": summary_parent,
                            "child_segment": summary_child,
                            "match_kind": child_kind,
                        }
                    )
                    break
                if summary_matches:
                    break

    # --- individual segment matches --------------------------------------
    for segment in segments:
        seg_key = key_of(segment)
        seg_matched = False

        # headings (markdown)
        for heading in structure.headings:
            if not seg_key:
                continue
            exact = seg_key == heading["key"]
            contains = _contains_match(seg_key, heading["key"], min_len=5)
            if exact or contains:
                heading_matches.append(
                    {
                        **heading,
                        "segment": segment,
                        "match_kind": "exact" if exact else "contains",
                    }
                )
                seg_matched = True
                evidence.append(
                    {
                        "type": "markdown_heading",
                        "segment": segment,
                        "line": heading["line"],
                        "text": heading["text"],
                        "match_kind": "exact" if exact else "contains",
                    }
                )

        # outline / sections metadata
        for item in structure.outline + structure.sections:
            if not seg_key or not item["key"]:
                continue
            if seg_key == item["key"] or _contains_match(
                seg_key, item["key"], min_len=5
            ):
                outline_matches.append({**item, "segment": segment})
                match_categories.add("outline_or_section")
                seg_matched = True
                evidence.append(
                    {
                        "type": "outline_or_section",
                        "segment": segment,
                        "text": item["title"],
                    }
                )

        # article metadata (number + title)
        article_no = parse_article_no(segment)
        if article_no is not None:
            title_from_seg = article_title_from_segment(segment)
            article_meta = structure.articles.get(article_no)
            title_meta = article_meta["title"] if article_meta else ""
            title_match = False
            if title_from_seg:
                seg_title_key = key_of(title_from_seg)
                if seg_title_key and (title_meta or article_meta):
                    if title_meta:
                        title_match = (
                            seg_title_key == key_of(title_meta)
                            or _contains_match(seg_title_key, key_of(title_meta), 4)
                        )
                    # A heading line like "ماده ۴. غیبت کلاسی" can also match.
                    if not title_match:
                        for heading in structure.headings:
                            if (
                                article_no is not None
                                and f"ماده{article_no}" in heading["key"]
                                and seg_title_key
                                and title_meta == ""
                            ):
                                title_match = True
                                break
            article_exists = article_meta is not None or any(
                f"ماده{article_no}" in item["key"] for item in structure.headings
            )
            if article_exists:
                article_matches.append(
                    {
                        "segment": segment,
                        "article_no": article_no,
                        "article_exists": True,
                        "article_title_metadata": title_meta,
                        "title_from_segment": title_from_seg,
                        "title_match": title_match,
                    }
                )
                match_categories.add("article_metadata")
                seg_matched = True
                evidence.append(
                    {
                        "type": "article_metadata",
                        "segment": segment,
                        "article_no": article_no,
                        "title_metadata": title_meta,
                        "title_from_segment": title_from_seg,
                        "title_match": title_match,
                    }
                )

        # clause labels (e.g. ۸.۱ / ۲.۶ / ۱-۹)
        clause = parse_clause_label(segment)
        if clause is not None:
            first, second, sep = clause
            patterns = [
                re.compile(
                    rf"(?<![0-9]){first}\s*{re.escape(sep)}?\s*{second}(?![0-9])"
                ),
                re.compile(
                    rf"(?<![0-9]){second}\s*{re.escape(sep)}?\s*{first}(?![0-9])"
                ),
            ]
            folded_lines = [fold_text(line) for line in structure.md_lines]
            hit_lines = []
            for idx, line in enumerate(folded_lines, start=1):
                if any(pattern.search(line) for pattern in patterns):
                    hit_lines.append(idx)
            hit_chunks = []
            for chunk in structure.chunks:
                folded_chunk = fold_text(chunk.get("text") or "")
                if any(pattern.search(folded_chunk) for pattern in patterns):
                    hit_chunks.append(
                        {
                            "chunk_id": chunk["chunk_id"],
                            "chunk_kind": chunk.get("chunk_kind"),
                            "article_no": chunk.get("article_no"),
                        }
                    )
            clause_matches.append(
                {
                    "segment": segment,
                    "first": first,
                    "second": second,
                    "separator": sep,
                    "source_lines": hit_lines[:10],
                    "chunks": hit_chunks[:10],
                }
            )
            if hit_lines or hit_chunks:
                seg_matched = True
                match_categories.add("clause_label")
                evidence.append(
                    {
                        "type": "clause_label",
                        "segment": segment,
                        "source_lines": hit_lines[:5],
                        "chunk_ids": [item["chunk_id"] for item in hit_chunks[:5]],
                    }
                )

        # notes (تبصره N)
        note_no = parse_note_no(segment)
        if note_no is not None:
            note_chunks = [
                chunk
                for chunk in structure.chunks
                if chunk.get("chunk_kind") == "note"
                and (
                    to_int_or_zero(chunk.get("note_no")) == note_no
                    if note_no >= 0
                    else True
                )
            ]
            article_from_context = next(
                (
                    parse_article_no(part)
                    for part in segments
                    if parse_article_no(part) is not None
                ),
                None,
            )
            if article_from_context is not None:
                note_chunks = [
                    chunk
                    for chunk in note_chunks
                    if to_int_or_zero(chunk.get("article_no")) == article_from_context
                ]
            if note_chunks:
                seg_matched = True
                match_categories.add("note_metadata")
                evidence.append(
                    {
                        "type": "note_metadata",
                        "segment": segment,
                        "note_no": note_no,
                        "chunk_ids": [c["chunk_id"] for c in note_chunks[:8]],
                    }
                )

        # table cells (single segment)
        if not table_row_matches and not summary_matches:
            for table in tables:
                for cell in table["cells"]:
                    if cell.get("is_summary"):
                        continue
                    kind = _cell_matches_segment(segment, seg_key, cell)
                    if kind:
                        table_cell_matches.append(
                            {
                                "table_index": table["index"],
                                "table_heading": table["heading"],
                                "line": cell["line"],
                                "row_index": cell["row_index"],
                                "col_index": cell["col_index"],
                                "column_header": cell["header"],
                                "sub_header": cell.get("sub_header") or "",
                                "cell": cell["text"],
                                "segment": segment,
                                "match_kind": kind,
                                "chunk_id": f"{structure.doc_id}:tbl{table['index']}:r{cell['row_index']}",
                            }
                        )
                        seg_matched = True

        # source line labels / text
        best_fuzzy = None
        for line in structure.line_records:
            line_key = line["key"]
            if not seg_key or not line_key:
                continue
            line_exact = seg_key == line_key
            line_prefix = line_key.startswith(seg_key) and len(seg_key) >= 4
            line_inside = seg_key in line_key and len(seg_key) >= 6
            if line_exact or line_prefix or line_inside:
                source_line_matches.append(
                    {
                        "line": line["line"],
                        "text": line["text"][:240],
                        "is_heading": line["is_heading"],
                        "list_label": line["list_label"],
                        "bold_labels": line["bold_labels"][:3],
                        "match_kind": "exact"
                        if line_exact
                        else "prefix"
                        if line_prefix
                        else "inside",
                        "segment": segment,
                    }
                )
                seg_matched = True
                if line["is_heading"]:
                    continue
            score = _token_overlap_score(segment, line["text"])
            if score >= 0.50 and (best_fuzzy is None or score > best_fuzzy[0]):
                best_fuzzy = (score, line)
        if best_fuzzy is not None:
            score, line = best_fuzzy
            fuzzy_aliases.append(
                {
                    "segment": segment,
                    "score": score,
                    "kind": "source_line",
                    "line": line["line"],
                    "text": line["text"][:240],
                }
            )

        # chunk text matches
        best_chunk_fuzzy = None
        for chunk in structure.chunks:
            chunk_key = key_of(chunk.get("text") or "")
            chunk_text = chunk.get("text") or ""
            if not chunk_key or not seg_key:
                continue
            if seg_key in chunk_key and len(seg_key) >= 4:
                chunk_text_matches.append(
                    {
                        "chunk_id": chunk["chunk_id"],
                        "chunk_kind": chunk.get("chunk_kind"),
                        "source": chunk.get("source"),
                        "segment": segment,
                    }
                )
                seg_matched = True
            score = _token_overlap_score(segment, chunk_text)
            if score >= 0.30 and (
                best_chunk_fuzzy is None or score > best_chunk_fuzzy[0]
            ):
                shared = set(tokens_of(segment)) & set(tokens_of(chunk_text))
                shared_significant = {
                    token
                    for token in shared
                    if len(token) > 1 or token.isdigit()
                }
                if len(shared_significant) >= 2:
                    best_chunk_fuzzy = (score, chunk, sorted(shared_significant))
        if best_chunk_fuzzy is not None and not seg_matched:
            score, chunk, shared = best_chunk_fuzzy
            fuzzy_aliases.append(
                {
                    "segment": segment,
                    "score": score,
                    "kind": "chunk_text",
                    "chunk_id": chunk["chunk_id"],
                    "chunk_kind": chunk.get("chunk_kind"),
                    "shared_tokens": shared,
                    "text": str(chunk.get("text") or "")[:200],
                }
            )

        if not seg_matched:
            # Document-level token fallback: some annotation labels are
            # composed from words spread over several steps (e.g. process
            # guides).  Record the shared distinctive tokens for review.
            doc_tokens: set[str] = set()
            for line in structure.line_records:
                doc_tokens.update(tokens_of(line["text"]))
            for chunk in structure.chunks:
                doc_tokens.update(tokens_of(chunk.get("text") or ""))
            seg_tokens = {
                token
                for token in tokens_of(segment)
                if len(token) > 1 or token.isdigit()
            }
            shared_doc = sorted(
                token
                for token in (seg_tokens & doc_tokens)
                if len(token) > 1 or token.isdigit()
            )
            if len(shared_doc) >= 2:
                candidate_chunks = [
                    {
                        "chunk_id": chunk["chunk_id"],
                        "shared": sorted(
                            set(tokens_of(chunk.get("text") or ""))
                            & set(shared_doc)
                        ),
                    }
                    for chunk in structure.chunks
                    if set(tokens_of(chunk.get("text") or "")) & set(shared_doc)
                ]
                candidate_chunks.sort(
                    key=lambda item: (-len(item["shared"]), item["chunk_id"])
                )
                fuzzy_aliases.append(
                    {
                        "segment": segment,
                        "score": round(len(shared_doc) / len(seg_tokens), 3)
                        if seg_tokens
                        else 0.0,
                        "kind": "doc_text",
                        "shared_tokens": shared_doc,
                        "candidate_chunks": candidate_chunks[:5],
                    }
                )

        if seg_matched or segment in prematched_segments:
            if segment not in matched_segments:
                matched_segments.append(segment)
        else:
            if segment not in unmatched_segments:
                unmatched_segments.append(segment)

    # Keep segment order deterministic and ensure prematched segments count.
    for segment in prematched_segments:
        if segment not in matched_segments:
            matched_segments.append(segment)
    matched_segments = [
        segment for segment in segments if segment in matched_segments
    ]
    unmatched_segments = [
        segment for segment in segments if segment in unmatched_segments
    ]

    if table_row_matches:
        match_categories.add("table_row")
        evidence.append(
            {
                "type": "table_row_same_row",
                "matches": table_row_matches[:3],
            }
        )
    if summary_matches:
        match_categories.add("table_summary")
        evidence.append(
            {
                "type": "table_summary",
                "matches": summary_matches[:3],
            }
        )
    if table_cell_matches:
        match_categories.add("table_cell")
        evidence.append(
            {
                "type": "table_cell",
                "matches": [
                    {
                        "segment": item["segment"],
                        "table_index": item["table_index"],
                        "line": item["line"],
                        "row_index": item["row_index"],
                        "column_header": item["column_header"],
                        "cell": item["cell"],
                        "match_kind": item["match_kind"],
                    }
                    for item in table_cell_matches[:5]
                ],
            }
        )
    if source_line_matches:
        structural_lines = [
            item
            for item in source_line_matches
            if item["is_heading"] or item["list_label"] or item["bold_labels"]
        ]
        if structural_lines:
            match_categories.add("source_label")
        else:
            match_categories.add("source_text_only")
        evidence.append(
            {
                "type": "source_lines",
                "matches": source_line_matches[:5],
            }
        )
    if chunk_text_matches:
        match_categories.add("chunk_text")
        evidence.append(
            {
                "type": "chunk_text",
                "chunk_ids": sorted(
                    {item["chunk_id"] for item in chunk_text_matches}
                )[:10],
            }
        )

    # --- primary alignment class -----------------------------------------
    if summary_matches:
        primary = "table_summary"
    elif table_row_matches:
        primary = "table_row_or_cell"
    elif table_cell_matches:
        primary = "table_row_or_cell"
    elif table_header_matches:
        primary = "table_header"
    elif article_matches:
        primary = "article_structure"
    elif heading_matches or outline_matches:
        primary = "heading_or_outline"
    elif source_line_matches and any(
        item["is_heading"] or item["list_label"] or item["bold_labels"]
        for item in source_line_matches
    ):
        primary = "source_list_or_bold_label"
    elif source_line_matches or chunk_text_matches:
        primary = "source_text_only"
    elif fuzzy_aliases:
        primary = "derived_alias_only"
    else:
        primary = "not_found"

    if article_matches and any(
        item.get("title_from_segment") and not item.get("title_match")
        for item in article_matches
    ):
        # Article number exists but the title in the gold label did not
        # match metadata/source heading; keep evidence transparent.
        evidence.append(
            {
                "type": "article_title_mismatch",
                "details": article_matches,
            }
        )

    # --- target chunks ----------------------------------------------------
    target_chunk_ids: List[str] = []
    target_reasons: List[str] = []

    def add_target(chunk_id: str, reason: str) -> None:
        if chunk_id and chunk_id not in target_chunk_ids:
            target_chunk_ids.append(chunk_id)
            target_reasons.append(reason)

    table_row_chunk_ids = [
        item["chunk_id"]
        for item in table_row_matches
        if item["chunk_id"] in structure.chunk_by_id
    ]
    for chunk_id in table_row_chunk_ids:
        add_target(chunk_id, "table_row_match")
    for item in summary_matches:
        if item["chunk_id"] in structure.chunk_by_id:
            add_target(item["chunk_id"], "table_summary_match")
    if not table_row_chunk_ids and not summary_matches and table_cell_matches:
        for item in table_cell_matches:
            if item["chunk_id"] in structure.chunk_by_id:
                add_target(item["chunk_id"], "table_cell_match")
    if (
        not table_row_chunk_ids
        and not summary_matches
        and not table_cell_matches
        and table_header_matches
    ):
        table_indexes = {item["table_index"] for item in table_header_matches}
        for chunk in structure.chunks:
            if chunk.get("source") != "table_row":
                continue
            chunk_id = chunk["chunk_id"]
            match = re.search(r":tbl(\d+):", chunk_id)
            if match and int(match.group(1)) in table_indexes:
                add_target(chunk_id, "table_header_match")
    if not target_chunk_ids:
        # Article/note metadata targets.
        context_article = None
        context_note = None
        for segment in segments:
            no = parse_article_no(segment)
            if no is not None:
                context_article = no
            note = parse_note_no(segment)
            if note is not None:
                context_note = note
        if context_article is not None:
            candidates = [
                chunk
                for chunk in structure.chunks
                if to_int_or_zero(chunk.get("article_no")) == context_article
            ]
            if context_note is not None:
                narrowed = [
                    chunk
                    for chunk in candidates
                    if int(chunk.get("note_no") or 0) == context_note
                ]
                if narrowed:
                    candidates = narrowed
            article_kind = [
                chunk
                for chunk in candidates
                if chunk.get("chunk_kind") in ("article", "note", "amendment")
            ]
            for chunk in (article_kind or candidates)[:20]:
                add_target(chunk["chunk_id"], "article_metadata_match")
        # Clause label chunk hits.
        for clause in clause_matches:
            for chunk in clause["chunks"][:10]:
                add_target(chunk["chunk_id"], "clause_label_match")
        # Text-label / amendment chunks.
        if not target_chunk_ids:
            for chunk in structure.chunks:
                chunk_key = key_of(chunk.get("text") or "")
                if any(
                    len(seg_key or "") >= 4 and seg_key in chunk_key
                    for seg_key in seg_keys
                ):
                    add_target(chunk["chunk_id"], "chunk_text_match")
    if not target_chunk_ids and chunk_text_matches:
        for item in chunk_text_matches[:20]:
            add_target(item["chunk_id"], "chunk_text_match")

    # Base chunks for the same table entity (e.g. 3_text course chunks) are
    # also useful to surface: they often contain the entity text.
    if table_row_chunk_ids or table_cell_matches or summary_matches:
        entity_candidates = [segments[-1]]
        if summary_matches:
            entity_candidates = [
                summary_matches[0].get("group_label") or segments[-1]
            ]
        for entity in entity_candidates:
            entity_key = key_of(entity)
            if len(entity_key) < 4:
                continue
            for chunk in structure.chunks:
                if chunk.get("source") != "base":
                    continue
                if entity_key in key_of(chunk.get("text") or ""):
                    add_target(chunk["chunk_id"], "base_chunk_contains_entity")

    # --- current metadata coverage ---------------------------------------
    needle = eval_norm(node)[:60]
    node_key = key_of(node)
    target_chunks = [
        structure.chunk_by_id[cid]
        for cid in target_chunk_ids
        if cid in structure.chunk_by_id
    ]
    target_strict_paths = [
        chunk["chunk_id"]
        for chunk in target_chunks
        if needle and needle in eval_norm(chunk.get("engine_path") or "")
    ]
    target_canonical_paths = [
        chunk["chunk_id"]
        for chunk in target_chunks
        if canonical_path_covers(node, chunk.get("engine_path") or "")
    ]
    doc_strict_paths = [
        chunk["chunk_id"]
        for chunk in structure.chunks
        if needle and needle in eval_norm(chunk.get("engine_path") or "")
    ]
    doc_canonical_paths = [
        chunk["chunk_id"]
        for chunk in structure.chunks
        if canonical_path_covers(node, chunk.get("engine_path") or "")
    ]

    # --- suggested hierarchy path ----------------------------------------
    suggested_parts: List[Dict[str, str]] = [
        {"kind": "doc_title", "text": structure.title, "source": "manifest"}
    ]
    notes: List[str] = []
    if summary_matches:
        best = summary_matches[0]
        suggested_parts.append(
            {
                "kind": "table_summary_label",
                "text": best["parent_segment"],
                "source": "summary_row_label",
            }
        )
        suggested_parts.append(
            {
                "kind": "table_summary_group",
                "text": best["group_label"],
                "source": "summary_cell_label",
            }
        )
    elif table_row_matches:
        best = table_row_matches[0]
        table = next(
            item for item in tables if item["index"] == best["table_index"]
        )
        if table["heading"] and key_of(table["heading"]) != key_of(structure.title):
            suggested_parts.append(
                {"kind": "table_heading", "text": table["heading"], "source": "markdown_heading"}
            )
        for matched_cell in sorted(
            best["matched_cells"], key=lambda item: item["col_index"]
        ):
            suggested_parts.append(
                {
                    "kind": "table_row_cell",
                    "text": matched_cell["segment"],
                    "source": (
                        f"table_cell[{matched_cell['header'] or matched_cell['col_index']}]"
                    ),
                }
            )
    elif table_cell_matches:
        best = table_cell_matches[0]
        table = next(
            item for item in tables if item["index"] == best["table_index"]
        )
        heading_is_title = key_of(table["heading"]) == key_of(structure.title)
        if table["heading"] and not heading_is_title:
            suggested_parts.append(
                {"kind": "table_heading", "text": table["heading"], "source": "markdown_heading"}
            )
        elif table["heading"] and heading_is_title:
            notes.append(
                "table has no distinct markdown heading; a derived table label "
                "or alias is needed to match a table-level parent segment"
            )
        if best["column_header"]:
            suggested_parts.append(
                {
                    "kind": "table_column_group",
                    "text": best["column_header"],
                    "source": "table_header_cell",
                }
            )

        suggested_parts.append(
            {
                "kind": "table_entity",
                "text": best["segment"],
                "source": "table_cell",
                "cell": best["cell"],
            }
        )
    elif table_header_matches:
        best = table_header_matches[0]
        table = next(
            item for item in tables if item["index"] == best["table_index"]
        )
        if table["heading"] and key_of(table["heading"]) != key_of(structure.title):
            suggested_parts.append(
                {"kind": "table_heading", "text": table["heading"], "source": "markdown_heading"}
            )
        # A header-list node maps to the synthetic table title segment.
        header_label = "جدول: " + " / ".join(
            header for header in table["headers"] if header
        )
        suggested_parts.append(
            {
                "kind": "table_header_list",
                "text": header_label,
                "source": "table_header_row",
            }
        )
    else:
        article_match = article_matches[0] if article_matches else None
        if article_match:
            article_no = article_match["article_no"]
            article_meta = structure.articles.get(article_no) or {}
            title_meta = article_meta.get("title") or article_match.get(
                "title_from_segment"
            )
            if title_meta:
                suggested_parts.append(
                    {
                        "kind": "article",
                        "text": f"ماده {fa_int(article_no)}: {title_meta}",
                        "source": "article_metadata"
                        if article_meta.get("title")
                        else "gold_article_segment",
                    }
                )
            else:
                suggested_parts.append(
                    {
                        "kind": "article",
                        "text": f"ماده {fa_int(article_no)}",
                        "source": "article_metadata",
                    }
                )
            for segment in segments:
                if parse_article_no(segment) is not None:
                    continue
                suggested_parts.append(
                    {
                        "kind": "child_segment",
                        "text": segment,
                        "source": "gold_child"
                        if any(segment in item.get("segment", "") for item in evidence)
                        or parse_note_no(segment) is not None
                        or parse_clause_label(segment) is not None
                        else "unverified_child",
                    }
                )
        else:
            heading_from_gold: Optional[Dict[str, Any]] = None
            for segment in segments:
                seg_key = key_of(segment)
                match = next(
                    (
                        item
                        for item in structure.headings
                        if seg_key
                        and (
                            seg_key == item["key"]
                            or _contains_match(seg_key, item["key"], 5)
                        )
                    ),
                    None,
                )
                if match:
                    suggested_parts.append(
                        {
                            "kind": "heading",
                            "text": match["text"],
                            "source": f"markdown_heading_line_{match['line']}",
                        }
                    )
                    heading_from_gold = match
                    continue
                # numbered/bold source label match
                line_match = next(
                    (
                        item
                        for item in source_line_matches
                        if item["segment"] == segment
                    ),
                    None,
                )
                if line_match and (
                    line_match["list_label"] or line_match["bold_labels"]
                ):
                    # Nearest markdown heading before the line gives a parent.
                    parent_heading = next(
                        (
                            h
                            for h in sorted(
                                structure.headings,
                                key=lambda item: item["line"],
                                reverse=True,
                            )
                            if h["line"] < line_match["line"]
                        ),
                        None,
                    )
                    if (
                        parent_heading
                        and not any(
                            key_of(part["text"]) == parent_heading["key"]
                            for part in suggested_parts
                        )
                    ):
                        suggested_parts.append(
                            {
                                "kind": "section_heading",
                                "text": parent_heading["text"],
                                "source": f"markdown_heading_line_{parent_heading['line']}",
                            }
                        )
                    suggested_parts.append(
                        {
                            "kind": "source_label",
                            "text": segment,
                            "source": f"source_line_{line_match['line']}",
                        }
                    )
                    continue
                if segment in unmatched_segments:
                    notes.append(f"unmatched segment: {segment}")
                else:
                    suggested_parts.append(
                        {
                            "kind": "segment",
                            "text": segment,
                            "source": "structural_match",
                        }
                    )

    suggested_path = " > ".join(
        part["text"] for part in suggested_parts if part["text"]
    )
    suggestion_strict = bool(
        needle and suggested_path and needle in eval_norm(suggested_path)
    )
    suggestion_canonical = bool(
        suggested_path and canonical_path_covers(node, suggested_path)
    )

    # --- baseline retrieval outcome (stored top-5 paths) ------------------
    top_outcome = "no_item"
    retrieved_target_in_top5: List[str] = []
    top_paths: List[Dict[str, Any]] = []
    if retrieval_item:
        top = retrieval_item.get("top") or []
        top_paths = [
            {
                "doc_id": item.get("doc_id"),
                "node_path": item.get("node_path"),
                "score": item.get("score"),
            }
            for item in top[:5]
        ]
        ref_top_hit = any(
            needle and needle in eval_norm(item.get("node_path") or "")
            for item in top_paths
        )
        gold_docs = {doc_id}
        mapped_chunk_ids: set[str] = set()
        for source in top_paths:
            if source.get("doc_id") in gold_docs:
                for chunk in structure.chunks_by_path.get(
                    str(source.get("node_path") or ""), []
                ):
                    mapped_chunk_ids.add(chunk["chunk_id"])
        retrieved_target_in_top5 = sorted(mapped_chunk_ids & set(target_chunk_ids))
        if ref_top_hit:
            top_outcome = "node_hit"
        elif retrieved_target_in_top5:
            top_outcome = "path_only_miss"
        elif any(source.get("doc_id") in gold_docs for source in top_paths):
            top_outcome = "wrong_node_same_doc"
        else:
            top_outcome = "gold_doc_absent_top5"

    # --- end-to-end cited sources ----------------------------------------
    e2e_info: Dict[str, Any] = {}
    if e2e_item:
        cited_sources = e2e_item.get("sources") or []
        cited_chunks = [str(item.get("chunk_id") or "") for item in cited_sources]
        cited_paths = [str(item.get("node_path") or "") for item in cited_sources]
        cited_ref_hit = any(
            needle and needle in eval_norm(path) for path in cited_paths
        )
        cited_target = sorted(set(cited_chunks) & set(target_chunk_ids))
        retrieval = e2e_item.get("retrieval") or {}
        e2e_info = {
            "policy_decision": e2e_item.get("policy_decision"),
            "cited_doc_hit": retrieval.get("doc_hit"),
            "cited_node_hit": retrieval.get("node_hit"),
            "cited_chunk_ids": cited_chunks,
            "cited_ref_node_hit": cited_ref_hit,
            "cited_target_chunk_ids": cited_target,
            "cited_path_only_miss": bool(cited_target and not cited_ref_hit),
        }

    return {
        "id": record.get("id"),
        "question": record.get("question"),
        "category": record.get("category"),
        "table_based": bool(record.get("table_based")),
        "eval_doc": rel.get("doc"),
        "doc_id": doc_id,
        "doc_title": structure.title,
        "gold_node": node,
        "gold_segments": segments,
        "alignment": {
            "primary": primary,
            "match_categories": sorted(match_categories),
            "matched_segments": matched_segments,
            "unmatched_segments": unmatched_segments,
            "evidence": evidence,
            "fuzzy_aliases": fuzzy_aliases[:3],
            "notes": notes,
        },
        "current_metadata": {
            "target_chunk_ids": target_chunk_ids[:80],
            "target_chunk_total": len(target_chunk_ids),
            "target_reasons": target_reasons[:80],
            "target_chunk_exists": bool(target_chunk_ids),
            "target_strict_path_chunk_ids": target_strict_paths[:20],
            "target_canonical_path_chunk_ids": target_canonical_paths[:20],
            "target_strict_path_covered": bool(target_strict_paths),
            "target_canonical_path_covered": bool(target_canonical_paths),
            "doc_strict_path_chunk_ids": doc_strict_paths[:20],
            "doc_canonical_path_chunk_ids": doc_canonical_paths[:20],
            "suggested_path_parts": suggested_parts,
            "suggested_hierarchy_path": suggested_path,
            "suggestion_strict_contains_gold": suggestion_strict,
            "suggestion_canonical_contains_gold": suggestion_canonical,
        },
        "baseline_retrieval": {
            "stored_doc_hit_topk": bool(retrieval_item.get("doc_hit"))
            if retrieval_item
            else None,
            "stored_node_hit_topk": retrieval_item.get("node_hit")
            if retrieval_item
            else None,
            "top5_outcome": top_outcome,
            "retrieved_target_chunk_ids_top5": retrieved_target_in_top5[:20],
            "top5_paths": top_paths,
        },
        "baseline_e2e": e2e_info,
    }


def _summarise(
    records: List[Dict[str, Any]],
    questions: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    refs = [ref for record in records for ref in record["refs"]]
    ref_primary = Counter(ref["alignment"]["primary"] for ref in refs)
    ref_categories = Counter(
        category
        for ref in refs
        for category in ref["alignment"]["match_categories"]
    )
    ref_target_exists = sum(
        1 for ref in refs if ref["current_metadata"]["target_chunk_exists"]
    )
    ref_strict_covered = sum(
        1 for ref in refs if ref["current_metadata"]["target_strict_path_covered"]
    )
    ref_canonical_covered = sum(
        1
        for ref in refs
        if ref["current_metadata"]["target_canonical_path_covered"]
    )
    ref_doc_any_strict = sum(
        1 for ref in refs if ref["current_metadata"]["doc_strict_path_chunk_ids"]
    )
    ref_doc_any_canonical = sum(
        1 for ref in refs if ref["current_metadata"]["doc_canonical_path_chunk_ids"]
    )
    ref_suggestion_strict = sum(
        1
        for ref in refs
        if ref["current_metadata"]["suggestion_strict_contains_gold"]
    )
    ref_suggestion_canonical = sum(
        1
        for ref in refs
        if ref["current_metadata"]["suggestion_canonical_contains_gold"]
    )
    ref_top5_outcome = Counter(
        ref["baseline_retrieval"]["top5_outcome"] for ref in refs
    )
    question_outcome = Counter(
        info["retrieval_outcome_top5"] for info in questions.values()
    )
    question_node_miss_detail = Counter(
        info.get("node_miss_kind", "")
        for info in questions.values()
        if not info.get("stored_node_hit_topk")
        and info.get("stored_node_hit_topk") is not None
    )
    question_alignment = Counter(
        info["alignment_primary"] for info in questions.values()
    )

    def ref_group(primary: str) -> str:
        if primary.startswith("table_"):
            return "table_structure"
        if primary in (
            "article_structure",
            "heading_or_outline",
            "source_list_or_bold_label",
        ):
            return "document_structure"
        return "alias_or_text_only"

    reference_groups: Dict[str, Dict[str, Any]] = {}
    for group in ("table_structure", "document_structure", "alias_or_text_only"):
        group_refs = [
            ref for ref in refs if ref_group(ref["alignment"]["primary"]) == group
        ]
        reference_groups[group] = {
            "n_references": len(group_refs),
            "target_chunk_exists": sum(
                1 for ref in group_refs
                if ref["current_metadata"]["target_chunk_exists"]
            ),
            "target_strict_path_covered": sum(
                1 for ref in group_refs
                if ref["current_metadata"]["target_strict_path_covered"]
            ),
            "target_canonical_path_covered": sum(
                1 for ref in group_refs
                if ref["current_metadata"]["target_canonical_path_covered"]
            ),
            "suggestion_strict_contains_gold": sum(
                1 for ref in group_refs
                if ref["current_metadata"]["suggestion_strict_contains_gold"]
            ),
            "suggestion_canonical_contains_gold": sum(
                1 for ref in group_refs
                if ref["current_metadata"]["suggestion_canonical_contains_gold"]
            ),
            "top5_outcome": dict(
                sorted(
                    Counter(
                        ref["baseline_retrieval"]["top5_outcome"]
                        for ref in group_refs
                    ).items()
                )
            ),
        }
    question_groups: Dict[str, Dict[str, Any]] = {}
    for record in records:
        primaries = [ref["alignment"]["primary"] for ref in record["refs"]]
        if any(primary.startswith("table_") for primary in primaries):
            group = "table_like"
        elif any(
            primary
            in (
                "article_structure",
                "heading_or_outline",
                "source_list_or_bold_label",
            )
            for primary in primaries
        ):
            group = "document_structure"
        else:
            group = "alias_or_text_only"
        info = questions.get(record["id"], {})
        bucket = question_groups.setdefault(
            group,
            {
                "n": 0,
                "stored_node_hit_topk": 0,
                "stored_doc_hit_topk": 0,
                "top5_outcomes": Counter(),
            },
        )
        bucket["n"] += 1
        bucket["stored_node_hit_topk"] += int(
            info.get("stored_node_hit_topk") is True
        )
        bucket["stored_doc_hit_topk"] += int(
            info.get("stored_doc_hit_topk") is True
        )
        bucket["top5_outcomes"][info.get("retrieval_outcome_top5", "")] += 1
    question_groups_out = {}
    for group, bucket in sorted(question_groups.items()):
        question_groups_out[group] = {
            "n": bucket["n"],
            "stored_node_hit_topk": bucket["stored_node_hit_topk"],
            "stored_doc_hit_topk": bucket["stored_doc_hit_topk"],
            "top5_outcomes": dict(bucket["top5_outcomes"]),
        }
    return {
        "n_questions_positive": len(records),
        "n_references": len(refs),
        "reference_alignment_primary": dict(sorted(ref_primary.items())),
        "reference_match_categories": dict(sorted(ref_categories.items())),
        "reference_metadata": {
            "target_chunk_exists": ref_target_exists,
            "target_strict_path_covered": ref_strict_covered,
            "target_canonical_path_covered": ref_canonical_covered,
            "doc_any_chunk_strict_path_covered": ref_doc_any_strict,
            "doc_any_chunk_canonical_path_covered": ref_doc_any_canonical,
            "suggestion_strict_contains_gold": ref_suggestion_strict,
            "suggestion_canonical_contains_gold": ref_suggestion_canonical,
        },
        "reference_groups": reference_groups,
        "question_groups": question_groups_out,
        "reference_top5_outcome": dict(sorted(ref_top5_outcome.items())),
        "question_top5_outcome": dict(sorted(question_outcome.items())),
        "question_node_miss_kind": dict(sorted(question_node_miss_detail.items())),
        "question_alignment_primary": dict(sorted(question_alignment.items())),
    }


def _question_summaries(
    records: List[Dict[str, Any]],
    retrieval_items: Dict[str, Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    by_question: Dict[str, Dict[str, Any]] = {}
    for record in records:
        item = retrieval_items.get(record["id"]) or {}
        refs = record["refs"]
        # Question-level outcome: stored node_hit is over top-k; top-5
        # classification uses the saved top paths.
        top_paths = item.get("top") or []
        gold_docs = {ref["doc_id"] for ref in refs}
        any_top5_node = any(
            ref["baseline_retrieval"]["top5_outcome"] == "node_hit" for ref in refs
        )
        any_top5_target = any(
            ref["baseline_retrieval"]["top5_outcome"] == "path_only_miss"
            for ref in refs
        )
        any_top5_gold_doc = any(
            source.get("doc_id") in gold_docs for source in top_paths[:5]
        )
        stored_node = item.get("node_hit")
        stored_doc = item.get("doc_hit")
        if stored_node is True:
            outcome = "node_hit_top10"
        elif any_top5_node:
            outcome = "node_hit_top5_only"
        elif any_top5_target:
            outcome = "doc_hit_node_miss_path_only_top5"
        elif any_top5_gold_doc:
            outcome = "doc_hit_node_miss_wrong_node_top5"
        elif stored_doc:
            outcome = "doc_hit_node_miss_only_top10_doc"
        else:
            outcome = "no_gold_doc_in_top10"
        if stored_node is True:
            miss_kind = ""
        elif any_top5_target:
            miss_kind = "path_only_miss_top5"
        elif any_top5_gold_doc:
            miss_kind = "wrong_node_same_doc_top5"
        elif stored_doc:
            miss_kind = "gold_doc_only_beyond_top5"
        else:
            miss_kind = "no_gold_doc_top10"
        primaries = [ref["alignment"]["primary"] for ref in refs]
        alignment_primary = (
            primaries[0] if primaries else "none"
        )
        by_question[record["id"]] = {
            "id": record["id"],
            "category": record.get("category"),
            "table_based": bool(record.get("table_based")),
            "stored_doc_hit_topk": stored_doc,
            "stored_node_hit_topk": stored_node,
            "retrieval_outcome_top5": outcome,
            "node_miss_kind": miss_kind,
            "alignment_primary": alignment_primary,
            "ref_primaries": primaries,
            "question": record.get("question"),
        }
    return by_question


def render_markdown(data: Dict[str, Any]) -> str:
    s = data["summary"]
    lines: List[str] = [
        "# ممیزی تناظر گره‌های طلایی و خط پایهٔ node-aware — فاز ۰",
        "",
        "این گزارش فقط می‌خواند و هیچ تغییری در پیکره یا ایندکس ایجاد نمی‌کند.",
        "",
        "## ورودی‌ها",
        "",
    ]
    for name, info in data["inputs"].items():
        lines.append(
            f"- {name}: `{json.dumps(info, ensure_ascii=False)}`"
        )
    lines += [
        "",
        "## خلاصهٔ مراجع گرهٔ طلایی (۱۷۳ ارجاع در ۱۴۷ پرسش مثبت)",
        "",
        f"- تعداد ارجاع‌ها: {s['n_references']} | پرسش‌های مثبت: {s['n_questions_positive']}",
        "",
        "| کلاس اصلی تناظر | تعداد ارجاع |",
        "| :--- | ---: |",
    ]
    for name, count in s["reference_alignment_primary"].items():
        lines.append(f"| {name} | {count} |")
    lines += [
        "",
        "| پوشش فراداده/پیشنهاد مسیر | تعداد ارجاع |",
        "| :--- | ---: |",
    ]
    labels = {
        "target_chunk_exists": "قطعهٔ هدف در پیکرهٔ فعلی شناسایی شد",
        "target_strict_path_covered": "مسیر مؤثر فعلی قطعهٔ هدف، گره طلایی را با تطبیق سخت‌گیرانه دارد",
        "target_canonical_path_covered": "مسیر مؤثر فعلی قطعهٔ هدف، گره طلایی را با تطبیق canonical دارد",
        "doc_any_chunk_strict_path_covered": "دست‌کم یک قطعه از سند، مسیر سخت‌گیرانهٔ گره را دارد",
        "doc_any_chunk_canonical_path_covered": "دست‌کم یک قطعه از سند، مسیر canonical گره را دارد",
        "suggestion_strict_contains_gold": "مسیر پیشنهادی ساختاری، گره طلایی را سخت‌گیرانه پوشش می‌دهد",
        "suggestion_canonical_contains_gold": "مسیر پیشنهادی ساختاری، گره طلایی را canonical پوشش می‌دهد",
    }
    for name, count in s["reference_metadata"].items():
        lines.append(f"| {labels.get(name, name)} | {count} |")
    lines += [
        "",
        "### تفکیک گروه‌های ساختاری (مرجع‌محور)",
        "",
        "| گروه | مراجع | قطعهٔ هدف موجود | مسیر سخت‌گیرانه فعلی | مسیر canonical فعلی | پیشنهاد سخت‌گیرانه | پیشنهاد canonical | نتیجه top-5 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for group, info in s["reference_groups"].items():
        lines.append(
            f"| {group} | {info['n_references']} | "
            f"{info['target_chunk_exists']} | "
            f"{info['target_strict_path_covered']} | "
            f"{info['target_canonical_path_covered']} | "
            f"{info['suggestion_strict_contains_gold']} | "
            f"{info['suggestion_canonical_contains_gold']} | "
            f"`{json.dumps(info['top5_outcome'], ensure_ascii=False)}` |"
        )
    lines += [
        "",
        "### تفکیک گروه‌های ساختاری (پرسش‌محور، خط پایه)",
        "",
        "| گروه | پرسش | node_hit top-k | doc_hit top-k | نتیجه top-5 |",
        "| :--- | ---: | ---: | ---: | :--- |",
    ]
    for group, info in s["question_groups"].items():
        lines.append(
            f"| {group} | {info['n']} | {info['stored_node_hit_topk']} | "
            f"{info['stored_doc_hit_topk']} | "
            f"`{json.dumps(info['top5_outcomes'], ensure_ascii=False)}` |"
        )
    lines += [
        "",
        "## نتیجهٔ بازیابی مستقل (top-5 ذخیره‌شده در `items.jsonl`)",
        "",
        "| نتیجه در سطح ارجاع | تعداد ارجاع |",
        "| :--- | ---: |",
    ]
    for name, count in s["reference_top5_outcome"].items():
        lines.append(f"| {name} | {count} |")
    lines += [
        "",
        "| نتیجه در سطح پرسش مثبت | تعداد پرسش |",
        "| :--- | ---: |",
    ]
    for name, count in s["question_top5_outcome"].items():
        lines.append(f"| {name} | {count} |")
    lines += [
        "",
        "## طبقه‌بندی خطای گره در پرسش‌های بدون node_hit (top-k ذخیره‌شده)",
        "",
        "| نوع خطا | تعداد پرسش |",
        "| :--- | ---: |",
    ]
    for name, count in s["question_node_miss_kind"].items():
        if not name:
            continue
        lines.append(f"| {name} | {count} |")

    # Detailed breakdown table_20.
    lines += [
        "",
        "## ۲۰ پرسش جدولی (table_based=true)",
        "",
        "| شناسه | گره طلایی | کلاس تناظر | قطعهٔ هدف | مسیر سخت‌گیرانه فعلی | نتیجه top-5 | مسیر پیشنهادی |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for record in data["records"]:
        if not record["table_based"]:
            continue
        for ref in record["refs"]:
            lines.append(
                "| {id} | {node} | {primary} | {exists} | {covered} | {outcome} | {sugg} |".format(
                    id=ref["id"],
                    node=ref["gold_node"].replace("|", "\\|"),
                    primary=ref["alignment"]["primary"],
                    exists=ref["current_metadata"]["target_chunk_exists"],
                    covered=ref["current_metadata"]["target_strict_path_covered"],
                    outcome=ref["baseline_retrieval"]["top5_outcome"],
                    sugg=(ref["current_metadata"]["suggested_hierarchy_path"] or "").replace(
                        "|", "\\|"
                    )[:160],
                )
            )

    # Manual review / derived aliases.
    manual = [
        ref
        for record in data["records"]
        for ref in record["refs"]
        if not ref["current_metadata"]["suggestion_canonical_contains_gold"]
        or ref["alignment"]["unmatched_segments"]
        or ref["alignment"]["primary"]
        in ("derived_alias_only", "not_found", "source_text_only")
    ]
    lines += [
        "",
        f"## موارد نیازمند بررسی/alias معنایی ({len(manual)} ارجاع)",
        "",
        "| شناسه | سند | گره طلایی | کلاس | قطعه‌های بدون تطبیق | شاهد/مسیر پیشنهادی |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for ref in manual[:100]:
        alias_parts = []
        for item in ref["alignment"]["fuzzy_aliases"][:1]:
            kind = item.get("kind")
            if kind == "source_line":
                alias_parts.append(f"line {item.get('line')}: {str(item.get('text', ''))[:70]}")
            elif kind == "chunk_text":
                alias_parts.append(f"chunk {item.get('chunk_id')}: {str(item.get('text', ''))[:70]}")
            elif kind == "doc_text":
                alias_parts.append(
                    "chunks "
                    + ",".join(
                        c["chunk_id"]
                        for c in (item.get("candidate_chunks") or [])[:3]
                    )
                    + " tokens="
                    + ",".join(item.get("shared_tokens") or [])
                )
        if not alias_parts and ref["current_metadata"]["suggested_hierarchy_path"]:
            alias_parts.append(ref["current_metadata"]["suggested_hierarchy_path"][:120])
        lines.append(
            "| {id} | {doc} | {node} | {primary} | {miss} | {alias} |".format(
                id=ref["id"],
                doc=ref["doc_id"],
                node=ref["gold_node"].replace("|", "\\|")[:150],
                primary=ref["alignment"]["primary"],
                miss=", ".join(ref["alignment"]["unmatched_segments"])[:120],
                alias="; ".join(alias_parts).replace("|", "\\|"),
            )
        )
    if len(manual) > 100:
        lines.append(f"\n(و {len(manual) - 100} مورد دیگر در JSON/CSV)")
    return "\n".join(lines) + "\n"


def write_csv(records: List[Dict[str, Any]], path: Path) -> None:
    fieldnames = [
        "id",
        "category",
        "table_based",
        "eval_doc",
        "doc_id",
        "gold_node",
        "alignment_primary",
        "matched_segments",
        "unmatched_segments",
        "target_chunk_exists",
        "target_chunk_total",
        "target_chunk_ids_sample",
        "target_strict_path_covered",
        "target_canonical_path_covered",
        "doc_any_strict_path_covered",
        "suggested_hierarchy_path",
        "suggestion_strict_contains_gold",
        "suggestion_canonical_contains_gold",
        "stored_doc_hit_topk",
        "stored_node_hit_topk",
        "top5_outcome",
        "retrieved_target_top5",
        "cited_path_only_miss",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            for ref in record["refs"]:
                meta = ref["current_metadata"]
                writer.writerow(
                    {
                        "id": ref["id"],
                        "category": ref["category"],
                        "table_based": ref["table_based"],
                        "eval_doc": ref["eval_doc"],
                        "doc_id": ref["doc_id"],
                        "gold_node": ref["gold_node"],
                        "alignment_primary": ref["alignment"]["primary"],
                        "matched_segments": " | ".join(
                            ref["alignment"]["matched_segments"]
                        ),
                        "unmatched_segments": " | ".join(
                            ref["alignment"]["unmatched_segments"]
                        ),
                        "target_chunk_exists": meta["target_chunk_exists"],
                        "target_chunk_total": meta["target_chunk_total"],
                        "target_chunk_ids_sample": " | ".join(
                            meta["target_chunk_ids"][:8]
                        ),
                        "target_strict_path_covered": meta[
                            "target_strict_path_covered"
                        ],
                        "target_canonical_path_covered": meta[
                            "target_canonical_path_covered"
                        ],
                        "doc_any_strict_path_covered": bool(
                            meta["doc_strict_path_chunk_ids"]
                        ),
                        "suggested_hierarchy_path": meta[
                            "suggested_hierarchy_path"
                        ],
                        "suggestion_strict_contains_gold": meta[
                            "suggestion_strict_contains_gold"
                        ],
                        "suggestion_canonical_contains_gold": meta[
                            "suggestion_canonical_contains_gold"
                        ],
                        "stored_doc_hit_topk": ref["baseline_retrieval"][
                            "stored_doc_hit_topk"
                        ],
                        "stored_node_hit_topk": ref["baseline_retrieval"][
                            "stored_node_hit_topk"
                        ],
                        "top5_outcome": ref["baseline_retrieval"]["top5_outcome"],
                        "retrieved_target_top5": " | ".join(
                            ref["baseline_retrieval"][
                                "retrieved_target_chunk_ids_top5"
                            ]
                        ),
                        "cited_path_only_miss": ref["baseline_e2e"].get(
                            "cited_path_only_miss"
                        ),
                    }
                )


def collect(args: argparse.Namespace) -> Dict[str, Any]:
    gold_records = load_jsonl(args.gold)
    doc_map = json.loads(args.doc_map.read_text(encoding="utf-8"))
    eval_to_prod = {
        item["eval_doc"]: item["production_doc_id"]
        for item in doc_map.get("mappings", [])
    }
    manifest = {
        row["doc_id"]: row
        for row in csv.DictReader(args.manifest.open(encoding="utf-8-sig"))
    }
    articles_records = {}
    articles_path = args.knowledge / "articles.jsonl"
    if articles_path.exists():
        articles_records = {
            row["doc_id"]: row for row in load_jsonl(articles_path)
        }
    base_chunks = load_jsonl(args.knowledge / "chunks.jsonl")
    table_chunks_all = load_jsonl(args.table_chunks) if args.table_chunks.exists() else []
    table_chunks = [
        chunk
        for chunk in table_chunks_all
        if chunk.get("chunk_kind") == "table_row"
    ]
    chunks_by_doc: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for chunk in base_chunks:
        item = dict(chunk)
        item["source"] = "base"
        item["engine_path"] = engine_fallback_path(item)
        chunks_by_doc[item["doc_id"]].append(item)
    for chunk in table_chunks:
        item = dict(chunk)
        item["source"] = "table_row"
        item["engine_path"] = engine_fallback_path(item)
        chunks_by_doc[item["doc_id"]].append(item)

    structures: Dict[str, DocStructure] = {}

    def get_structure(doc_id: str) -> DocStructure:
        if doc_id in structures:
            return structures[doc_id]
        row = manifest.get(doc_id, {})
        md_rel = row.get("md_path") or ""
        md_path = args.md_root / md_rel
        lines: List[str] = []
        if md_rel and md_path.is_file():
            raw_lines = md_path.read_text(
                encoding="utf-8", errors="ignore"
            ).splitlines()
            # Blank out YAML front-matter while preserving line numbers.
            in_front = bool(raw_lines and raw_lines[0].strip() == "---")
            front_done = not in_front
            for line in raw_lines:
                if in_front and not front_done:
                    if line.strip() == "---" and line is not raw_lines[0]:
                        front_done = True
                    lines.append("")
                elif in_front and not front_done:
                    lines.append("")
                else:
                    lines.append(line)
        structure = DocStructure(
            doc_id,
            row,
            lines,
            articles_records.get(doc_id, {}),
            chunks_by_doc.get(doc_id, []),
        )
        structures[doc_id] = structure
        return structure

    retrieval_items_path = args.retrieval_run / "items.jsonl"
    retrieval_items = {}
    if retrieval_items_path.exists():
        retrieval_items = {
            item["id"]: item for item in load_jsonl(retrieval_items_path)
        }
    e2e_items_path = args.e2e_run / "items.jsonl"
    e2e_items = {}
    if e2e_items_path.exists():
        e2e_items = {item["id"]: item for item in load_jsonl(e2e_items_path)}

    records_out: List[Dict[str, Any]] = []
    for record in gold_records:
        rels = [
            rel
            for rel in (
                json.loads(record["relevant"].replace("'", '"'))
                if isinstance(record.get("relevant"), str)
                else (record.get("relevant") or [])
            )
            if isinstance(rel, dict) and rel.get("node")
        ]
        if not rels:
            continue
        refs = []
        for rel in rels:
            eval_doc = str(rel.get("doc") or "")
            doc_id = eval_to_prod.get(eval_doc, eval_doc)
            structure = get_structure(doc_id)
            refs.append(
                analyze_reference(
                    record,
                    rel,
                    doc_id,
                    structure,
                    retrieval_items.get(record["id"]),
                    e2e_items.get(record["id"]),
                )
            )
        records_out.append(
            {
                "id": record.get("id"),
                "question": record.get("question"),
                "category": record.get("category"),
                "table_based": bool(record.get("table_based")),
                "refs": refs,
            }
        )

    questions = _question_summaries(records_out, retrieval_items)
    # Add question-level e2e status into output.
    for question_id, info in questions.items():
        e2e_item = e2e_items.get(question_id) or {}
        retrieval = e2e_item.get("retrieval") or {}
        info["e2e"] = {
            "policy_decision": e2e_item.get("policy_decision"),
            "cited_doc_hit": retrieval.get("doc_hit"),
            "cited_node_hit": retrieval.get("node_hit"),
        }

    return {
        "schema_version": "gold-node-alignment-phase0-v1",
        "inputs": {
            "gold": {"path": str(args.gold), "sha256": sha256_file(args.gold)},
            "doc_map": {
                "path": str(args.doc_map),
                "sha256": sha256_file(args.doc_map),
            },
            "manifest": {
                "path": str(args.manifest),
                "sha256": sha256_file(args.manifest),
            },
            "chunks": {
                "base_path": str(args.knowledge / "chunks.jsonl"),
                "base_sha256": sha256_file(args.knowledge / "chunks.jsonl"),
                "table_path": str(args.table_chunks),
                "table_sha256": sha256_file(args.table_chunks),
            },
            "retrieval_run": {"path": str(args.retrieval_run)},
            "e2e_run": {"path": str(args.e2e_run)},
        },
        "summary": _summarise(records_out, questions),
        "questions": questions,
        "records": records_out,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--doc-map", type=Path, default=DEFAULT_DOC_MAP)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--knowledge", type=Path, default=DEFAULT_KNOWLEDGE)
    parser.add_argument("--table-chunks", type=Path, default=DEFAULT_TABLE_CHUNKS)
    parser.add_argument("--md-root", type=Path, default=DEFAULT_MD_ROOT)
    parser.add_argument("--retrieval-run", type=Path, default=DEFAULT_RETRIEVAL_RUN)
    parser.add_argument("--e2e-run", type=Path, default=DEFAULT_E2E_RUN)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    data = collect(args)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "gold_node_alignment.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_csv(data["records"], args.out_dir / "gold_node_alignment.csv")
    (args.out_dir / "gold_node_alignment.md").write_text(
        render_markdown(data), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "out_dir": str(args.out_dir),
                "summary": data["summary"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
