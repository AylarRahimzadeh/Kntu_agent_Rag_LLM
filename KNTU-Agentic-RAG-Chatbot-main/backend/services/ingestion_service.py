"""
Ingestion job management, structure tree preview, and publishing service (Phase 14).
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config import UPLOAD_DIR
from fastapi import HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from models import Document, IngestionJob
from sqlalchemy.orm import Session

from services import document_service, gemini_converter, rag_remote
from services import regulation_metadata as regmeta
from services.table_layout import looks_like_table, split_content_with_tables

logger = logging.getLogger(__name__)

INGESTION_DIR = UPLOAD_DIR / "ingestion"

# Heading regex: 1-8 # characters followed by whitespace and title
_HEADING_RE = re.compile(r"^(#{1,8})\s+(.+)$")
# Front-matter is only a LEADING block. AnchoringWithout MULTILINE^, the
# pattern would otherwise match a pair of `---` separators ANYWHERE in the
# body (e.g. horizontal rules around letterhead blocks) and silently delete
# the content between them. Verified defect: a `…---…` pair removed legal
# article text from the preview tree.
_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)

# Markdown table rows: a pipe-delimited row, and the `|---|:--:|` separator.
_TABLE_ROW_RE = re.compile(r"^\s*\|.+\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|[-:\s|]+\|\s*$")


def _is_table_row(line: str) -> bool:
    return bool(_TABLE_ROW_RE.match(line))


def _is_table_sep(line: str) -> bool:
    return bool(_TABLE_SEP_RE.match(line))


def _table_title(table_lines: List[str]) -> str:
    """Title for a Table node, derived from its header row."""
    if not table_lines:
        return "جدول"
    header = table_lines[0].strip().strip("|")
    labels = [cell.strip() for cell in header.split("|") if cell.strip()]
    if labels:
        return "جدول: " + " / ".join(labels[:3])
    return "جدول"


def _split_table_cells(row: str) -> List[str]:
    """Split a Markdown table row into cells, honouring escaped ``\\|``."""
    text = row.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]

    cells: List[str] = []
    buffer: List[str] = []
    escaped = False
    for char in text:
        if escaped:
            buffer.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
            buffer.append(char)
        elif char == "|":
            cells.append("".join(buffer).strip())
            buffer = []
        else:
            buffer.append(char)
    cells.append("".join(buffer).strip())
    return cells


def _table_payload(table_lines: List[str]) -> Dict[str, Any]:
    """Structured header/rows for the review UI.

    The preview API is the single source of truth: the officer UI must not have
    to re-parse Markdown (and get escaped pipes or missing cells wrong).
    """
    if not table_lines:
        return {"headers": [], "rows": [], "column_count": 0, "row_count": 0}

    headers = _split_table_cells(table_lines[0])
    start = 2 if len(table_lines) > 1 and _is_table_sep(table_lines[1]) else 1
    rows: List[List[str]] = []
    for line in table_lines[start:]:
        if _is_table_sep(line):
            continue
        cells = _split_table_cells(line)
        if not any(cell.strip() for cell in cells):
            continue
        rows.append(cells)

    width = max([len(headers), *(len(row) for row in rows)]) if rows else len(headers)
    headers = headers + [""] * (width - len(headers))
    rows = [row + [""] * (width - len(row)) for row in rows]
    return {
        "headers": headers,
        "rows": rows,
        "column_count": width,
        "row_count": len(rows),
    }


# ---------------------------------------------------------------------------
# Conservative legal heading classification (structure-aware MVP).
#
# Rules are matched against the HEADING TITLE only, never against body text,
# and every rule anchors on the legal keyword: a title that merely *contains*
# the word "ماده" somewhere (e.g. «فهرست مواد قانونی») is not an Article.
# Anything unmatched stays type=None (generic heading) — no guessing.
# ---------------------------------------------------------------------------

# Article: starts with ماده + Persian/Arabic/Latin digits (optionally dotted
# compound numbering like ۴-۲), then anything. The keyword must be at the
# start so «در اجرای ماده ۵» is NOT classified as an article heading.
_ARTICLE_RE = re.compile(
    r"^ماده\s+([0-9۰-۹٠-٩]+(?:\s*[-–/]\s*[0-9۰-۹٠-٩]+)?)"
)

# Note: starts with تبصره + optional number. An unnumbered «تبصره» (the common
# single-note case) still matches via the optional group.
_NOTE_RE = re.compile(r"^تبصره\s*(?:([0-9۰-۹٠-٩]+))?")

# Clause (بند): the keyword starts the title, followed by the clause marker —
# Persian/Arabic digit, or a Persian letter, or Latin letter, optionally
# wrapped in parens/brackets/dashes.
# Clause marker characters: ASCII/Persian/Arabic digits, Persian or Arabic
# letters (incl. پ چ ژ گ), or Latin letters.
_CLAUSE_MARKER = r"[0-9۰-۹٠-٩ء-يٰ-ەA-Za-z]"

_CLAUSE_RE = re.compile(
    r"^بند\s*[-–(\[]?\s*(" + _CLAUSE_MARKER + r")\s*[-–)\]]?"
)

# Subclause (جزء): same shape as clause markers.
_SUBCLAUSE_RE = re.compile(
    r"^جزء\s*[-–(\[]?\s*(" + _CLAUSE_MARKER + r")\s*[-–)\]]?"
)

# Chapter (فصل) and section (بخش): keyword at the start of the title.
_CHAPTER_RE = re.compile(r"^فصل\s")
_SECTION_RE = re.compile(r"^بخش\s")

# ---------------------------------------------------------------------------
# Plain/bold TEXT-line legal markers (structure-aware MVP).
#
# Evidence rule: the marker must START the logical line after stripping an
# optional bold wrapper and list/heading decorations. A MID-SENTENCE word like
# «… ماده ۲ قانون …» never matches, because the regex requires the marker at
# the beginning of the line — inline cross-references therefore never become
# article nodes.
#
# Digit classes: Persian-Indic ۰-۹, Arabic-Indic ٠-٩, and ASCII 0-9, so
# «ماده ۱», «ماده 1» and «منابع ماده ۱0» mixtures all normalize.
# ---------------------------------------------------------------------------

_ARTICLE_TEXT_RE = re.compile(
    r"^(?:\*\*)?\s*ماده\s+([0-9۰-۹٠-٩]+(?:\s*[-–/]\s*[0-9۰-۹٠-٩]+)?)"
)
_NOTE_TEXT_RE = re.compile(r"^(?:\*\*)?\s*تبصره\s*(?:([0-9۰-۹٠-٩]+))?")

# Lettered section label: Persian letter label + dash separator, optionally bold.
# Only «الف- ...» / «ب- ...» / «الف - ...» shapes, NOT a standalone «الف» —
# the bare letter is too weak evidence on its own. The label set is the Persian
# abjad ordinal spans used in legal paragraphing (الف, ب, ت, ث …), written with
# or without trailing letters (e.g. «الف» is 3 letters, «ب» is 1).
_LETTER = (
    r"[ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی]{1,3}"
)
_LETTER_SECTION_TEXT_RE = re.compile(
    r"^(?:\*\*)?\s*(" + _LETTER + r")\s*[-–]\s*(\S.*)$"
)

def _strip_bold_wrapper(text: str) -> str:
    """Remove one-level Markdown bold markers from the line ends."""
    t = text.strip()
    if t.startswith("**") and t.endswith("**") and len(t) >= 4:
        return t[2:-2].strip()
    return t

LEGAL_TYPES = {
    "chapter": "فصل",
    "section": "بخش",
    "article": "ماده",
    "note": "تبصره",
    "clause": "بند",
    "subclause": "جزء",
}

# Persian-Indic / Arabic-Indic digits → ASCII, for the numeric sequence checks.
_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _legal_number_to_int(raw_number: str) -> Optional[int]:
    """Convert a plain digit run into an int, or None for anything else."""
    ascii_digits = raw_number.translate(_DIGIT_MAP)
    if ascii_digits and ascii_digits.isdigit():
        return int(ascii_digits)
    return None


def classify_legal_text_line(line: str) -> Optional[Tuple[str, Optional[str], str]]:
    """Classify a NON-HEADING source line into a legal element if its *start*
    carries an unambiguous Persian legal marker.

    Applies to plain and bold `ماده ۱` / `تبصره ۱` lines that appear as ordinary
    paragraphs in the converted Markdown (seen in real converted PDFs). Keeps
    the classification purely textual and line-initial: cross-references such as
    «… ماده ۲ قانون …» appearing mid-sentence never match, so they cannot create
    false article nodes.

    Returns (kind, number, confidence) where kind ∈ {"article", "note"} or None
    when the line is ordinary body text. Number is returned verbatim (Persian or
    ASCII digits preserved) — canonicalization happens at the call site.
    """
    t = _strip_bold_wrapper(line)
    match = _ARTICLE_TEXT_RE.match(t)
    if match:
        number = match.group(1)
        confidence = "high" if _legal_number_to_int(number) is not None else "low"
        return ("article", number, confidence)
    match = _NOTE_TEXT_RE.match(t)
    if match:
        number = match.group(1)
        # Unnumbered single-note «تبصره» is accepted but flagged moderate.
        return ("note", number, "high" if number else "low")
    return None


def classify_legal_lettered_section(line: str) -> Optional[Tuple[str, str]]:
    """Classify a *lettered-section* label like «الف- دوره کارشناسی…».

    Conservative: only fires when a single Persian letter is followed by a dash
    and then a continuation, optionally bold-wrapped. Returns (letter, rest).
    Call sites MUST additionally check that structural context supports the
    classification (e.g. the open parent is an article) before creating a node.
    """
    t = _strip_bold_wrapper(line)
    match = _LETTER_SECTION_TEXT_RE.match(t)
    if match:
        return (match.group(1), match.group(2).strip())
    return None


def classify_legal_heading(title: str) -> Tuple[Optional[str], Optional[str], str]:
    """Classify a heading title into (legal_type, legal_number, confidence).

    Returns legal_type=None when nothing matches conservatively. confidence is
    "high" when both the keyword and the number form matched; "low" when the
    keyword matched but the number is missing or irregular — the ambiguity is
    reported to the admin, never resolved by guessing.
    """
    title = (title or "").strip()
    if not title:
        return None, None, "high"

    # Longest/most specific keywords first so «تبصره» inside «ماده ۵ - تبصره»
    # style titles cannot shadow a cleaner match, and so a "ماده" that is
    # followed by "تبصره" content is judged on its own leading keyword.
    match = _NOTE_RE.match(title)
    if match:
        number = match.group(1)
        return ("note", number, "high" if number else "low")

    match = _ARTICLE_RE.match(title)
    if match:
        number = match.group(1)
        # Compound numbering like ۴-۲ is kept verbatim in legal_number but the
        # confidence drops: the parent order it implies is not a fact here.
        confidence = "high" if _legal_number_to_int(number) is not None else "low"
        return ("article", number, confidence)

    match = _SUBCLAUSE_RE.match(title)
    if match:
        return ("subclause", match.group(1), "high")

    match = _CLAUSE_RE.match(title)
    if match:
        return ("clause", match.group(1), "high")

    match = _CHAPTER_RE.match(title)
    if match:
        return ("chapter", None, "high")

    match = _SECTION_RE.match(title)
    if match:
        return ("section", None, "high")

    return None, None, "high"

LEVEL_NAMES = {
    1: "Document",
    2: "Section",
    3: "SubSection",
    4: "Division",
    5: "SubDivision",
    6: "Part",
    7: "Segment",
    8: "Item",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _prepare_body(markdown: str) -> Tuple[str, str, str, str]:
    """Split a Markdown document into (frontmatter, leading_ws, body, trailing_ws).

    ``parse_structure_and_chunks`` works on the stripped *body* only, so line
    numbers reported by the preview are body-relative.  Node edit/delete needs
    the exact same body to turn those line numbers back into source offsets;
    this helper is the single source of truth for that split.
    """
    match = _FRONTMATTER_RE.match(markdown)
    prefix = markdown[: match.end()] if match else ""
    rest = markdown[match.end() :] if match else markdown
    body = rest.strip()
    if not body:
        return prefix, rest, "", ""
    leading = rest[: len(rest) - len(rest.lstrip())]
    trailing = rest[len(rest.rstrip()) :]
    return prefix, leading, body, trailing


def _rebuild_markdown(markdown: str, body_lines: List[str]) -> str:
    prefix, leading, _body, trailing = _prepare_body(markdown)
    return f"{prefix}{leading}{chr(10).join(body_lines)}{trailing}"


def _line_ranges(line_numbers: List[int]) -> List[List[int]]:
    """Collapse sorted 1-based line numbers into inclusive [start, end] ranges."""
    ranges: List[List[int]] = []
    for line_number in line_numbers:
        if ranges and line_number == ranges[-1][1] + 1:
            ranges[-1][1] = line_number
        else:
            ranges.append([line_number, line_number])
    return ranges


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // 4)


def _preview_excerpt(text: str, limit: int = 240) -> str:
    """Short, line-boundary-safe excerpt for the preview card.

    Truncating a table mid-row would make the preview look like the very bug we
    fixed, so cut on the last complete line that fits.
    """
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if "\n" in cut:
        cut = cut.rsplit("\n", 1)[0]
    return cut + "\n..."


def ensure_job_dir(job_id: int) -> Path:
    job_path = INGESTION_DIR / f"job_{job_id}"
    job_path.mkdir(parents=True, exist_ok=True)
    return job_path


async def create_ingestion_job(file: UploadFile, username: str, db: Session) -> IngestionJob:
    """Create an ingestion job from an uploaded PDF, run conversion, and store artifacts.

    Conversion is performed by the Gemini-backed converter
    (:mod:`services.gemini_converter`) — the engine for every upload. A
    validation failure or an upstream/configuration error surfaces as an
    ``HTTPException`` with a Persian ``detail`` (413/400/429/502/503/504), which
    the router passes through to the client unchanged.
    """
    pdf_bytes = await file.read()

    # Validate before any Gemini call so a bad upload is rejected immediately
    # and never spends quota. Raises HTTPException with the right status.
    gemini_converter.validate_pdf(pdf_bytes, file.filename)

    # 1. Create initial job record in CREATED status
    job = IngestionJob(
        created_by=username,
        original_filename=file.filename or "regulation.pdf",
        status="CREATED",
        current_step=1,
        pdf_path="",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    job_dir = ensure_job_dir(job.id)
    pdf_dest = job_dir / "original.pdf"
    pdf_dest.write_bytes(pdf_bytes)
    job.pdf_path = str(pdf_dest)

    try:
        # 2. Run PDF to Markdown conversion via Gemini
        result = await gemini_converter.convert_pdf_to_markdown_gemini(
            pdf_bytes, job.original_filename
        )
        raw_md = result["markdown"]
        raw_md_bytes = raw_md.encode("utf-8")

        raw_md_dest = job_dir / "raw.md"
        raw_md_dest.write_bytes(raw_md_bytes)

        job.raw_md_path = str(raw_md_dest)
        job.md_sha256 = _sha256(raw_md_bytes)

        # Auto-extract advisory regulation metadata (year/date/title/issuer).
        # The officer confirms or edits it in step 2; nothing is blocked.
        candidates = regmeta.extract_candidates(raw_md, job.original_filename)
        regmeta.apply_metadata_to_object(job, candidates["suggested"])
        job.metadata_confirmed = False

        job.status = "CONVERTED"
        job.current_step = 2
        db.commit()
        db.refresh(job)
    except Exception as exc:
        job.status = "FAILED"
        job.error = f"خطا در تبدیل PDF به مارک‌داون: {exc}"
        db.commit()
        db.refresh(job)
        raise

    return job


def get_job(job_id: int, db: Session) -> IngestionJob:
    job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="عملیات بارگذاری موردنظر یافت نشد")
    return job


def list_jobs(username: Optional[str], db: Session) -> List[IngestionJob]:
    query = db.query(IngestionJob)
    if username:
        query = query.filter(IngestionJob.created_by == username)
    return query.order_by(IngestionJob.created_at.desc()).all()


def cancel_job(job_id: int, db: Session) -> IngestionJob:
    job = get_job(job_id, db)
    job.status = "CANCELLED"
    db.commit()
    db.refresh(job)
    return job


def update_job_markdown(job_id: int, markdown: str, db: Session) -> IngestionJob:
    """Save user-edited markdown during the review step (Phase 14.8 P2 extra)."""
    job = get_job(job_id, db)
    job_dir = ensure_job_dir(job.id)
    approved_path = job_dir / "approved.md"

    md_bytes = markdown.encode("utf-8")
    approved_path.write_bytes(md_bytes)

    job.approved_md_path = str(approved_path)
    job.md_sha256 = _sha256(md_bytes)
    job.status = "REVIEWING"
    job.current_step = 2

    # If the officer edited the YAML front-matter directly in the Markdown
    # editor, mirror the canonical fields back onto the job row.
    frontmatter = regmeta.parse_frontmatter(markdown)
    if regmeta.has_meaningful_metadata(frontmatter):
        regmeta.apply_metadata_to_object(job, frontmatter)

    db.commit()
    db.refresh(job)
    return job


def update_job_metadata(
    job_id: int, payload: Dict[str, Any], db: Session
) -> Dict[str, Any]:
    """Confirm/edit the regulation identity card and materialise it as front-matter."""
    job = get_job(job_id, db)
    metadata = regmeta.validate_metadata(payload)
    if not metadata.get("source_filename"):
        metadata["source_filename"] = job.original_filename

    markdown = _read_job_markdown(job)
    updated = regmeta.upsert_frontmatter(markdown, metadata)
    update_job_markdown(job.id, updated, db)

    # update_job_markdown() re-reads front-matter from the saved file, so the
    # job row is already in sync; mark the explicit officer confirmation.
    job = get_job(job_id, db)
    regmeta.apply_metadata_to_object(job, metadata)
    job.metadata_confirmed = True
    job.status = "REVIEWING"
    job.current_step = 2
    db.commit()
    db.refresh(job)
    return get_job_preview(job.id, db)


def _read_job_markdown(job: IngestionJob) -> str:
    path_to_read = job.approved_md_path or job.raw_md_path
    if not path_to_read or not Path(path_to_read).exists():
        raise HTTPException(status_code=404, detail="فایل مارک‌داون مربوط به این درخواست یافت نشد")
    return Path(path_to_read).read_text(encoding="utf-8")


def parse_structure_and_chunks(markdown: str, doc_id: str = "doc") -> Dict[str, Any]:
    """Parse Markdown into a hierarchy tree, extract notes, chunks, and detect warnings."""
    # Strip YAML frontmatter (shared with the node edit/delete path so the
    # reported source_line values always index the same body text).
    _frontmatter, _leading, body, _trailing = _prepare_body(markdown)

    lines = body.splitlines()
    nodes: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    root_node: Dict[str, Any] = {
        "id": f"{doc_id}-root",
        "title": "سند",
        "type": "Document",
        "depth": 1,
        "heading_level": None,
        "legal_source": None,
        "is_note": False,
        "legal_type": None,
        "legal_number": None,
        "confidence": "high",
        "warnings": [],
        "content": "",
        "direct_tokens": 0,
        "breadcrumb": "سند",
        "children": [],
        "chunks": [],
        "source_line": 1,
        "content_ranges": [],
    }

    # Stack of (depth, node_dict)
    stack: List[Tuple[int, Dict[str, Any]]] = [(1, root_node)]
    # (stripped text, 1-based source line) — line numbers are needed so the
    # admin's per-node edit can replace exactly the right block in the source.
    content_lines: List[Tuple[str, int]] = []
    counter = 1
    last_depth = 1

    articles_count = 0
    notes_count = 0
    total_headings = 0
    # Count of plain/bold text lines promoted to structural marker nodes
    # (article/note/lettered-section). These lines are NOT body content and
    # NOT headings; the coverage equation must account for them explicitly.
    total_marker_lines = 0

    def flush_content():
        # Append rather than overwrite: a node's body can be interrupted by a
        # first-class table node, and the prose that follows the table still
        # belongs to the same enclosing node.
        if stack and content_lines:
            curr = stack[-1][1]
            text = "\n".join(t for t, _ in content_lines).strip()
            if text:
                existing = curr.get("content") or ""
                curr["content"] = f"{existing}\n{text}".strip() if existing else text
                curr["direct_tokens"] = _estimate_tokens(curr["content"])
                curr.setdefault("content_ranges", []).extend(
                    _line_ranges([line_number for _, line_number in content_lines])
                )
            content_lines.clear()

    skip_remaining = 0
    for lineno, line in enumerate(lines, start=1):
        if skip_remaining:
            skip_remaining -= 1
            continue

        match = _HEADING_RE.match(line.strip())
        if match:
            total_headings += 1
            flush_content()
            hashes, title = match.groups()
            depth = len(hashes)
            title = title.strip()

            # Warning check: level jump (e.g. H2 directly to H4)
            if depth > last_depth + 1 and last_depth > 1:
                warnings.append({
                    "type": "level_jump",
                    "message": f"پرش سطح سرتیتر از H{last_depth} به H{depth} در «{title}»",
                    "title": title,
                    "depth": depth,
                })
            last_depth = depth

            # Conservative legal classification of this heading. Keyword-level
            # counting above stays as-is for the summary KPIs; the per-node
            # legal_type/confidence come from the anchored rules below.
            legal_type, legal_number, legal_confidence = classify_legal_heading(title)
            is_note = legal_type == "note"
            is_article = legal_type == "article"
            if is_note:
                notes_count += 1
            if is_article:
                articles_count += 1

            node_warnings: List[Dict[str, Any]] = []
            if legal_confidence == "low":
                node_warnings.append({
                    "type": "legal_type_uncertain",
                    "message": f"نوع عنصر حقوقی «{title}» با اطمینان کامل تشخیص داده نشد؛ لطفاً بازبینی کنید.",
                    "line": lineno,
                    "excerpt": title[:60],
                })

            node_id = f"{doc_id}-node-{counter:04d}"
            counter += 1

            # Pop stack until top depth is strictly less than this heading depth
            while len(stack) > 1 and stack[-1][0] >= depth:
                stack.pop()

            parent = stack[-1][1]
            breadcrumb = f"{parent['breadcrumb']} > {title}" if parent['breadcrumb'] else title

            node_type = LEVEL_NAMES.get(depth, "Item")
            new_node: Dict[str, Any] = {
                "id": node_id,
                "title": title,
                "type": node_type,
                "depth": depth,
                "heading_level": depth,   # source fact: the Markdown ATX level
                "is_note": is_note,
                "is_article": is_article,
                "legal_type": legal_type,
                "legal_number": legal_number,
                "confidence": legal_confidence,
                "warnings": node_warnings,
                "content": "",
                "direct_tokens": 0,
                "breadcrumb": breadcrumb,
                "children": [],
                "chunks": [],
                "source_line": lineno,
                "content_ranges": [],
            }

            parent["children"].append(new_node)
            nodes.append(new_node)
            stack.append((depth, new_node))
        else:
            # -------------------------------------------------------------
            # Atomic Markdown table block → first-class Table node.
            #
            # A table row followed by a separator row starts a table.  The
            # whole block becomes its own leaf node (type "Table") instead of
            # being merged into the enclosing article's text, so the admin can
            # select it in the tree, it no longer inflates the article chunk,
            # and the chunk simulation can split it row-wise with a repeated
            # header.  The table node is NOT pushed onto the stack: body lines
            # after the table still belong to the enclosing node.
            # -------------------------------------------------------------
            if _is_table_row(line) and lineno < len(lines) and _is_table_sep(lines[lineno]):
                table_lines = [line]
                j = lineno  # 0-based index of the next source line
                while j < len(lines) and (_is_table_row(lines[j]) or _is_table_sep(lines[j])):
                    table_lines.append(lines[j])
                    j += 1
                skip_remaining = j - lineno

                flush_content()
                parent = stack[-1][1]
                depth = parent["depth"] + 1
                title = _table_title(table_lines)
                node_id = f"{doc_id}-node-{counter:04d}"
                counter += 1
                table_text = "\n".join(table_lines)
                table_node = {
                    "id": node_id,
                    "title": title,
                    "type": "Table",
                    "depth": depth,
                    "heading_level": None,
                    "is_note": False,
                    "is_article": False,
                    "is_table": True,
                    "legal_type": None,
                    "legal_number": None,
                    "legal_source": "table",
                    "confidence": "high",
                    "warnings": [],
                    "content": table_text,
                    "table": _table_payload(table_lines),
                    "direct_tokens": _estimate_tokens(table_text),
                    "breadcrumb": f"{parent['breadcrumb']} > {title}",
                    "children": [],
                    "chunks": [],
                    "source_line": lineno,
                    "source_end_line": lineno + len(table_lines) - 1,
                    "content_ranges": [[lineno, lineno + len(table_lines) - 1]],
                }
                parent["children"].append(table_node)
                nodes.append(table_node)
                continue

            # -------------------------------------------------------------
            # Non-heading line: conservative legal-marker recognition.
            #
            # A plain/bold `ماده ۱` line is treated as an article node if and
            # only if the marker starts the line (inline cross-references are
            # therefore never promoted). Numbering is *never* required to be
            # sequential — out-of-order / repeated / missing numbers yield a
            # warning but never change the classification.
            # -------------------------------------------------------------
            text_kind = classify_legal_text_line(line.strip()) if line.strip() else None
            if text_kind and text_kind[0] == "article":
                flush_content()
                total_marker_lines += 1
                kind, number, conf = text_kind
                title_full = _strip_bold_wrapper(line.strip())
                node_warnings: List[Dict[str, Any]] = []
                if conf == "low":
                    node_warnings.append({
                        "type": "legal_type_uncertain",
                        "message": f"نوع عنصر حقوقی «{title_full}» با اطمینان کامل تشخیص داده نشد؛ لطفاً بازبینی کنید.",
                        "line": lineno,
                        "excerpt": title_full[:60],
                    })
                # Depth 2 (same as `## ماده`)'s LEVEL_NAMES mapping) keeps the
                # inferred depth consistent with the existing ATX article path.
                inferred_depth = 2
                while len(stack) > 1 and stack[-1][0] >= inferred_depth:
                    stack.pop()
                parent = stack[-1][1]
                breadcrumb = f"{parent['breadcrumb']} > {title_full}" if parent['breadcrumb'] else title_full
                node_id = f"{doc_id}-node-{counter:04d}"
                counter += 1
                articles_count += 1
                new_node = {
                    "id": node_id,
                    "title": title_full,
                    "type": LEVEL_NAMES.get(inferred_depth, "Item"),
                    "depth": inferred_depth,
                    "heading_level": None,   # source fact: NOT an ATX heading
                    "is_note": False,
                    "is_article": True,
                    "legal_type": "article",
                    "legal_number": number,
                    "legal_source": "text_line",   # inference provenance
                    "confidence": conf,
                    "warnings": node_warnings,
                    "content": "",
                    "direct_tokens": 0,
                    "breadcrumb": breadcrumb,
                    "children": [],
                    "chunks": [],
                    "source_line": lineno,
                    "content_ranges": [],
                }
                parent["children"].append(new_node)
                nodes.append(new_node)
                stack.append((inferred_depth, new_node))
            elif text_kind and text_kind[0] == "note":
                flush_content()
                total_marker_lines += 1
                kind, number, conf = text_kind
                title_full = _strip_bold_wrapper(line.strip())
                # A note attaches to the nearest NON-note ancestor (the article
                # or lettered clause it belongs to) at that ancestor's depth + 1.
                #
                # Rationale: consecutive «تبصره» lines under one article are
                # SIBLINGS, not a chain. The previous implementation used the
                # open stack top as parent, so note N+1 became a child of note N
                # and breadcrumbs drifted (ماده ۸ > تبصره > تبصره ۱ > ...).
                # Deeply nested sub-notes are therefore not inferred here; this
                # matches the corpus convention (a document's «N ماده و M تبصره»
                # count treats every تبصره as a direct child of its article).
                ancestor_index = len(stack) - 1
                while ancestor_index > 0 and stack[ancestor_index][1].get("legal_type") == "note":
                    ancestor_index -= 1
                inferred_depth = stack[ancestor_index][1]["depth"] + 1
                while len(stack) > ancestor_index + 1:
                    stack.pop()
                parent = stack[-1][1]
                breadcrumb = f"{parent['breadcrumb']} > {title_full}" if parent['breadcrumb'] else title_full
                node_id = f"{doc_id}-node-{counter:04d}"
                counter += 1
                notes_count += 1
                node_warnings = []
                if conf == "low":
                    node_warnings.append({
                        "type": "legal_type_uncertain",
                        "message": f"نوع عنصر حقوقی «{title_full}» با اطمینان کامل تشخیص داده نشد؛ لطفاً بازبینی کنید.",
                        "line": lineno,
                        "excerpt": title_full[:60],
                    })
                if not any(p.get("legal_type") == "article" for _, p in stack):
                    node_warnings.append({
                        "type": "note_without_article_parent",
                        "message": f"«{title_full}» زیر یک ماده قرار ندارد؛ رابطه آن با ماده مربوط نیاز به بازبینی دارد.",
                        "line": lineno,
                        "excerpt": title_full[:60],
                    })
                new_node = {
                    "id": node_id,
                    "title": title_full,
                    "type": LEVEL_NAMES.get(inferred_depth, "Item"),
                    "depth": inferred_depth,
                    "heading_level": None,
                    "is_note": True,
                    "is_article": False,
                    "legal_type": "note",
                    "legal_number": number,
                    "legal_source": "text_line",
                    "confidence": conf,
                    "warnings": node_warnings,
                    "content": "",
                    "direct_tokens": 0,
                    "breadcrumb": breadcrumb,
                    "children": [],
                    "chunks": [],
                    "source_line": lineno,
                    "content_ranges": [],
                }
                parent["children"].append(new_node)
                nodes.append(new_node)
                stack.append((inferred_depth, new_node))
            else:
                lettered = None
                stripped_line = line.strip()
                if stripped_line:
                    # Lettered section «الف- ...» is accepted as a legal node
                    # only when structural context supports it: the open node
                    # is an article (or a note/clause inside one) — per spec
                    # we do NOT duplicate it under preamble when context says
                    # otherwise.
                    parent = stack[-1][1]
                    in_article_context = any(
                        p.get("legal_type") == "article" for _, p in stack
                    )
                    lettered = classify_legal_lettered_section(stripped_line) \
                        if in_article_context else None
                if lettered:
                    letter, rest = lettered
                    flush_content()
                    total_marker_lines += 1
                    display = f"{letter}- {rest}".strip()
                    parent = stack[-1][1]
                    inferred_depth = parent["depth"] + 1
                    while len(stack) > 1 and stack[-1][0] >= inferred_depth:
                        stack.pop()
                    parent = stack[-1][1]
                    breadcrumb = f"{parent['breadcrumb']} > {display}" if parent['breadcrumb'] else display
                    node_id = f"{doc_id}-node-{counter:04d}"
                    counter += 1
                    new_node = {
                        "id": node_id,
                        "title": display,
                        "type": LEVEL_NAMES.get(inferred_depth, "Item"),
                        "depth": inferred_depth,
                        "heading_level": None,
                        "is_note": False,
                        "is_article": False,
                        "legal_type": "lettered_section",
                        "legal_number": letter,
                        "legal_source": "text_line",
                        "confidence": "high",
                        "warnings": [],
                        "content": "",
                        "direct_tokens": 0,
                        "breadcrumb": breadcrumb,
                        "children": [],
                        "chunks": [],
                        "source_line": lineno,
                        "content_ranges": [],
                    }
                    parent["children"].append(new_node)
                    nodes.append(new_node)
                    stack.append((inferred_depth, new_node))
                else:
                    if line.strip():
                        content_lines.append((line.strip(), lineno))

    flush_content()

    # ------------------------------------------------------------------
    # Conservative relation checks (structure-aware MVP).
    #
    # The heading stack already establishes parent-child from heading
    # nesting — that part is structural fact, not a guess. What we do NOT
    # do: re-parent nodes by number, reorder anything, or treat a missing
    # parent as an error. Every check below only adds a warning.
    # ------------------------------------------------------------------

    def _walk_legal(nodes_list: List[Dict[str, Any]], parents: List[Dict[str, Any]]) -> None:
        for node in nodes_list:
            lt = node.get("legal_type")
            if lt == "note":
                # A note must sit under an Article (or under a chapter/
                # section that itself contains articles). Anything else is
                # reported, never re-parented.
                if not any(p.get("legal_type") == "article" for p in parents):
                    node["warnings"].append({
                        "type": "note_without_article_parent",
                        "message": f"«{node['title']}» زیر یک ماده قرار ندارد؛ رابطه آن با ماده مربوط نیاز به بازبینی دارد.",
                    })
            if lt == "clause":
                if not any(p.get("legal_type") in ("article", "note") for p in parents):
                    node["warnings"].append({
                        "type": "clause_outside_article",
                        "message": f"«{node['title']}» خارج از ماده/تبصره یافت شد؛ رابطه آن نیاز به بازبینی دارد.",
                    })
            if lt == "subclause":
                if not any(p.get("legal_type") == "clause" for p in parents):
                    node["warnings"].append({
                        "type": "subclause_outside_clause",
                        "message": f"«{node['title']}» خارج از بند یافت شد؛ رابطه آن نیاز به بازبینی دارد.",
                    })
            _walk_legal(node.get("children", []), parents + [node])

    _walk_legal(root_node["children"], [root_node])

    # Node-level legal warnings (uncertain type, orphaned note, clause outside
    # article, …) roll up into the summary warning list so the admin banner
    # shows them alongside the document-level checks.
    def _collect_node_warnings(container: Dict[str, Any]) -> None:
        for w in container.get("warnings", []):
            warnings.append(w)
        for child in container.get("children", []):
            _collect_node_warnings(child)

    _collect_node_warnings(root_node)

    # ------------------------------------------------------------------
    # Source spans (needed by per-node edit/delete in the review step).
    #
    # `nodes` is in reading order (pre-order), so a node's span ends right
    # before the next node whose depth is less than or equal to its own — that
    # next node is the first sibling/cousin outside the subtree.  Deleting a
    # span therefore removes the node together with its descendants (e.g. an
    # article and its notes), which is the expected behaviour for a legal
    # element.
    # ------------------------------------------------------------------
    total_body_lines = len(lines)
    for index, node in enumerate(nodes):
        # Table nodes already know their exact span (a table is not pushed on
        # the heading stack, so prose after it belongs to the parent, not to
        # the table — the generic depth rule below would over-extend it).
        if node.get("source_end_line"):
            continue
        start = node.get("source_line") or 1
        end = total_body_lines
        for following in nodes[index + 1 :]:
            if (following.get("depth") or 0) <= (node.get("depth") or 0):
                end = max(start, (following.get("source_line") or start) - 1)
                break
        node["source_end_line"] = end
    root_node["source_line"] = 1
    root_node["source_end_line"] = total_body_lines

    # Article numbering sanity: sequential duplicates/gaps across the whole
    # document (reading order), reported only — numbering is never rewritten.
    article_numbers = [
        _legal_number_to_int(node["legal_number"])
        for node in nodes
        if node.get("legal_type") == "article"
        and _legal_number_to_int(node.get("legal_number") or "") is not None
    ]
    if article_numbers:
        seen = set()
        for num in article_numbers:
            if num in seen:
                warnings.append({
                    "type": "duplicate_article_number",
                    "message": f"شماره ماده {num} بیش از یک بار مشاهده شد؛ شماره‌گذاری مواد را بازبینی کنید.",
                })
            seen.add(num)
        for prev, curr in zip(article_numbers, article_numbers[1:]):
            if curr != prev + 1 and curr > prev:
                warnings.append({
                    "type": "article_number_gap",
                    "message": f"بین ماده {prev} و ماده {curr} فاصله شماره‌گذاری وجود دارد (احتمال مواد شناسایی‌نشده).",
                })

    # ------------------------------------------------------------------
    # Text-coverage check (structure-aware MVP).
    #
    # Guarantees: no source line is dropped, nothing is normalized, and
    # ordinary whitespace/newline differences cannot trigger a false
    # positive. Method: count NON-BLANK source lines before/after
    # front-matter stripping, then recount every source line captured into
    # node content. Heading lines and blank lines are accounted separately.
    # A duplicate heading TITLE in different places is legal (ماده تکراری)،
    # so coverage is line-quantitative, not content-hash based.
    # ------------------------------------------------------------------
    source_lines_total = len(lines)
    source_blank = sum(1 for line in lines if not line.strip())
    source_headings = total_headings  # every heading line becomes a node
    captured_lines = 0

    def _count_captured(node: Dict[str, Any]) -> int:
        count = 0
        if node.get("content"):
            # content stores only non-blank stripped lines (see loop below)
            count += len(node["content"].splitlines())
        for child in node.get("children", []):
            count += _count_captured(child)
        return count

    captured_lines = _count_captured(root_node)

    uncaptured = (
        source_lines_total
        - source_blank
        - source_headings
        - total_marker_lines
        - captured_lines
    )
    if uncaptured > 0:
        warnings.append({
            "type": "text_coverage",
            "message": (
                f"تعداد {uncaptured} خط از متن سند در هیچ گره‌ای قرار نگرفت "
                f"(احتمال خطای پارس). متن اصلی در فایل مارک‌داون حفظ شده است."
            ),
        })

    # Simulate Chunks per node (Adaptive rule logic)
    #
    # Mirrors the engine's table rules (modules/chunking/table_layout.py):
    # a node whose content holds a Markdown table is a standalone chunk and,
    # when oversized, is split BETWEEN rows with the header repeated; prose is
    # packed by lines instead of being cut at an arbitrary character offset.
    PREVIEW_MAX_CHUNK_TOKENS = 512
    total_chunks = 0
    tables_count = 0
    for node in [root_node, *nodes]:
        content = node.get("content", "")
        tokens = node.get("direct_tokens", 0)
        chunks_list = []

        if tokens == 0 and not node.get("children"):
            warnings.append({
                "type": "empty_node",
                "message": f"گره خالی بدون محتوا یا زیرمجموعه در «{node['title']}»",
                "title": node["title"],
                "node_id": node["id"],
            })

        if tokens > 0:
            is_table = looks_like_table(content)
            if is_table:
                tables_count += 1

            if is_table or tokens > PREVIEW_MAX_CHUNK_TOKENS:
                parts = split_content_with_tables(
                    content, PREVIEW_MAX_CHUNK_TOKENS, _estimate_tokens
                )
                rule = "table" if is_table else "split"
                if not is_table:
                    warnings.append({
                        "type": "oversized_node",
                        "message": f"حجم محتوای «{node['title']}» ({tokens} توکن) بیش از سقف ۵۱۲ توکن مدل است و شکسته خواهد شد.",
                        "title": node["title"],
                        "node_id": node["id"],
                    })
                for idx, part in enumerate(parts, 1):
                    chunks_list.append({
                        "chunk_id": f"{node['id']}-c{idx}",
                        "text": _preview_excerpt(part),
                        "token_count": _estimate_tokens(part),
                        "token_count_approximate": True,
                        # A node may mix a table with trailing prose; label each
                        # part by what it actually contains, not by the node.
                        "rule": "table" if looks_like_table(part) else "split",
                        "part": idx,
                        "total_parts": len(parts),
                        "approximate": True,
                    })
                    total_chunks += 1
            else:
                # Normal fit
                rule = "merge" if node.get("is_note") else "normal"
                chunks_list.append({
                    "chunk_id": f"{node['id']}-c1",
                    "text": _preview_excerpt(content),
                    "token_count": tokens,
                    "token_count_approximate": True,
                    "rule": rule,
                    "approximate": True,
                })
                total_chunks += 1

        node["chunks"] = chunks_list

    if total_headings < 3 and articles_count == 0:
        warnings.append({
            "type": "few_headings",
            "message": "تعداد سرتیترها و مواد شناسایی‌شده بسیار کم است (احتمال وجود اسکن بدون متن یا ساختار غیراستاندارد).",
        })

    summary = {
        "total_nodes": len(nodes) + 1,
        "articles_count": articles_count,
        "notes_count": notes_count,
        "chunks_count": total_chunks,
        "tables_count": tables_count,
        "warnings_count": len(warnings),
        "warnings": warnings,
        "chunks_approximate": True,
        "tokens_approximate": True,
        "text_coverage_ok": uncaptured <= 0,
    }

    return {
        "tree": root_node,
        "summary": summary,
        "markdown": markdown,
    }


# ---------------------------------------------------------------------------
# Per-node review state (ماده/تبصره-level approval).
#
# Approval must survive a page reload but is NOT part of the published
# document, so it lives in a small JSON file next to the job artifacts instead
# of the database.  Every entry stores a fingerprint of the node's title+text:
# if the reviewer edits the node afterwards, the fingerprint no longer matches
# and the node automatically falls back to «در انتظار تأیید» — a stale
# approval can never leak into a changed text.
# ---------------------------------------------------------------------------

REVIEW_STATE_FILENAME = "review.json"


def _find_node(container: Optional[Dict[str, Any]], node_id: str) -> Optional[Dict[str, Any]]:
    if not container:
        return None
    if container.get("id") == node_id:
        return container
    for child in container.get("children", []):
        found = _find_node(child, node_id)
        if found:
            return found
    return None


def _collect_subtree_ids(node: Dict[str, Any]) -> List[str]:
    ids = [node["id"]]
    for child in node.get("children", []):
        ids.extend(_collect_subtree_ids(child))
    return ids


def _node_fingerprint(node: Dict[str, Any]) -> str:
    payload = f"{node.get('title') or ''}\n{node.get('content') or ''}"
    return _sha256(payload.encode("utf-8"))


def _review_state_path(job: IngestionJob) -> Path:
    return ensure_job_dir(job.id) / REVIEW_STATE_FILENAME


def _load_review_state(job: IngestionJob) -> Dict[str, Any]:
    path = _review_state_path(job)
    if not path.exists():
        return {"nodes": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("nodes"), dict):
            return data
    except (ValueError, OSError):
        logger.warning("Could not read review state for ingestion job %s", job.id)
    return {"nodes": {}}


def _save_review_state(job: IngestionJob, state: Dict[str, Any]) -> None:
    state["updated_at"] = _utcnow().isoformat()
    _review_state_path(job).write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _apply_review_status(preview: Dict[str, Any], state: Dict[str, Any]) -> None:
    """Attach approval flags to every node in the preview tree."""
    stored = state.get("nodes", {})

    def walk(node: Dict[str, Any]) -> None:
        entry = stored.get(node.get("id"))
        approved = bool(entry and entry.get("fingerprint") == _node_fingerprint(node))
        node["review_approved"] = approved
        node["reviewed_by"] = entry.get("by") if approved else None
        node["reviewed_at"] = entry.get("at") if approved else None
        for child in node.get("children", []):
            walk(child)

    walk(preview["tree"])


def _review_summary(preview: Dict[str, Any]) -> Dict[str, int]:
    """Count the elements the officer reviews one by one.

    Tables are reviewed too: a table that sits under a generic heading (or at
    the document root) is not covered by a ماده/تبصره approval, so it must be
    visible and approve-able on its own.
    """
    total = approved = 0
    tables_total = tables_approved = 0

    def walk(node: Dict[str, Any]) -> None:
        nonlocal total, approved, tables_total, tables_approved
        if node.get("is_article") or node.get("is_note") or node.get("is_table"):
            total += 1
            if node.get("review_approved"):
                approved += 1
        if node.get("is_table"):
            tables_total += 1
            if node.get("review_approved"):
                tables_approved += 1
        for child in node.get("children", []):
            walk(child)

    walk(preview["tree"])
    return {
        "total": total,
        "approved": approved,
        "pending": total - approved,
        "tables_total": tables_total,
        "tables_approved": tables_approved,
        "tables_pending": tables_total - tables_approved,
    }


def get_job_preview(job_id: int, db: Session) -> Dict[str, Any]:
    job = get_job(job_id, db)
    markdown = _read_job_markdown(job)
    preview = parse_structure_and_chunks(markdown, doc_id=f"job_{job.id}")
    _apply_review_status(preview, _load_review_state(job))
    preview["review_summary"] = _review_summary(preview)

    # Regulation identity card: stored values win; front-matter wins over the
    # row; for legacy jobs with no stored metadata, expose the auto-extracted
    # suggestions so the officer can confirm them without re-uploading.
    candidates = regmeta.extract_candidates(markdown, job.original_filename)
    metadata = regmeta.metadata_from_object(job)
    frontmatter = regmeta.parse_frontmatter(markdown)
    if regmeta.has_meaningful_metadata(frontmatter):
        metadata = frontmatter
    elif not regmeta.has_meaningful_metadata(metadata):
        metadata = candidates["suggested"]

    preview["metadata"] = metadata
    preview["metadata_candidates"] = candidates
    preview["metadata_confirmed"] = bool(getattr(job, "metadata_confirmed", False))
    preview["metadata_warning"] = regmeta.metadata_warning(
        metadata, preview["metadata_confirmed"]
    )

    # OCR provenance: pages that were recovered by a local OCR fallback (Gemini
    # RECITATION) must be visible in the review UI. They are not a blocking
    # error, but the officer should know the text quality is lower.
    raw_frontmatter, _body = regmeta.split_frontmatter(markdown)
    fallback_pages = raw_frontmatter.get("ocr_fallback_pages") or []
    if isinstance(fallback_pages, str):
        try:
            fallback_pages = json.loads(fallback_pages)
        except ValueError:
            fallback_pages = [
                part.strip() for part in fallback_pages.strip("[] ").split(",") if part.strip()
            ]
    pages: List[int] = []
    for page in fallback_pages:
        try:
            pages.append(int(page))
        except (TypeError, ValueError):
            continue
    preview["ocr_fallback_pages"] = sorted(set(pages))
    preview["ocr_quality"] = raw_frontmatter.get("ocr_quality")

    preview["job_id"] = job.id
    preview["status"] = job.status
    preview["current_step"] = job.current_step
    preview["original_filename"] = job.original_filename
    return preview


def mark_nodes_reviewed(
    job_id: int,
    node_ids: List[str],
    approved: bool,
    username: str,
    db: Session,
) -> Dict[str, Any]:
    """Approve or un-approve one or more material/note/table nodes."""
    job = get_job(job_id, db)
    markdown = _read_job_markdown(job)
    preview = parse_structure_and_chunks(markdown, doc_id=f"job_{job.id}")
    state = _load_review_state(job)
    stored = state.setdefault("nodes", {})

    now = _utcnow().isoformat()
    updated: List[str] = []
    for node_id in node_ids:
        node = _find_node(preview["tree"], node_id)
        if not node:
            continue
        if approved:
            stored[node_id] = {
                "fingerprint": _node_fingerprint(node),
                "by": username,
                "at": now,
            }
        else:
            stored.pop(node_id, None)
        updated.append(node_id)

    _save_review_state(job, state)
    return {"node_ids": updated, "approved": approved}


def _update_source_block(
    markdown: str,
    node: Dict[str, Any],
    new_title: str,
    new_content: str,
) -> str:
    """Return the Markdown with one node's title/content replaced in place."""
    _prefix, _leading, body, _trailing = _prepare_body(markdown)
    lines = body.splitlines()
    source_line = int(node.get("source_line") or 1)
    start_index = max(0, source_line - 1)
    if start_index >= len(lines):
        raise HTTPException(status_code=400, detail="موقعیت این مورد در فایل مارک‌داون یافت نشد")

    # New content lines, without leading/trailing blank lines.
    content_lines = new_content.splitlines()
    while content_lines and not content_lines[0].strip():
        content_lines.pop(0)
    while content_lines and not content_lines[-1].strip():
        content_lines.pop()

    edits: List[Tuple[int, int, List[str]]] = []

    # 1) Replace the title line (Markdown heading or standalone legal marker).
    if node.get("heading_level"):
        hashes = "#" * int(node["heading_level"])
        edits.append((start_index, start_index + 1, [f"{hashes} {new_title}"]))
    elif node.get("legal_source") == "text_line":
        original = lines[start_index].strip()
        had_bold = original.startswith("**") and original.endswith("**")
        edits.append(
            (start_index, start_index + 1, [f"**{new_title}**" if had_bold else new_title])
        )

    # 2) Replace the node's own body (never its children, never a table node's
    #    cells).  A body may be split into several ranges when a table node
    #    interrupted it; the first range receives the new text and the others
    #    are removed so the edited text is not duplicated.
    ranges = node.get("content_ranges") or []
    if ranges:
        first_start, first_end = ranges[0]
        edits.append((int(first_start) - 1, int(first_end), list(content_lines)))
        for extra_start, extra_end in ranges[1:]:
            edits.append((int(extra_start) - 1, int(extra_end), []))
    elif content_lines:
        insert_at = start_index + 1
        block = list(content_lines)
        if insert_at < len(lines) and lines[insert_at].strip():
            block = [""] + block
        edits.append((insert_at, insert_at, block))

    for edit_start, edit_end, replacement in sorted(
        edits, key=lambda item: (item[0], item[1]), reverse=True
    ):
        lines[edit_start:edit_end] = replacement

    return _rebuild_markdown(markdown, lines)


