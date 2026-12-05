"""Unit tests for the part-wise PDF conversion helpers.

No network and no Gemini: these cover the pure splitting/validation layer that
lets the ingestion wizard accept PDFs larger than one inline Gemini request.
"""
from __future__ import annotations

import io
import os
import sys

import pypdf

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.gemini_converter import split_pdf_for_conversion, validate_pdf  # noqa: E402


def _pdf(page_count: int = 5) -> bytes:
    writer = pypdf.PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=595, height=842)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_splits_by_page_limit() -> None:
    parts = split_pdf_for_conversion(_pdf(5), max_pages=2, max_bytes=10**9)
    assert [(first, last) for first, last, _ in parts] == [(1, 2), (3, 4), (5, 5)]
    assert all(data.startswith(b"%PDF-") for _, _, data in parts)


def test_splits_by_byte_limit_when_a_page_is_not_oversized() -> None:
    # Blank pages are tiny; a 1-byte ceiling can only be satisfied one page at
    # a time. The important rule is that no page is ever dropped.
    parts = split_pdf_for_conversion(_pdf(3), max_pages=10, max_bytes=1)
    assert len(parts) == 3
    assert [first for first, _, _ in parts] == [1, 2, 3]


def test_oversized_single_page_is_kept_whole() -> None:
    parts = split_pdf_for_conversion(_pdf(2), max_pages=1, max_bytes=1)
    assert [(first, last) for first, last, _ in parts] == [(1, 1), (2, 2)]


def test_validation_accepts_multi_page_documents_under_the_new_ceiling() -> None:
    assert validate_pdf(_pdf(3), "sample.pdf") == 3


if __name__ == "__main__":  # standalone runner (pytest is optional here)
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print(f"ok  {_name}")
    print("all split tests passed")

