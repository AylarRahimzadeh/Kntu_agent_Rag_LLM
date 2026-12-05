"""
PDF-to-Markdown conversion service for Persian regulatory documents (Phase 14).
Extracts text from text-based PDFs and maps Persian legal heading patterns
(فصل، ماده، تبصره، بند) into Markdown heading levels (# through ####).
"""

from __future__ import annotations

import io
import re
from typing import Any, Dict, List, Tuple

import pypdf
from fastapi import HTTPException

# Regulatory heading regex patterns
_RE_CHAPTER = re.compile(
    r"^(?:فصل\s+(?:[اول|دوم|سوم|چهارم|پنجم|ششم|هفتم|هشتم|نهم|دهم]+|\d+)(?:\s*[:\-–—\.]\s*.*)?)$",
    re.UNICODE,
)
_RE_ARTICLE = re.compile(
    r"^(?:ماده\s+\d+(?:\s*[:\-–—\.]\s*.*)?)$",
    re.UNICODE,
)
_RE_NOTE = re.compile(
    r"^(?:تبصره(?:\s*(?:\d+|[اول|دوم|سوم|چهارم|پنجم|یک|دو|سه]+))?(?:\s*[:\-–—\.]\s*.*)?)$",
    re.UNICODE,
)
_RE_CLAUSE = re.compile(
    r"^(?:بند\s+(?:\d+|[الف-ی]|[اول|دوم|سوم]+)(?:\s*[:\-–—\.]\s*.*)?)$",
    re.UNICODE,
)


def validate_pdf_bytes(data: bytes, max_bytes: int = 15 * 1024 * 1024) -> None:
    """Validate PDF magic bytes and payload size."""
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"حجم فایل بیش از حد مجاز است (حداکثر {max_bytes // (1024 * 1024)} مگابایت)",
        )
    if not data.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400,
            detail="فایل ارسالی فرمت PDF معتبر ندارد (فاقد هدر استاندارد PDF)",
        )


def _classify_line(line: str) -> Tuple[int, str]:
    """Classify a single trimmed line and return (heading_depth, formatted_line).

    0 means normal body text.
    """
    clean = line.strip()
    if not clean:
        return 0, ""

    # Preserve markdown headings if already present
    if clean.startswith("#"):
        parts = clean.split(" ", 1)
        hashes = parts[0]
        if all(c == "#" for c in hashes):
            depth = len(hashes)
            title = parts[1].strip() if len(parts) > 1 else ""
            return depth, f"{'#' * depth} {title}"

    # Match regulatory patterns
    if _RE_CHAPTER.match(clean):
        return 2, f"## {clean}"
    if _RE_ARTICLE.match(clean):
        return 3, f"### {clean}"
    if _RE_NOTE.match(clean):
        return 4, f"#### {clean}"
    if _RE_CLAUSE.match(clean):
        return 4, f"#### {clean}"

    return 0, clean


def convert_pdf_to_markdown(pdf_bytes: bytes, original_filename: str) -> Dict[str, Any]:
    """Convert raw PDF bytes to structured Persian Markdown."""
    validate_pdf_bytes(pdf_bytes)

    try:
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"فایل PDF قابل خواندن نیست یا رمزنگاری شده است: {exc}",
        )

    if reader.is_encrypted:
        raise HTTPException(
            status_code=400,
            detail="فایل PDF دارای گذرواژه است؛ لطفاً نسخه بدون رمز را بارگذاری کنید",
        )

    page_count = len(reader.pages)
    if page_count == 0:
        raise HTTPException(status_code=400, detail="فایل PDF فاقد هرگونه صفحه است")

    pages_text: List[str] = []
    total_chars = 0
    headings_count = 0
    articles_count = 0
    notes_count = 0

    clean_title = (
        original_filename.rsplit(".", 1)[0]
        .replace("_", " ")
        .replace("-", " ")
        .strip()
    )

    markdown_lines: List[str] = [
        "---",
        f"title: {clean_title}",
        f"original_file: {original_filename}",
        f"pages: {page_count}",
        "converted_by: kntu_pdf_wizard",
        "---",
        "",
        f"# {clean_title}",
        "",
    ]
    headings_count += 1

    for page_idx, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text() or ""
        except Exception:
            page_text = ""

        pages_text.append(page_text)
        total_chars += len(page_text)

        lines = [line.strip() for line in page_text.splitlines() if line.strip()]
        for line in lines:
            depth, formatted = _classify_line(line)
            if depth > 0:
                headings_count += 1
                if "ماده" in formatted:
                    articles_count += 1
                if "تبصره" in formatted:
                    notes_count += 1
                markdown_lines.append("")
                markdown_lines.append(formatted)
                markdown_lines.append("")
            else:
                markdown_lines.append(formatted)

    full_markdown = "\n".join(markdown_lines).strip() + "\n"

    return {
        "markdown": full_markdown,
        "page_count": page_count,
        "char_count": total_chars,
        "headings_count": headings_count,
        "articles_count": articles_count,
        "notes_count": notes_count,
    }