def update_job_node(
    job_id: int,
    node_id: str,
    title: Optional[str],
    content: Optional[str],
    db: Session,
) -> Dict[str, Any]:
    """Edit the title and/or text of a single node and re-analyze the document."""
    job = get_job(job_id, db)
    markdown = _read_job_markdown(job)
    preview = parse_structure_and_chunks(markdown, doc_id=f"job_{job.id}")
    node = _find_node(preview["tree"], node_id)
    if not node:
        raise HTTPException(status_code=404, detail="ماده یا تبصره موردنظر یافت نشد")
    if node.get("type") == "Document":
        raise HTTPException(status_code=400, detail="عنوان سند از این مسیر قابل ویرایش نیست")
    if node.get("type") == "Table":
        raise HTTPException(status_code=400, detail="ویرایش جدول از این مسیر پشتیبانی نمی‌شود")

    new_title = (title if title is not None else node.get("title") or "").strip()
    if not new_title:
        raise HTTPException(status_code=400, detail="عنوان ماده یا تبصره نمی‌تواند خالی باشد")
    if "\n" in new_title or "\r" in new_title:
        raise HTTPException(status_code=400, detail="عنوان ماده یا تبصره باید در یک خط باشد")
    new_content = content if content is not None else (node.get("content") or "")

    updated_markdown = _update_source_block(markdown, node, new_title, new_content)
    update_job_markdown(job.id, updated_markdown, db)

    # The edit changes the fingerprint, so the old approval is invalidated
    # automatically; remove the entry to keep the review file tidy as well.
    state = _load_review_state(job)
    if state.get("nodes", {}).pop(node_id, None) is not None:
        _save_review_state(job, state)

    return get_job_preview(job.id, db)


