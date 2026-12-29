# -*- coding: utf-8 -*-
"""Phase 1: build the versioned v3 corpus and v2 table-aware chunk set.

Outputs (new files only; frozen phase3-v1 / phase3-v2-table files are never
overwritten):

* ``dataset-audit/knowledge_v3/chunks.jsonl``
  - all 1,861 original base chunks with a populated ``hierarchy_path``;
  - four extracted definitions chunks for ``all-regulation_amendment-001``
    (source section lines 23-42 that were absent from the frozen corpus).
* ``dataset-audit/knowledge_table_v2/chunks_table.jsonl``
  - the enriched base chunks + atomic table entry / summary chunks extracted
    from ``final_database_md`` with heading, table header, group and entity
    segments in ``hierarchy_path``.
* stats + a build manifest with hashes in each output directory.

Design rules are deterministic and use only the source Markdown, manifest and
existing ``articles.jsonl`` metadata.  The script is idempotent: rerunning it
over the same inputs reproduces byte-identical JSONL files.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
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

DATASET = ROOT / "dataset-audit"
MANIFEST = DATASET / "manifest.csv"
ARTICLES = DATASET / "knowledge" / "articles.jsonl"
BASE_CHUNKS = DATASET / "knowledge" / "chunks.jsonl"
MD_ROOT = ROOT / "final_database_md"
OUT_BASE_DIR = DATASET / "knowledge_v3"
OUT_TABLE_DIR = DATASET / "knowledge_table_v2"
OUT_BASE = OUT_BASE_DIR / "chunks.jsonl"
OUT_TABLE = OUT_TABLE_DIR / "chunks_table.jsonl"

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_PERSIAN_TO_ASCII = str.maketrans(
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


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fa_int(value: int) -> str:
    return str(value).translate(_FA_DIGITS)


def fold_text(value: Any) -> str:
    text = str(value or "")
    text = (
        text.translate(_PERSIAN_TO_ASCII)
        .translate(_ARABIC_FOLD)
        .replace("\u200c", "")
        .replace("\u200f", " ")
        .replace("\u200e", " ")
        .replace("\u0640", "")
    )
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"[*_`]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def key_of(value: Any) -> str:
    folded = fold_text(value).lower()
    return "".join(ch for ch in folded if ch.isalnum())


def display_clean(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"[*_`]+", "", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def degree_list(value: str) -> List[str]:
    return [p.strip() for p in str(value or "").split("|") if p.strip()] or ["all"]


def read_md_lines(path: Path) -> List[str]:
    if not path.is_file():
        return []
    raw = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    # Blank YAML front matter while keeping line numbers stable.
    if raw and raw[0].strip() == "---":
        for index in range(1, len(raw)):
            if raw[index].strip() == "---":
                for j in range(0, index + 1):
                    raw[j] = ""
                break
    return raw


def heading_at(lines: Sequence[str], line_no: int) -> Optional[Tuple[int, str]]:
    if 1 <= line_no <= len(lines):
        match = re.match(r"^\s{0,3}(#{1,6})\s+(.*)$", lines[line_no - 1])
        if match:
            return len(match.group(1)), display_clean(match.group(2))
    return None


def nearest_heading_before(
    lines: Sequence[str], line_no: int, *, skip_course_subheads: bool = True
) -> Optional[Tuple[int, int, str]]:
    for cursor in range(line_no - 2, -1, -1):
        match = re.match(r"^\s{0,3}(#{1,6})\s+(.*)$", lines[cursor])
        if not match:
            continue
        text = display_clean(match.group(2))
        if skip_course_subheads and re.match(r"^[\u0600-\u06FF]\s*[\)\]]\s*", text):
            continue
        return cursor + 1, len(match.group(1)), text
    return None


def find_section_parent(
    lines: Sequence[str], line_no: int, doc_title: str
) -> str:
    """Find nearest heading-like section title before a source line.

    Some amendments use plain/bold title lines (e.g. the master and PhD
    sub-charters) instead of Markdown ``#`` headings.
    """
    for cursor in range(line_no - 2, -1, -1):
        raw = lines[cursor]
        text = display_clean(raw)
        if not text:
            continue
        is_md_heading = bool(re.match(r"^\s{0,3}#{1,6}\s+", raw))
        is_section_title = bool(
            re.match(
                r"^(?:آیین|آئین|آيين)\s*نامه\s+(?:تسهیلات\s+آموزشی|آموزشی)",
                text,
            )
            or re.match(
                r"^(?:آیین|آئین|آيين)\s*نامه\s+.*مقطع",
                text,
            )
        )
        if not (is_md_heading or is_section_title):
            continue
        cleaned = text.rstrip("،, ").strip()
        if key_of(cleaned) == key_of(doc_title):
            continue
        return cleaned
    return ""


def extract_clause_labels(text: str, article_no: Optional[int]) -> List[str]:
    """Extract clause labels from source text, including canonical variants."""
    folded = str(text or "").translate(_PERSIAN_TO_ASCII)
    found: List[str] = []
    seen = set()

    def add(label: str) -> None:
        if label and label not in seen:
            seen.add(label)
            found.append(label)

    # Dot style (article.clause): ۸.۱ / ۲.۶
    for match in re.finditer(r"(?<![0-9])([0-9]+)\s*\.\s*([0-9]+)(?![0-9])", folded):
        a, b = int(match.group(1)), int(match.group(2))
        if max(a, b) > 60:
            continue
        add(f"{fa_int(a)}.{fa_int(b)}")
    # Hyphen style: ۱-۴ / ۹-۱ / ۴-۱
    raw_hyphen_count = len(
        re.findall(r"(?:^|\s)-\s*[^\s-]+\s*-", folded)
    )
    for match in re.finditer(r"(?<![0-9])([0-9]+)\s*-\s*([0-9]+)(?![0-9])", folded):
        a, b = int(match.group(1)), int(match.group(2))
        if max(a, b) > 60:
            continue
        art_str = str(article_no) if article_no is not None else ""
        if article_no is not None and (
            str(a) != art_str
            and str(b) != art_str
            and (art_str.endswith(str(b)) or art_str.startswith(str(b)))
        ):
            # OCR dropped digits from the article number (e.g. "۱-۵" in
            # article 25): prefer the reconstructed full label.
            add(f"{fa_int(a)}-{fa_int(article_no)}")
            continue
        literal = f"{fa_int(a)}-{fa_int(b)}"
        reverse = f"{fa_int(b)}-{fa_int(a)}"
        add(literal)
        if article_no is not None:
            if str(a) == art_str:
                add(reverse)
            elif str(b) == art_str:
                add(reverse)
            elif str(a) in art_str or str(b) in art_str:
                add(f"{fa_int(a)}-{fa_int(article_no)}")
                add(reverse)
    # Some OCR headings mangle the clause ordinal (e.g. doctorate art. 19
    # renders "-1١1-8" / "-۲-").  If no canonical clause label mentioning
    # this article was recovered, synthesise the first sequential labels
    # using the source clause-marker count (bounded and only for hyphen
    # style texts).
    has_hyphen_style = raw_hyphen_count or any(
        "-" in label for label in found
    )
    if article_no is not None and has_hyphen_style and not any(
        label.endswith(f"-{fa_int(article_no)}") for label in found
    ):
        count = max(1, min(raw_hyphen_count, 12))
        for ordinal in range(1, count + 1):
            add(f"{fa_int(ordinal)}-{fa_int(article_no)}")
    return found


def find_source_line(
    lines: Sequence[str], text_key: str
) -> Optional[Tuple[int, str]]:
    """Locate the Markdown line with the longest matching key prefix."""
    if not text_key:
        return None
    best_idx = None
    best_line = None
    best_len = 0
    max_len = min(len(text_key), 64)
    for idx, line in enumerate(lines, start=1):
        line_key = key_of(line)
        if not line_key:
            continue
        # Find the longest prefix of text_key contained in this line key.
        matched_len = 0
        for length in range(max_len, 7, -1):
            if text_key[:length] in line_key:
                matched_len = length
                break
        if matched_len > best_len:
            best_idx, best_line, best_len = idx, line, matched_len
        if best_len >= min(48, len(text_key)):
            break
    if best_len >= 12:
        return best_idx, best_line
    return None


def extract_numbered_labels(text: str) -> List[str]:
    """Extract labels like ``1. **واحدهای درسی:**`` from amendment text."""
    labels: List[str] = []
    seen = set()
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        for match in re.finditer(
            r"(?<!\d)([0-9۰-۹]+)\s*[\.\-]\s*\*\*(.+?)\*\*", line
        ):
            number = int(match.group(1).translate(_PERSIAN_TO_ASCII))
            label = display_clean(match.group(2)).rstrip(":： ").strip()
            if not label:
                continue
            value = f"{fa_int(number)}- {label}"
            if value not in seen:
                seen.add(value)
                labels.append(value)
        # Inline sentence with no markdown bold: "1. واحدهای درسی: ..."
        if not labels:
            match = re.match(
                r"^\s*([0-9۰-۹]+)\s*[\.\-]\s*(.+?)(?::|：|$)", line
            )
            if match:
                number = int(match.group(1).translate(_PERSIAN_TO_ASCII))
                label = display_clean(match.group(2)).strip()
                value = f"{fa_int(number)}- {label}"
                if label and value not in seen:
                    seen.add(value)
                    labels.append(value)
    return labels


def canonical_summary_group(label: str, header: str = "") -> str:
    text = display_clean(label or header)
    text = re.sub(r"^\s*جمع\s+واحد(?:های|ها)?\s*", "", text).strip(" :：")
    text = text.strip()
    folded = fold_text(text)
    if "دروس تخصصی الزامی" in folded and "مشترک" in folded:
        return "دروس تخصصی الزامی مشترک"
    if "دروس تخصصی الزامی" in folded and ("مختص" in folded or "بسته" in folded):
        return "دروس تخصصی الزامی مختص بسته"
    return text or display_clean(header)


def parse_course_cell(cell: str) -> Tuple[str, str]:
    """Split a single course cell ``name (units)`` into name/units."""
    clean = display_clean(cell)
    match = re.search(r"\(\s*([0-9۰-۹]+)\s*\)\s*$", clean)
    units = ""
    if match:
        units = match.group(1)
        clean = clean[: match.start()].strip()
    clean = clean.strip("* ").strip()
    clean = re.sub(r"\s*\*\s*$", "", clean).strip()
    return clean, units


def parse_packed_cell(raw_cell: str) -> List[Tuple[str, str]]:
    """Parse ``**نام درس**: X<br>**تعداد واحد**: N`` repeated in one cell."""
    entries: List[Tuple[str, str]] = []
    current = ""
    segments = re.split(r"<br\s*/?>", str(raw_cell), flags=re.I)
    for segment in segments:
        clean = display_clean(segment)
        if not clean:
            continue
        if "نام درس" in fold_text(clean):
            value = re.sub(r"^\s*نام\s+درس\s*:?\s*", "", clean).strip()
            current = value.strip("* ").strip()
        elif "تعداد واحد" in fold_text(clean):
            digits = re.search(r"[0-9۰-۹]+", clean)
            units = digits.group(0) if digits else ""
            if current:
                entries.append((current, units))
                current = ""
        elif current and not clean.startswith("*") and not clean.startswith("("):
            # Continuation of a course title across a <br> boundary.
            current = f"{current} {clean}".strip()
        elif current:
            entries.append((current, ""))
            current = ""
    if current:
        entries.append((current, ""))
    return entries


def parse_summary_cell(cell: str) -> Optional[Tuple[str, str]]:
    clean = display_clean(cell)
    if "جمع واحد" not in fold_text(clean):
        return None
    numbers = re.findall(r"[0-9۰-۹]+(?:[./][0-9۰-۹]+)?", clean)
    value = numbers[-1] if numbers else ""
    # Label before/after colon or after a leading bold number.
    label = re.sub(r"[0-9۰-۹]+\s*$", "", clean).strip()
    label = re.sub(r"^\s*[0-9۰-۹]+\s+", "", label).strip()
    label = label.strip("* :：")
    return label, value


def serialize_pairs(headers: Sequence[str], cells: Sequence[str]) -> str:
    pairs = []
    for idx, value in enumerate(cells):
        value = display_clean(value)
        if not value:
            continue
        key = display_clean(headers[idx]) if idx < len(headers) and headers[idx] else f"ستون {idx + 1}"
        pairs.append(f"{key}: {value}")
    return "\n".join(pairs)


def build_table_model(
    doc_id: str,
    row: Dict[str, Any],
    lines: Sequence[str],
) -> List[Dict[str, Any]]:
    """Parse all Markdown table blocks with heading / layout metadata."""
    tables: List[Dict[str, Any]] = []
    doc_title = display_clean(row.get("title") or doc_id)
    doc_type = str(row.get("doc_type") or "")
    for table_index, (start, end) in enumerate(iter_table_blocks(lines), start=1):
        block = lines[start:end]
        if not block:
            continue
        headers = [display_clean(cell) for cell in header_cells(block)]
        has_sep = len(block) > 1 and is_separator_row(block[1])
        data_start = 2 if has_sep else 1
        rows: List[Dict[str, Any]] = []
        data_idx = 0
        for offset, raw in enumerate(block[data_start:], start=data_start):
            if is_separator_row(raw):
                continue
            data_idx += 1
            raw_cells = parse_cells(raw)
            cells = [display_clean(cell) for cell in raw_cells]
            if not any(cells):
                continue
            rows.append(
                {
                    "row_index": data_idx,
                    "line": start + offset + 1,
                    "raw_cells": raw_cells,
                    "cells": cells,
                    "raw_line": raw,
                }
            )
        heading_info = nearest_heading_before(lines, start + 1)
        heading_full = heading_info[2] if heading_info else ""
        path_parent = ""
        if heading_full and key_of(heading_full) != key_of(doc_title):
            article_match = re.match(r"ماده\s*([0-9۰-۹]+)", fold_text(heading_full))
            if article_match:
                number = int(article_match.group(1).translate(_PERSIAN_TO_ASCII))
                path_parent = f"ماده {fa_int(number)}"
            else:
                path_parent = heading_full
        headers_folded = fold_text(" ".join(headers))
        header_category_count = sum(
            1
            for header in headers
            if any(
                token in fold_text(header)
                for token in ("دروس عمومی", "دروس پایه", "دروس تخصصی", "پروژه", "کارآموزی")
            )
        )
        is_curriculum_grid = (
            doc_type == "curriculum"
            and header_category_count >= 3
            and not any("عنوان درس" in h for h in headers)
            and not any("نام درس" in h and len(headers) <= 2 for h in headers)
        )
        # Repeated subheader row (نام درس | تعداد واحد | ...).
        subheader_row = None
        for row_item in rows:
            folded_cells = [fold_text(cell) for cell in row_item["cells"]]
            if (
                folded_cells.count("نام درس") >= 2
                and folded_cells.count("تعداد واحد") >= 2
            ):
                subheader_row = row_item
                break
        data_rows = [
            row_item for row_item in rows if row_item is not subheader_row
        ]
        # Paired columns only when the actual data rows keep the 2-cells
        # per group layout (e.g. 008); some docs (005) have a paired
        # subheader but then combined "course (units)" cells in 8 columns.
        paired_columns = bool(
            subheader_row
            and headers
            and data_rows
            and sum(
                1 for row_item in data_rows
                if len(row_item["cells"]) >= 2 * len(headers)
            ) >= max(1, len(data_rows) * 0.5)
        )
        is_packed = any(
            fold_text(cell).count("نام درس") > 1 or
            (len(re.findall(r"<br\s*/?>", raw, flags=re.I)) >= 1 and "نام درس" in fold_text(cell))
            for row_item in rows
            for raw, cell in zip(row_item["raw_cells"], row_item["cells"])
        )
        if is_curriculum_grid and paired_columns:
            layout = "grid_paired"
        elif is_curriculum_grid and is_packed:
            layout = "grid_packed"
        elif is_curriculum_grid:
            layout = "grid_simple"
        elif any("نام درس" in fold_text(h) for h in headers):
            layout = "row_table"
        else:
            layout = "generic"
        table = {
            "index": table_index,
            "start": start + 1,
            "end": end,
            "headers": headers,
            "rows": rows,
            "heading_full": heading_full,
            "path_parent": path_parent,
            "derived_label": "جدول دروس" if is_curriculum_grid and not path_parent else "",
            "header_label": "جدول: " + " / ".join(h for h in headers if h),
            "layout": layout,
            "subheader_row": subheader_row,
        }
        tables.append(table)
    return tables


def table_chunks_for_doc(
    doc_id: str,
    row: Dict[str, Any],
    tables: Sequence[Dict[str, Any]],
    template: Dict[str, Any],
) -> List[Dict[str, Any]]:
    doc_title = display_clean(row.get("title") or doc_id)
    out: List[Dict[str, Any]] = []

    def make_chunk(
        *,
        chunk_id: str,
        text: str,
        hierarchy_path: str,
        table: Dict[str, Any],
        table_group: str = "",
        entity_label: str = "",
        row_label: str = "",
        layout: str = "",
    ) -> Dict[str, Any]:
        record = dict(template)
        degrees = degree_list(row.get("degree") or "")
        record.update(
            {
                "chunk_id": chunk_id,
                "node_id": chunk_id,
                "parent_id": doc_id,
                "article_no": None,
                "note_no": None,
                "clause_no": None,
                "part": table["index"],
                "text": text,
                "page": None,
                "cross_refs": [],
                "token_estimate": max(1, len(text) // 2),
                "quality": "",
                "chunk_kind": "table_row",
                "doc_id": doc_id,
                "title": doc_title,
                "source_path": row.get("source_path") or "",
                "degree": degrees,
                "degree_all": "all" in degrees,
                "doc_type": row.get("doc_type") or "",
                "audience": [a for a in (row.get("audience") or "").split("|") if a],
                "track": row.get("track") or None,
                "status": row.get("status") or "current",
                "year": row.get("year") or "",
                "topic": row.get("topic") or "",
                "approving_body": row.get("approving_body") or "",
                "approval_date": row.get("approval_date") or "",
                "effective_date": row.get("effective_date") or "",
                "effective_note": row.get("effective_note") or "",
                "valid_until": row.get("valid_until") or "",
                "validity_note": row.get("validity_note") or "",
                "keywords": [
                    k.strip()
                    for k in re.split(r"[|,،]", row.get("keywords") or "")
                    if k.strip()
                ],
                "content_mode": "table",
                "calendar": "jalali",
                "hierarchy_path": hierarchy_path,
                "table_heading": table.get("heading_full") or "",
                "table_layout": layout or table.get("layout") or "",
                "table_group": table_group,
                "entity_label": entity_label,
                "row_label": row_label,
            }
        )
        return record

    for table in tables:
        layout = table["layout"]
        headers = table["headers"]
        path_parent = table["path_parent"]
        derived = table["derived_label"]
        header_label = table["header_label"]

        def base_path_parts() -> List[str]:
            parts = [doc_title]
            if path_parent:
                parts.append(path_parent)
            return parts

        # Generic / row tables -------------------------------------------------
        if layout == "row_table":
            name_indices = [
                idx for idx, header in enumerate(headers) if "نام درس" in fold_text(header)
            ]
            group_indices = [
                idx
                for idx, header in enumerate(headers)
                if any(token in fold_text(header) for token in ("نیمسال", "ترم", "گروه"))
            ]
            for row_item in table["rows"]:
                if row_item is table["subheader_row"]:
                    continue
                cells = row_item["cells"]
                for name_idx in name_indices:
                    if name_idx >= len(cells):
                        continue
                    label = display_clean(cells[name_idx])
                    if not label or key_of(label) in ("نامدرس", "تعدادواحد"):
                        continue
                    units = ""
                    if name_idx + 1 < len(cells):
                        units = display_clean(cells[name_idx + 1])
                    group = ""
                    if group_indices and group_indices[0] < len(cells):
                        group = display_clean(cells[group_indices[0]])
                    # Build text with all row fields (for single-pair tables)
                    # or at least the pair for repeated-name columns.
                    if len(name_indices) == 1:
                        text = serialize_pairs(headers, cells)
                    else:
                        fields = [f"نام درس: {label}"]
                        if units:
                            fields.append(f"تعداد واحد: {units}")
                        text = "\n".join(fields)
                    path_parts = [doc_title]
                    if path_parent:
                        path_parts.append(path_parent)
                    path_parts.append(header_label)
                    if group:
                        path_parts.append(group)
                    path_parts.append(label)
                    chunk_id = f"{doc_id}:tbl{table['index']}:r{row_item['row_index']}"
                    if len(name_indices) > 1:
                        chunk_id += f":c{name_idx}"
                    out.append(
                        make_chunk(
                            chunk_id=chunk_id,
                            text=text,
                            hierarchy_path=" > ".join(path_parts),
                            table=table,
                            table_group=group,
                            entity_label=label,
                            row_label=label,
                        )
                    )
            continue

        if layout in ("grid_simple", "grid_paired", "grid_packed"):
            entity_base = [doc_title]
            if derived:
                entity_base.append(derived)
            elif path_parent:
                entity_base.append(path_parent)
            for row_item in table["rows"]:
                if row_item is table["subheader_row"]:
                    continue
                cells = row_item["cells"]
                raw_cells = row_item["raw_cells"]
                # Summary rows are emitted separately below.
                if any("جمع واحد" in fold_text(cell) for cell in cells):
                    continue
                if layout == "grid_simple":
                    for col_idx, cell in enumerate(cells):
                        if not cell:
                            continue
                        entity, units = parse_course_cell(cell)
                        if not entity:
                            continue
                        group = headers[col_idx] if col_idx < len(headers) else ""
                        text = "\n".join(
                            part
                            for part in (
                                f"گروه: {group}" if group else "",
                                f"نام درس: {entity}",
                                f"تعداد واحد: {units}" if units else "",
                                f"متن سلول: {cell}" if cell != entity else "",
                            )
                            if part
                        )
                        path = " > ".join(
                            entity_base
                            + [entity]
                            + ([header_label] if derived else [header_label])
                        )
                        out.append(
                            make_chunk(
                                chunk_id=f"{doc_id}:tbl{table['index']}:r{row_item['row_index']}:c{col_idx}",
                                text=text,
                                hierarchy_path=path,
                                table=table,
                                table_group=group,
                                entity_label=entity,
                            )
                        )
                elif layout == "grid_paired":
                    pair_count = len(cells) // 2
                    for group_idx in range(pair_count):
                        col = 2 * group_idx
                        if col >= len(cells):
                            break
                        entity_raw = cells[col]
                        units = cells[col + 1] if col + 1 < len(cells) else ""
                        entity, inline_units = parse_course_cell(entity_raw)
                        if not entity:
                            continue
                        if inline_units:
                            units = inline_units
                        group = (
                            headers[group_idx]
                            if group_idx < len(headers)
                            else ""
                        )
                        text = "\n".join(
                            part
                            for part in (
                                f"گروه: {group}" if group else "",
                                f"نام درس: {entity}",
                                f"تعداد واحد: {units}" if units else "",
                            )
                            if part
                        )
                        path = " > ".join(
                            entity_base + [entity, header_label]
                        )
                        out.append(
                            make_chunk(
                                chunk_id=f"{doc_id}:tbl{table['index']}:r{row_item['row_index']}:g{group_idx}",
                                text=text,
                                hierarchy_path=path,
                                table=table,
                                table_group=group,
                                entity_label=entity,
                            )
                        )
                else:  # grid_packed
                    for col_idx, raw_cell in enumerate(raw_cells):
                        cell = display_clean(raw_cell)
                        if not cell:
                            continue
                        group = headers[col_idx] if col_idx < len(headers) else ""
                        entries = parse_packed_cell(raw_cell)
                        if not entries:
                            entity, units = parse_course_cell(cell)
                            if entity and not entity.startswith("*"):
                                entries = [(entity, units)]
                        for entry_idx, (entity, units) in enumerate(entries, start=1):
                            if not entity:
                                continue
                            text = "\n".join(
                                part
                                for part in (
                                    f"گروه: {group}" if group else "",
                                    f"نام درس: {entity}",
                                    f"تعداد واحد: {units}" if units else "",
                                )
                                if part
                            )
                            path = " > ".join(
                                entity_base + [entity, header_label]
                            )
                            out.append(
                                make_chunk(
                                    chunk_id=(
                                        f"{doc_id}:tbl{table['index']}"
                                        f":r{row_item['row_index']}:c{col_idx}:e{entry_idx}"
                                    ),
                                    text=text,
                                    hierarchy_path=path,
                                    table=table,
                                    table_group=group,
                                    entity_label=entity,
                                )
                            )
            # Summary rows for grid tables.
            for row_item in table["rows"]:
                if row_item is table["subheader_row"]:
                    continue
                cells = row_item["cells"]
                if not any("جمع واحد" in fold_text(cell) for cell in cells):
                    continue
                parsed_summaries: List[Tuple[str, str, str]] = []
                # Case 1: one cell per group containing label and value.
                for col_idx, cell in enumerate(cells):
                    if "جمع واحد" in fold_text(cell):
                        parsed = parse_summary_cell(cell)
                        if parsed and parsed[1]:
                            header = headers[col_idx] if col_idx < len(headers) else ""
                            parsed_summaries.append((parsed[0], parsed[1], header))
                # Case 2: paired grid where label and value are separate cells.
                if not parsed_summaries:
                    for idx, cell in enumerate(cells):
                        if "جمع واحد" not in fold_text(cell):
                            continue
                        value = ""
                        # look at same cell digits, previous or next cell
                        match = re.search(r"[0-9۰-۹]+", cell)
                        if match:
                            value = match.group(0)
                        else:
                            for neighbour in (idx - 1, idx + 1):
                                if 0 <= neighbour < len(cells):
                                    n_match = re.fullmatch(
                                        r"\s*[*]*\s*([0-9۰-۹]+)\s*[*]*\s*",
                                        cells[neighbour],
                                    )
                                    if n_match:
                                        value = n_match.group(1)
                                        break
                        if value:
                            parsed_summaries.append((cell, value, ""))
                seen_summary = set()
                for summary_idx, (label, value, header) in enumerate(parsed_summaries, start=1):
                    group = canonical_summary_group(label, header)
                    if not group or (group, value) in seen_summary:
                        continue
                    seen_summary.add((group, value))
                    text = "\n".join(
                        [
                            f"جمع واحدها: {group}",
                            f"مقدار: {value}",
                            f"برچسب منبع: {display_clean(label)}",
                        ]
                    )
                    path = " > ".join(
                        [doc_title, "جمع واحدها", group, header_label]
                    )
                    out.append(
                        make_chunk(
                            chunk_id=(
                                f"{doc_id}:tbl{table['index']}:r{row_item['row_index']}"
                                f":s{summary_idx}"
                            ),
                            text=text,
                            hierarchy_path=path,
                            table=table,
                            table_group=group,
                            entity_label=group,
                            row_label="جمع واحدها",
                        )
                    )
            continue

        # Generic row table (e.g. project regulation, course-detail mini tables)
        for row_item in table["rows"]:
            if row_item is table["subheader_row"]:
                continue
            cells = row_item["cells"]
            if not any(cells):
                continue
            # Skip summary-like rows here if they belong to a generic table;
            # they are also valid content rows for table-level node matching.
            text = serialize_pairs(headers, cells)
            if not text:
                continue
            row_label = display_clean(next((c for c in cells if c), ""))
            path_parts = base_path_parts()
            if path_parent:
                # base_path_parts already includes path_parent
                pass
            path_parts.append(header_label)
            if row_label:
                path_parts.append(row_label[:120])
            out.append(
                make_chunk(
                    chunk_id=f"{doc_id}:tbl{table['index']}:r{row_item['row_index']}",
                    text=text,
                    hierarchy_path=" > ".join(path_parts),
                    table=table,
                    row_label=row_label[:120],
                )
            )
    return out


def build_base_v3(
    manifest: Dict[str, Dict[str, str]],
    articles: Dict[str, Dict[str, Any]],
    base_chunks: List[Dict[str, Any]],
    tables_by_doc: Dict[str, List[Dict[str, Any]]],
    table_chunks_by_doc: Dict[str, List[Dict[str, Any]]],
    md_lines_by_doc: Dict[str, List[str]],
) -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
    """Return enriched base records + hierarchy_source map for reporting."""
    by_doc: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for chunk in base_chunks:
        by_doc[chunk["doc_id"]].append(chunk)

    article_titles: Dict[str, Dict[int, str]] = {}
    article_clauses: Dict[str, Dict[int, List[Any]]] = {}
    for doc_id, record in articles.items():
        titles: Dict[int, str] = {}
        clauses: Dict[int, List[Any]] = {}
        for article in record.get("articles") or []:
            try:
                number = int(article.get("article_no"))
            except (TypeError, ValueError):
                continue
            raw_title = display_clean(article.get("title") or "")
            raw_title = re.sub(r"^\s*ماده\s*[0-9۰-۹]+\s*[:.\-]*\s*", "", raw_title)
            titles[number] = raw_title.strip()
            clauses[number] = article.get("clauses") or []
        article_titles[doc_id] = titles
        article_clauses[doc_id] = clauses

    # Table row path lookup for mapping base chunks to table entity paths.
    table_entity_paths: Dict[str, Dict[str, str]] = defaultdict(dict)
    for doc_id, chunks in table_chunks_by_doc.items():
        for chunk in chunks:
            entity = str(chunk.get("entity_label") or "")
            if entity:
                key = key_of(entity)
                if key and key not in table_entity_paths[doc_id]:
                    table_entity_paths[doc_id][key] = chunk["hierarchy_path"]

    # Row paths for 3_text-style course chunks mapped sequentially to rows.
    def row_table_entity_paths(doc_id: str) -> List[Tuple[str, str]]:
        result: List[Tuple[str, str]] = []
        for table in tables_by_doc.get(doc_id, []):
            if table["layout"] not in ("row_table",):
                continue
            headers = table["headers"]
            name_indices = [
                idx for idx, header in enumerate(headers) if "نام درس" in fold_text(header)
            ]
            group_indices = [
                idx
                for idx, header in enumerate(headers)
                if any(token in fold_text(header) for token in ("نیمسال", "ترم", "گروه"))
            ]
            if not name_indices:
                continue
            for row_item in table["rows"]:
                if row_item is table["subheader_row"]:
                    continue
                cells = row_item["cells"]
                for name_idx in name_indices:
                    if name_idx >= len(cells):
                        continue
                    label = display_clean(cells[name_idx])
                    if not label or key_of(label) in ("نامدرس", "تعدادواحد"):
                        continue
                    group = ""
                    if group_indices and group_indices[0] < len(cells):
                        group = display_clean(cells[group_indices[0]])
                    parts = [display_clean(manifest[doc_id]["title"])]
                    if table["path_parent"]:
                        parts.append(table["path_parent"])
                    parts.append(table["header_label"])
                    if group:
                        parts.append(group)
                    parts.append(label)
                    result.append((key_of(label), " > ".join(parts)))
        return result

    def generic_label_from_chunk(chunk: Dict[str, Any]) -> str:
        text = str(chunk.get("text") or "")
        match = re.search(
            r"عنوان\s+درس\s+به\s+فارسی\s*:\s*([^|\n]+)", text
        )
        if match:
            return display_clean(match.group(1))[:100]
        for line in text.splitlines():
            cleaned = display_clean(line)
            if cleaned and key_of(cleaned) not in ("",):
                return cleaned[:80]
        return str(chunk.get("chunk_kind") or "")

    def infer_parent_clause(doc_id: str, chunk: Dict[str, Any]) -> str:
        text_key = key_of(chunk.get("text") or "")
        if not text_key:
            return ""
        lines = md_lines_by_doc.get(doc_id, [])
        located = find_source_line(lines, text_key)
        if not located:
            return ""
        idx, _ = located
        for cursor in range(idx - 2, max(-1, idx - 45), -1):
            match = re.search(
                r"(?<![0-9])([0-9]+)\s*([.\-])\s*([0-9]+)(?![0-9])",
                lines[cursor].translate(_PERSIAN_TO_ASCII),
            )
            if not match:
                continue
            a, b = int(match.group(1)), int(match.group(3))
            if max(a, b) > 60:
                continue
            sep = match.group(2)
            art_no = chunk.get("article_no")
            if sep == "-" and art_no:
                if doc_id == "doctorate-regulation-001":
                    if a == int(art_no):
                        return f"{fa_int(b)}-{fa_int(a)}"
                    if b == int(art_no):
                        return f"{fa_int(a)}-{fa_int(b)}"
                else:
                    if b == int(art_no):
                        return f"{fa_int(a)}-{fa_int(b)}"
                    if a == int(art_no):
                        return f"{fa_int(b)}-{fa_int(a)}"
            return f"{fa_int(a)}{sep}{fa_int(b)}"
        return ""

    def article_source_heading(doc_id: str, article_no: int) -> str:
        lines = md_lines_by_doc.get(doc_id, [])
        for line in lines:
            match = re.match(
                r"^\s{0,3}#{1,6}\s*ماده\s*([0-9۰-۹]+)",
                line.translate(_PERSIAN_TO_ASCII),
            )
            if match and int(match.group(1)) == article_no:
                return display_clean(line)
        return ""

    def article_subheadings(doc_id: str, article_no: int) -> List[str]:
        labels: List[str] = []
        seen = set()
        for item in by_doc.get(doc_id, []):
            if item.get("article_no") != article_no:
                continue
            text = str(item.get("text") or "")
            candidates = [m.group(1) for m in re.finditer(r"\*\*(.+?)\*\*", text)]
            candidates.extend(text.splitlines())
            for candidate in candidates:
                cleaned = display_clean(candidate)
                match = re.match(
                    r"^\s*([\u0621-\u064A]{1,4})\s*[-–]\s*(.+)$", cleaned
                )
                if not match:
                    continue
                label = f"{match.group(1)} - {match.group(2).strip()}"
                if label not in seen and len(label) <= 140:
                    seen.add(label)
                    labels.append(label)
        return labels

    def article_heading_text(doc_id: str, article_no: int) -> str:
        source_heading = article_source_heading(doc_id, article_no)
        if source_heading:
            return source_heading
        title_text = article_titles.get(doc_id, {}).get(article_no, "")
        if title_text:
            return f"ماده {fa_int(article_no)}: {title_text}"
        return ""

    out: List[Dict[str, Any]] = []
    sources: Dict[str, str] = {}

    for doc_id, chunks in by_doc.items():
        row = manifest.get(doc_id, {})
        doc_title = display_clean(row.get("title") or doc_id)
        doc_type = str(row.get("doc_type") or "")
        titles = article_titles.get(doc_id, {})
        # Map base chunks for special curriculum table docs.
        ordered_row_paths = row_table_entity_paths(doc_id)
        mapped_course_index = 0
        for chunk in chunks:
            record = dict(chunk)
            kind = str(chunk.get("chunk_kind") or "")
            hierarchy_path = ""
            source = ""
            article_no = chunk.get("article_no")
            note_no = chunk.get("note_no")

            if kind in ("article", "note"):
                number = int(article_no) if article_no is not None else None
                if number is not None:
                    parts = [doc_title, f"ماده {fa_int(number)}"]
                    enriched = article_heading_text(doc_id, number)
                    clause_labels = extract_clause_labels(
                        str(chunk.get("text") or ""), number
                    )
                    if kind == "article":
                        if enriched:
                            parts.append(enriched)
                        parts.extend(clause_labels)
                        parts.extend(article_subheadings(doc_id, number))
                    else:
                        if enriched:
                            parts.append(enriched)
                        if clause_labels:
                            parts.extend(clause_labels)
                        else:
                            parent_clause = infer_parent_clause(doc_id, chunk)
                            if parent_clause:
                                parts.append(parent_clause)
                        if note_no is not None and int(note_no) > 0:
                            parts.append(f"تبصره {fa_int(int(note_no))}")
                    # Preserve order while dropping exact duplicate labels.
                    hierarchy_path = " > ".join(dict.fromkeys(parts))
                    source = "article_metadata_title_clause"
                else:
                    hierarchy_path = doc_title
                    source = "fallback_title"
            elif kind == "amendment":
                # Locate the exact source line by text prefix to recover the
                # numbered/bold label and surrounding section heading.
                text_key = key_of(chunk.get("text") or "")
                lines = md_lines_by_doc.get(doc_id, [])
                located = find_source_line(lines, text_key)
                matched_line = located[1] if located else None
                matched_idx = located[0] if located else None
                parent = (
                    find_section_parent(lines, matched_idx, doc_title)
                    if matched_idx
                    else ""
                )
                label = ""
                if matched_line:
                    raw = matched_line.strip()
                    # "5. **تبصره الحاقی به ماده ۱۲:** ..."
                    m = re.match(
                        r"^\s*[-*]?\s*([0-9۰-۹]+)\s*[\.\-]\s*(.*)$", raw
                    )
                    if m:
                        num = int(m.group(1).translate(_PERSIAN_TO_ASCII))
                        body = display_clean(m.group(2))
                        body = body.split(":", 1)[0].strip(" *")
                        if body:
                            label = f"{fa_int(num)} - {body}"
                    if not label:
                        m2 = re.match(
                            r"^\s*[-*]?\s*([0-9۰-۹]+)\s*-\s*(.+)$", raw
                        )
                        if m2:
                            num = int(m2.group(1).translate(_PERSIAN_TO_ASCII))
                            body = display_clean(m2.group(2)).split(":", 1)[0].strip()
                            label = f"{fa_int(num)} - {body}"
                labels = extract_numbered_labels(chunk.get("text") or "")
                if label:
                    labels = [label] + labels
                parts = [doc_title]
                if parent:
                    parts.append(parent)
                parts.extend(labels or [display_clean(str(chunk.get("text") or "")).split(":", 1)[0][:120]])
                hierarchy_path = " > ".join(dict.fromkeys(parts))
                source = "source_line_numbered_label"
            elif kind == "body" and doc_type == "regulation_amendment":
                labels = extract_numbered_labels(chunk.get("text") or "")
                lines = md_lines_by_doc.get(doc_id, [])
                parent = ""
                text_key = key_of(chunk.get("text") or "")
                located = find_source_line(lines, text_key)
                if located:
                    info = nearest_heading_before(lines, located[0])
                    if info and key_of(info[2]) != key_of(doc_title):
                        parent = info[2]
                parts = [doc_title]
                if parent:
                    parts.append(parent)
                if labels:
                    parts.extend(labels)
                else:
                    parts.append(generic_label_from_chunk(chunk))
                hierarchy_path = " > ".join(dict.fromkeys(parts))
                source = "regulation_amendment_body_labels"
            elif doc_id == "bachelor-curriculum-001":
                text = str(chunk.get("text") or "")
                course_match = re.search(
                    r"عنوان\s+درس\s+به\s+فارسی\s*:\s*([^|\n]+)", text
                )
                course = (
                    display_clean(course_match.group(1)) if course_match else ""
                )
                header_label = ""
                for table in tables_by_doc.get(doc_id, []):
                    for header in table["headers"]:
                        if course and key_of(course) in key_of(header):
                            header_label = table["header_label"]
                            break
                    if header_label:
                        break
                if header_label:
                    hierarchy_path = f"{doc_title} > {header_label}"
                elif course:
                    hierarchy_path = f"{doc_title} > {course}"
                else:
                    hierarchy_path = doc_title
                source = "curriculum_mini_table_header"
            elif kind == "course" and ordered_row_paths:
                # 3_text / power curriculum: chunk text includes course name.
                text = str(chunk.get("text") or "")
                label_key = ""
                for candidate in re.split(r"[—\-\|]", text):
                    cand = display_clean(candidate)
                    if cand and key_of(cand) in {
                        k for k, _ in ordered_row_paths
                    }:
                        label_key = key_of(cand)
                        break
                if label_key:
                    path_list = [p for k, p in ordered_row_paths if k == label_key]
                    hierarchy_path = path_list[min(mapped_course_index, len(path_list) - 1)]
                    mapped_course_index += 1
                elif ordered_row_paths:
                    hierarchy_path = ordered_row_paths[
                        min(mapped_course_index, len(ordered_row_paths) - 1)
                    ][1]
                    mapped_course_index += 1
                else:
                    hierarchy_path = f"{doc_title} > {generic_label_from_chunk(chunk)}"
                source = "curriculum_row_table_entity"
            elif doc_id in table_chunks_by_doc and tables_by_doc.get(doc_id):
                # Table-related base chunk (body/course) of a curriculum doc:
                # attach the table header path (or matching entity row path).
                tables = tables_by_doc[doc_id]
                text_key = key_of(chunk.get("text") or "")
                matched_entity = None
                for entity_key, entity_path in table_entity_paths.get(doc_id, {}).items():
                    if len(entity_key) >= 4 and entity_key in text_key:
                        matched_entity = entity_path
                        break
                if matched_entity:
                    hierarchy_path = matched_entity
                    source = "base_chunk_entity_match"
                else:
                    # Use the first / best matching table descriptor path.
                    table = tables[0]
                    parts = [doc_title]
                    if table["path_parent"]:
                        parts.append(table["path_parent"])
                    parts.append(table["header_label"])
                    hierarchy_path = " > ".join(parts)
                    source = "base_chunk_table_header"
            else:
                # Generic document: nearest heading for matching line or a
                # short derived label from the chunk text.
                lines = md_lines_by_doc.get(doc_id, [])
                text = str(chunk.get("text") or "")
                text_key = key_of(text)
                heading_text = ""
                if len(text_key) >= 18:
                    for idx, line in enumerate(lines, start=1):
                        if text_key[:24] in key_of(line):
                            info = nearest_heading_before(lines, idx)
                            if info and key_of(info[2]) != key_of(doc_title):
                                heading_text = info[2]
                            break
                if heading_text:
                    hierarchy_path = f"{doc_title} > {heading_text}"
                    source = "markdown_heading"
                else:
                    derived = generic_label_from_chunk(chunk)
                    if derived and key_of(derived) != key_of(doc_title):
                        hierarchy_path = f"{doc_title} > {derived}"
                    else:
                        hierarchy_path = doc_title
                    source = "derived_chunk_label"
            record["hierarchy_path"] = hierarchy_path
            record["hierarchy_source"] = source
            out.append(record)
            sources[chunk["chunk_id"]] = source

        # Add the missing definitions chunks for the shahed/isarghar
        # amendment document (source Markdown lines 23-42).
        if doc_id == "all-regulation_amendment-001":
            lines = md_lines_by_doc.get(doc_id, [])
            # Extract lines after "### تعاریف:" until next markdown heading/hr
            start_idx = None
            for idx, line in enumerate(lines):
                if re.match(r"^\s{0,3}#{1,6}\s*تعاریف", line or ""):
                    start_idx = idx + 1
                    break
            if start_idx is not None:
                end_idx = len(lines)
                for idx in range(start_idx, len(lines)):
                    if re.match(r"^\s{0,3}#{1,6}\s+", lines[idx]) or lines[idx].strip() == "---":
                        end_idx = idx
                        break
                block_lines = lines[start_idx:end_idx]
                current_label = None
                current_lines: List[str] = []
                items: List[Tuple[str, List[str]]] = []

                def flush() -> None:
                    nonlocal current_label, current_lines
                    if current_label and current_lines:
                        items.append((current_label, current_lines))
                    current_label = None
                    current_lines = []

                for line in block_lines:
                    stripped = line.strip()
                    if not stripped:
                        continue
                    heading_match = re.match(
                        r"^\s*([\u0600-\u06FF]{1,5})\s*[\)\]]\s*(.+?)(?::|：)\s*(.*)$",
                        stripped,
                    )
                    if heading_match:
                        flush()
                        current_label = (
                            f"{heading_match.group(1)}) {display_clean(heading_match.group(2))}"
                        )
                        rest = display_clean(heading_match.group(3))
                        if rest:
                            current_lines.append(rest)
                    elif current_label:
                        current_lines.append(display_clean(stripped))
                flush()
                template = chunks[0] if chunks else {}
                for item_idx, (label, item_lines) in enumerate(items, start=1):
                    body = "\n".join(item_lines).strip()
                    if not body:
                        continue
                    record = dict(template)
                    record.update(
                        {
                            "chunk_id": f"all-regulation_amendment-001:defs:a{item_idx}",
                            "node_id": f"all-regulation_amendment-001:defs:a{item_idx}",
                            "parent_id": doc_id,
                            "article_no": None,
                            "note_no": None,
                            "clause_no": None,
                            "part": 1,
                            "text": f"{label}: {body}",
                            "token_estimate": max(1, len(body) // 2),
                            "chunk_kind": "section",
                            "doc_id": doc_id,
                            "hierarchy_path": f"{doc_title} > تعاریف > {label}",
                            "hierarchy_source": "definitions_section_extracted",
                        }
                    )
                    out.append(record)
                    sources[record["chunk_id"]] = "definitions_section_extracted"

            # Also recover numbered amendment items present in the Markdown
            # source but absent from the frozen chunk set (e.g. item 16 of
            # the bachelor section and PhD-section notes).
            existing_chunk_keys = [
                key_of(item.get("text") or "") for item in chunks
            ]
            section_counter = 0
            current = None
            items: List[Dict[str, Any]] = []
            for idx, line in enumerate(lines, start=1):
                text = display_clean(line)
                if not text:
                    continue
                if (
                    re.match(r"^\s{0,3}#{1,6}\s+", line)
                    or re.match(
                        r"^(?:آیین|آئین|آيين)\s*نامه\s+(?:تسهیلات\s+آموزشی|آموزشی)",
                        text,
                    )
                ):
                    if current is not None:
                        items.append(current)
                        current = None
                    section_counter += 1
                match = re.match(
                    r"^\s*[-*]?\s*([0-9۰-۹]+)\s*[\.\-–]\s*(.+?)\s*[:：]?\s*$",
                    line,
                )
                if match and "تبصره" in match.group(2):
                    if current is not None:
                        items.append(current)
                    num = int(match.group(1).translate(_PERSIAN_TO_ASCII))
                    current = {
                        "section": section_counter,
                        "number": num,
                        "label": display_clean(match.group(2)).strip(" :："),
                        "line": idx,
                        "body_lines": [],
                    }
                elif current is not None:
                    if line.strip() == "---":
                        items.append(current)
                        current = None
                    else:
                        current["body_lines"].append(text)
                        if len(current["body_lines"]) > 8:
                            items.append(current)
                            current = None
            if current is not None:
                items.append(current)

            template = chunks[0] if chunks else {}
            for item in items:
                label_key = key_of(item["label"])
                if not label_key:
                    continue
                if any(
                    existing.startswith(label_key)
                    for existing in existing_chunk_keys
                ):
                    continue
                body = "\n".join(item["body_lines"]).strip()
                parent_section = find_section_parent(
                    lines, item["line"], doc_title
                )
                parts = [doc_title]
                if parent_section:
                    parts.append(parent_section)
                parts.append(f"{fa_int(item['number'])} - {item['label']}")
                text = (
                    f"{item['label']}: {body}"
                    if body
                    else item["label"]
                )
                article_match = re.search(
                    r"ماده\s*([0-9۰-۹]+)", item["label"]
                )
                article_no = (
                    int(article_match.group(1).translate(_PERSIAN_TO_ASCII))
                    if article_match
                    else None
                )
                record = dict(template)
                record.update(
                    {
                        "chunk_id": (
                            f"{doc_id}:src{item['section']}i{item['number']}"
                        ),
                        "node_id": (
                            f"{doc_id}:src{item['section']}i{item['number']}"
                        ),
                        "parent_id": doc_id,
                        "article_no": article_no,
                        "note_no": None,
                        "clause_no": None,
                        "part": 1,
                        "text": text,
                        "token_estimate": max(1, len(text) // 2),
                        "chunk_kind": "amendment",
                        "doc_id": doc_id,
                        "hierarchy_path": " > ".join(parts),
                        "hierarchy_source": "amendment_missing_source_item",
                    }
                )
                out.append(record)
                sources[record["chunk_id"]] = "amendment_missing_source_item"
    return out, sources


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--base-chunks", type=Path, default=BASE_CHUNKS)
    parser.add_argument("--articles", type=Path, default=ARTICLES)
    parser.add_argument("--md-root", type=Path, default=MD_ROOT)
    parser.add_argument("--out-base", type=Path, default=OUT_BASE)
    parser.add_argument("--out-table", type=Path, default=OUT_TABLE)
    args = parser.parse_args(argv)

    manifest_rows = list(
        csv.DictReader(args.manifest.open(encoding="utf-8-sig"))
    )
    manifest = {row["doc_id"]: row for row in manifest_rows}
    articles = {row["doc_id"]: row for row in load_jsonl(args.articles)}
    base_chunks = load_jsonl(args.base_chunks)

    templates: Dict[str, Dict[str, Any]] = {}
    for chunk in base_chunks:
        templates.setdefault(chunk["doc_id"], chunk)

    md_lines_by_doc: Dict[str, List[str]] = {}
    tables_by_doc: Dict[str, List[Dict[str, Any]]] = {}
    for row in manifest_rows:
        doc_id = row["doc_id"]
        md_rel = row.get("md_path") or ""
        md_path = args.md_root / md_rel if md_rel else None
        lines = read_md_lines(md_path) if md_path else []
        md_lines_by_doc[doc_id] = lines
        tables_by_doc[doc_id] = build_table_model(doc_id, row, lines)

    table_chunks_by_doc: Dict[str, List[Dict[str, Any]]] = {}
    all_table_chunks: List[Dict[str, Any]] = []
    for row in manifest_rows:
        doc_id = row["doc_id"]
        if not tables_by_doc.get(doc_id):
            continue
        template = templates.get(doc_id)
        if not template:
            continue
        chunks = table_chunks_for_doc(
            doc_id, row, tables_by_doc[doc_id], template
        )
        table_chunks_by_doc[doc_id] = chunks
        all_table_chunks.extend(chunks)

    base_v3, hierarchy_sources = build_base_v3(
        manifest,
        articles,
        base_chunks,
        tables_by_doc,
        table_chunks_by_doc,
        md_lines_by_doc,
    )

    # Integrity checks before writing.
    base_ids = [row["chunk_id"] for row in base_v3]
    table_ids = [row["chunk_id"] for row in base_v3] + [
        row["chunk_id"] for row in all_table_chunks
    ]
    if len(base_ids) != len(set(base_ids)):
        raise SystemExit("duplicate chunk_id in base v3")
    if len(table_ids) != len(set(table_ids)):
        raise SystemExit("duplicate chunk_id in table v2")
    if any(not str(row.get("hierarchy_path") or "").strip() for row in base_v3):
        raise SystemExit("empty hierarchy_path in base v3")
    if any(not str(row.get("hierarchy_path") or "").strip() for row in all_table_chunks):
        raise SystemExit("empty hierarchy_path in table chunks")
    if any(not str(row.get("text") or "").strip() for row in table_ids and base_v3 + all_table_chunks):
        raise SystemExit("empty text in output corpus")

    write_jsonl(args.out_base, base_v3)
    combined = base_v3 + all_table_chunks
    write_jsonl(args.out_table, combined)

    base_stats = {
        "base_chunks_input": len(base_chunks),
        "base_chunks_output": len(base_v3),
        "added_definitions_chunks": len(base_v3) - len(base_chunks),
        "hierarchy_path_present": sum(
            1 for row in base_v3 if str(row.get("hierarchy_path") or "").strip()
        ),
        "hierarchy_source_counts": {
            key: sum(1 for value in hierarchy_sources.values() if value == key)
            for key in sorted(set(hierarchy_sources.values()))
        },
        "docs_with_tables": len(table_chunks_by_doc),
        "table_chunks": len(all_table_chunks),
        "table_layout_counts": {
            key: sum(
                1 for row in all_table_chunks if row.get("table_layout") == key
            )
            for key in sorted({row.get("table_layout") for row in all_table_chunks})
        },
        "combined_chunks": len(combined),
        "output": str(args.out_base),
        "sha256": sha256_file(args.out_base),
    }
    table_stats = {
        "base_chunks": len(base_v3),
        "table_chunks": len(all_table_chunks),
        "total_chunks": len(combined),
        "output": str(args.out_table),
        "sha256": sha256_file(args.out_table),
    }
    args.out_base.parent.mkdir(parents=True, exist_ok=True)
    args.out_table.parent.mkdir(parents=True, exist_ok=True)
    (args.out_base.parent / "stats.json").write_text(
        json.dumps(base_stats, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (args.out_table.parent / "stats.json").write_text(
        json.dumps(table_stats, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"base": base_stats, "table": table_stats}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