def delete_job_node(job_id: int, node_id: str, db: Session) -> Dict[str, Any]:
    """Delete one node (and its subtree) from the document and re-analyze it."""
    job = get_job(job_id, db)
    markdown = _read_job_markdown(job)
    preview = parse_structure_and_chunks(markdown, doc_id=f"job_{job.id}")
    node = _find_node(preview["tree"], node_id)
    if not node:
        raise HTTPException(status_code=404, detail="ماده یا تبصره موردنظر یافت نشد")
    if node.get("type") == "Document":
        raise HTTPException(status_code=400, detail="کل سند از این مسیر قابل حذف نیست")

    _prefix, _leading, body, _trailing = _prepare_body(markdown)
    lines = body.splitlines()
    start = int(node.get("source_line") or 1)
    end = int(node.get("source_end_line") or start)
    del lines[start - 1 : end]

    # Keep the Markdown tidy: at most one blank line between blocks.
    cleaned: List[str] = []
    for line in lines:
        if not line.strip() and cleaned and not cleaned[-1].strip():
            continue
        cleaned.append(line)

    update_job_markdown(job.id, _rebuild_markdown(markdown, cleaned), db)

    state = _load_review_state(job)
    removed_any = False
    for removed_id in _collect_subtree_ids(node):
        if state.get("nodes", {}).pop(removed_id, None) is not None:
            removed_any = True
    if removed_any:
        _save_review_state(job, state)

    return get_job_preview(job.id, db)


async def approve_and_publish_job(job_id: int, username: str, db: Session) -> IngestionJob:
    """Approve the job and index the approved Markdown into the system and RAG engine."""
    job = get_job(job_id, db)
    job_dir = ensure_job_dir(job.id)

    # Use approved markdown if edited, otherwise copy raw.md -> approved.md
    if not job.approved_md_path or not Path(job.approved_md_path).exists():
        raw_text = Path(job.raw_md_path).read_text(encoding="utf-8")
        approved_path = job_dir / "approved.md"
        approved_path.write_text(raw_text, encoding="utf-8")
        job.approved_md_path = str(approved_path)
        job.md_sha256 = _sha256(raw_text.encode("utf-8"))

    approved_md_text = Path(job.approved_md_path).read_text(encoding="utf-8")

    # Ensure the regulation identity card is materialised as front-matter even
    # when the officer pressed publish without explicitly re-saving it.
    metadata = regmeta.parse_frontmatter(approved_md_text)
    if not regmeta.has_meaningful_metadata(metadata):
        metadata = regmeta.metadata_from_object(job)
    if not regmeta.has_meaningful_metadata(metadata):
        metadata = regmeta.extract_candidates(
            approved_md_text, job.original_filename
        )["suggested"]
    if regmeta.has_meaningful_metadata(metadata):
        approved_md_text = regmeta.upsert_frontmatter(approved_md_text, metadata)
        Path(job.approved_md_path).write_text(approved_md_text, encoding="utf-8")
        job.md_sha256 = _sha256(approved_md_text.encode("utf-8"))
        regmeta.apply_metadata_to_object(job, metadata)

    job.status = "APPROVED"
    job.approved_by = username
    job.approved_at = _utcnow()
    job.current_step = 3
    db.commit()
    db.refresh(job)

    # Create/index document in the knowledge base
    job.status = "INDEXING"
    db.commit()

    try:
        # Atomic visibility check: save into Document table
        clean_name = job.original_filename
        if not clean_name.lower().endswith(".md"):
            clean_name = clean_name.rsplit(".", 1)[0] + ".md"

        stored_name = f"{uuid.uuid4()}.md"
        dest = UPLOAD_DIR / stored_name
        dest.write_text(approved_md_text, encoding="utf-8")

        new_doc = Document(
            filename=stored_name,
            original_name=clean_name,
            file_type="markdown",
            uploaded_by=username,
            status="pending",
            size_bytes=len(approved_md_text.encode("utf-8")),
            regulation_title=job.regulation_title,
            regulation_key=job.regulation_key,
            regulation_year=job.regulation_year,
            approval_date=job.approval_date,
            issued_by=job.issued_by,
            is_current=bool(job.is_current),
            metadata_confirmed=bool(job.metadata_confirmed),
        )
        db.add(new_doc)
        db.commit()
        db.refresh(new_doc)

        # Human-readable engine name so source cards show the regulation title
        # and year instead of an opaque uploaded filename.
        engine_name = regmeta.engine_document_name(metadata, job.original_filename)

        # Index into remote RAG engine if enabled
        if rag_remote.is_enabled():
            try:
                res = await run_in_threadpool(
                    rag_remote.index_document, engine_name, approved_md_text
                )
                new_doc.remote_doc_id = res.get("doc_id")
                new_doc.status = "indexed"
                job.doc_id = res.get("doc_id")
            except rag_remote.RemoteUnavailable:
                logger.warning("Remote RAG engine unavailable during ingestion publish.")
                new_doc.status = "error"
        else:
            new_doc.status = "indexed"
            job.doc_id = f"local-{new_doc.id}"

        db.commit()
        document_service.log_index_event(
            db,
            new_doc,
            "publish",
            new_doc.status,
            detail="انتشار از ویزارد آیین‌نامه",
            actor=username,
        )

        job.status = "INDEXED"
        job.current_step = 3
        db.commit()
        db.refresh(job)
    except Exception as exc:
        job.status = "FAILED"
        job.error = f"خطا در نمایه‌سازی سند در پایگاه دانش: {exc}"
        db.commit()
        db.refresh(job)
        raise

    return job
