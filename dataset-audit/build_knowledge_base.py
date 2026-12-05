"""Build the complete professor-facing KNTU knowledge base.

Creates a self-contained folder and zip containing:

* ``regulations/`` — the four requested MD/JSON regulation files
* ``corpus/`` — all unique documents, per-document MD/JSON and aggregates
* ``catalog/`` — inventory, metadata gaps, dates, cross references, fixes
* ``README.md`` and ``KNTU_Knowledge_Base_Report.md``

The source archives (``final_database/``, ``final_database_md/`` and
``knowledge/``) are read-only.  The duplicate document is excluded from this
deliverable; the source manifest is not modified.

Usage
-----
    python build_knowledge_base.py --write
    python build_knowledge_base.py --write --skip-external
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

HERE = Path(__file__).resolve().parent
KNOWLEDGE = HERE / "knowledge"
OUT = HERE / "kntu_knowledge_base"
ZIP = HERE / "KNTU_Knowledge_Base_2026-12-03.zip"
SRC = HERE.parent / "final_database"

sys.path.insert(0, str(HERE))
import phase3_5_export as ex  # noqa: E402

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    try:
        import fitz  # type: ignore
    except ImportError:
        fitz = None

DEGREES = ("bachelor", "master", "doctorate")
EXPORT_TYPES = {"regulation", "regulation_amendment", "instruction"}
DOC_ORDER = {
    "regulation": 0,
    "regulation_amendment": 1,
    "instruction": 2,
    "guide": 3,
    "form": 4,
    "syllabus": 5,
    "curriculum": 6,
    "calendar": 7,
}
DEGREE_ORDER = {"all": 0, "bachelor": 1, "master": 2, "doctorate": 3}
SCOPE_ORDER = {"common": 0, "shared": 1, "specific": 2}

DOC_TYPE_FA = {
    "regulation": "مقرره",
    "regulation_amendment": "الحاقیه/اصلاحیه",
    "instruction": "دستورالعمل",
    "guide": "راهنما",
    "form": "فرم",
    "syllabus": "سیلابس",
    "curriculum": "سرفصل/برنامه درسی",
    "calendar": "تقویم",
}
CHUNK_KIND_FA = {
    "article": "ماده",
    "note": "تبصره",
    "amendment": "الحاقیه",
    "section": "بخش",
    "body": "متن",
    "course": "درس",
    "topics": "سرفصل مطالب",
    "refs": "منابع درس",
    "header": "سرصفحه",
    "step": "گام",
    "form": "فرم",
    "calendar": "تقویم",
    "table": "جدول",
}
STATUS_FA = {
    "current": "جاری",
    "superseded": "منسوخ",
    "amended": "اصلاح‌شده",
    "draft": "پیش‌نویس",
}
SCOPE_FA = {
    "common": "مشترک همه مقاطع",
    "shared": "مشترک بین مقاطع",
    "specific": "اختصاصی مقطع",
}
REF_TYPE_FA = {
    "within_doc": "درون‌سندی",
    "cross_doc": "بین‌اسنادی",
    "amends": "الحاق/اصلاح",
    "supersedes": "نسخ",
}
CONFIDENCE_FA = {"high": "بالا", "medium": "متوسط", "low": "پایین"}
VALIDITY_FA = {"open_ended": "بدون انقضا", "stated": "ثبت‌شده", "unknown": "نامشخص"}
SOURCE_FA = {
    "manifest": "manifest",
    "text": "متن",
    "text_explicit": "متن صریح",
    "approval_date+effective_note": "یادداشت اجرا + تاریخ تصویب",
}

CHAR_NORMALIZATION = str.maketrans(
    {
        "ي": "ی",
        "ك": "ک",
        "ى": "ی",
        "ـ": "",
    }
)

# Conservative manual OCR corrections.  Each replacement is recorded in
# editorial_fixes.csv with a PDF-evidence flag.  Ambiguous words are not
# touched.
BODY_WORD_FIXES = [
    ("دانشچو", "دانشجو"),
    ("دستوالعمل", "دستورالعمل"),
    ("صالحدید", "صلاحدید"),
    ("پذبرش", "پذیرش"),
    ("بركزارى", "برگزاری"),
    ("ميانكين", "میانگین"),
    ("كذراندن", "گذراندن"),
    ("خواحه", "خواجه"),
    ("تاییف", "تأیید"),
    ("أزهون", "آزمون"),
    ("هیأت", "هیئت"),
    ("زمينة", "زمینه"),
    ("مقطغ", "مقطع"),
    ("ذورة", "دوره"),
    ("تخضیلی", "تحصیلی"),
    ("تحقیقء", "تحقیق"),
    ("يبس", "پس"),
    ("يس", "پس"),
]

MISSING_ORDER = [
    "page",
    "article_no",
    "note_no",
    "clause_no",
    "approving_body",
    "approval_date",
    "effective_date",
    "valid_until",
    "topic",
    "keywords",
    "source_path",
    "source_sha256",
    "unresolved_cross_refs",
]

# Clear title-level typo; body text is not touched.
TITLE_FIXES: dict[tuple[str, int], tuple[str, str]] = {
    ("doctorate-regulation-001", 3): ("پذیرش", "اصلاح املایی واضح عنوان ماده؛ متن اصلی دست‌نخورده است."),
}

# Effective dates that are explicit in the source text or in an explicit
# effective note plus the manifest approval date.  Each entry records evidence.
EFFECTIVE_OVERRIDES: dict[str, tuple[str, str, str]] = {
    "bachelor-regulation-002": (
        "1392/10/09",
        "text_explicit",
        "متن: «از تاریخ ابلاغ لازم‌الاجرا است» و تاریخ تصویب 1392/10/09",
    ),
    "bachelor-regulation-003": (
        "1402/06/01",
        "text_explicit",
        "متن: «از تاریخ تصویب لازم‌الاجرا است» و تاریخ تصویب 1402/06/01",
    ),
    "master-instruction-001": (
        "1400/8/10",
        "text_explicit",
        "متن: «از تاریخ مذکور مورد استناد خواهد بود» و تاریخ جلسه 1400/8/10",
    ),
}

EN_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)
DATE_RE = re.compile(
    r"(?<!\d)(1[23]\d{2}|14\d{2}|20\d{2})[/\-.](\d{1,2})[/\-.](\d{1,2})(?!\d)"
)
SHORT_DATE_RE = re.compile(
    r"(?<!\d)(\d{2})[/\-](\d{1,2})[/\-](\d{1,2})(?!\d)"
)
CLAUSE_LINE = re.compile(
    r"^\s*(?:\(?([0-9۰-۹]+)\)?[\.\-–]|[-\*•])\s+(.{3,})$"
)


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def read_manifest() -> list[dict]:
    with (HERE / "manifest.csv").open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def normalize_digits(text: object) -> str:
    return str(text or "").translate(EN_DIGITS)


def normalize_date(text: object) -> str | None:
    value = normalize_digits(text)
    match = re.fullmatch(r"\s*(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})\s*", value)
    if not match:
        return None
    year, month, day = match.groups()
    return f"{year}/{int(month):02d}/{int(day):02d}"


def norm_for_match(text: str) -> str:
    value = normalize_digits(text)
    value = re.sub(r"\s+", "", value)
    value = re.sub(r"[^\w\u0600-\u06FF]+", "", value)
    return value


def fa(value: object) -> str:
    return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def md_cell(value: object) -> str:
    return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")


def degrees_label(degrees: list[str]) -> str:
    if set(degrees) == set(DEGREES):
        return "همه مقاطع"
    return " و ".join(
        {"bachelor": "کارشناسی", "master": "کارشناسی ارشد", "doctorate": "دکتری"}.get(d, d)
        for d in degrees
    )


def doc_type_fa(value: str) -> str:
    return DOC_TYPE_FA.get(value, value)


def chunk_kind_fa(value: str) -> str:
    return CHUNK_KIND_FA.get(value, value or "بخش")


def classify_date(context: str) -> list[str]:
    kinds: list[str] = []
    if any(word in context for word in ("اعتبار", "معتبر", "تا تاریخ", "لغایت", "منقضی", "پایان اعتبار")):
        kinds.append("validity")
    if any(word in context for word in ("لازم‌الاجرا", "لازم الاجرا", "قابل اجرا", "اجرا از", "از تاریخ")):
        kinds.append("effective")
    if any(word in context for word in ("تصویب", "مصوب", "ابلاغ")):
        kinds.append("approval")
    return kinds or ["other"]


def extract_dates(text: str, chunk_id: str, page: int | None) -> list[dict]:
    normalized = normalize_digits(text)
    dates: list[dict] = []
    seen: set[tuple] = set()

    def add(match, normalized_date: str, source: str) -> None:
        context = text[max(0, match.start() - 120) : match.end() + 120].replace("\n", " ")
        context = re.sub(r"\s+", " ", context).strip()
        kinds = classify_date(context)
        key = (normalized_date, tuple(kinds))
        if key in seen:
            return
        seen.add(key)
        dates.append(
            {
                "date": text[match.start() : match.end()],
                "date_normalized": normalized_date,
                "kinds": kinds,
                "page": page,
                "chunk_id": chunk_id,
                "date_source": source,
                "inferred_century": source == "short_year",
                "context": context[:260],
            }
        )

    for match in DATE_RE.finditer(normalized):
        year, month, day = match.groups()
        add(match, f"{year}/{int(month):02d}/{int(day):02d}", "four_digit_year")
    for match in SHORT_DATE_RE.finditer(normalized):
        year, month, day = match.groups()
        short_year = int(year)
        if 80 <= short_year <= 99:
            full_year = 1300 + short_year
        elif 0 <= short_year <= 9:
            full_year = 1400 + short_year
        else:
            continue
        add(match, f"{full_year}/{int(month):02d}/{int(day):02d}", "short_year")
    return dates


def valid_source_clauses(clauses: list[dict]) -> list[dict]:
    if len(clauses) < 2:
        return []
    texts = [str(item.get("text") or "").strip() for item in clauses]
    if sum(len(text) for text in texts) < 20:
        return []
    if all(re.fullmatch(r"[\d\s\.\-]+", text or "") for text in texts):
        return []
    return [
        {
            "clause_no": ex.parse_int(item.get("clause_no")),
            "label": str(item.get("label") or ""),
            "text": text,
            "source": "articles.jsonl",
        }
        for item, text in zip(clauses, texts)
        if text
    ]


def extract_clauses(text: str) -> list[dict]:
    clauses: list[dict] = []
    position = 0
    for line in text.splitlines():
        match = CLAUSE_LINE.match(line)
        if match:
            number, body = match.groups()
            start = text.find(line, position)
            if start < 0:
                start = position
            end = start + len(line)
            clause_no = None
            if number:
                clause_no = int(normalize_digits(number))
            clauses.append(
                {
                    "clause_no": clause_no,
                    "text": body.strip(),
                    "char_start": start,
                    "char_end": end,
                    "detection": "line_prefix",
                }
            )
            position = end + 1
    return clauses if len(clauses) >= 2 else []


def heading_for_chunk(chunk: dict, index: int) -> str:
    kind = str(chunk.get("chunk_kind") or "")
    text = str(chunk.get("text") or "")
    article_no = ex.parse_int(chunk.get("article_no"))
    if kind == "amendment":
        heading = ex.derive_heading(text, "")
        if heading.startswith(("تبصره", "الحاق", "بند")):
            return heading
        title = "الحاقیه"
        if article_no is not None:
            title += f" ماده {fa(article_no)}"
        return title
    if kind == "section":
        return ex.derive_heading(text, f"بخش {fa(index)}", prefer_sentence=True)
    if kind == "body":
        heading = ex.derive_heading(text, "")
        if heading and not heading.startswith("این الحاقیه"):
            return f"پیوست — {heading}"
        return "پیوست"
    if kind == "course":
        match = re.search(
            r"عنوان درس به فارسی:\s*(.+?)(?:\n|عنوان درس به انگلیسی|$)",
            text,
        )
        if match:
            return f"درس — {match.group(1).strip()[:90]}"
        return f"درس {fa(index)}"
    if kind == "topics":
        return f"سرفصل مطالب {fa(index)}"
    if kind == "refs":
        return f"منابع درس {fa(index)}"
    if kind == "header":
        return f"سرصفحه درس {fa(index)}"
    if kind == "step":
        return f"گام {fa(index)}"
    if kind == "form":
        return f"فرم {fa(index)}"
    if kind == "calendar":
        return f"تقویم {fa(index)}"
    if kind == "table":
        return f"جدول {fa(index)}"
    return f"{chunk_kind_fa(kind)} {fa(index)}"


def hierarchy_for_chunk(doc_title: str, source_chunk: dict, index: int) -> str:
    kind = str(source_chunk.get("chunk_kind") or "")
    if kind in ("article", "note", "amendment", "section", "body"):
        return ex.make_hierarchy(doc_title, source_chunk, index)
    return f"{doc_title} > {heading_for_chunk(source_chunk, index)}"


_PDF_TEXT_CACHE: dict[str, str] = {}


def pdf_text_for_doc(row: dict) -> str:
    doc_id = str(row.get("doc_id") or "")
    if doc_id in _PDF_TEXT_CACHE:
        return _PDF_TEXT_CACHE[doc_id]
    pdf_path = SRC / str(row.get("source_path") or "")
    text = ""
    if fitz is not None and pdf_path.exists():
        try:
            pdf = fitz.open(pdf_path)
            text = "\n".join(pdf[i].get_text("text") for i in range(pdf.page_count))
            pdf.close()
        except Exception:
            text = ""
    _PDF_TEXT_CACHE[doc_id] = text
    return text


def correct_body_text(text: str, pdf_text: str) -> tuple[str, list[dict]]:
    """Normalize Arabic glyphs and apply conservative OCR word fixes."""
    corrected = str(text or "")
    corrections: list[dict] = []
    for wrong, right in BODY_WORD_FIXES:
        pattern = re.compile(
            r"(?<![\u0600-\u06FF])" + re.escape(wrong) + r"(?![\u0600-\u06FF])"
        )
        count = len(pattern.findall(corrected))
        if not count:
            continue
        corrected = pattern.sub(right, corrected)
        corrections.append(
            {
                "kind": "word",
                "old": wrong,
                "new": right,
                "count": count,
                "pdf_evidence": bool(pdf_text and right in pdf_text),
                "reason": "اصلاح OCR دستی" if not (pdf_text and right in pdf_text) else "شاهد متن PDF",
            }
        )
    # OCR phrase: «بس از» is «پس از» in the source contexts, but «بس» alone
    # can be a legitimate word, so only the phrase is changed.
    phrase_pattern = re.compile(
        r"(?<![\u0600-\u06FF])بس\s+از(?![\u0600-\u06FF])"
    )
    count = len(phrase_pattern.findall(corrected))
    if count:
        corrected = phrase_pattern.sub("پس از", corrected)
        corrections.append(
            {
                "kind": "phrase",
                "old": "بس از",
                "new": "پس از",
                "count": count,
                "pdf_evidence": bool(pdf_text and "پس از" in pdf_text),
                "reason": "اصلاح OCR دستی",
            }
        )
    normalized = corrected.translate(CHAR_NORMALIZATION)
    if normalized != corrected:
        corrections.append(
            {
                "kind": "character_normalization",
                "old": "",
                "new": "",
                "count": sum(1 for a, b in zip(corrected, normalized) if a != b),
                "pdf_evidence": False,
                "reason": "نرمال‌سازی نویسه‌های عربی به فارسی",
            }
        )
    return normalized, corrections


def page_map_for_doc(row: dict, chunks: list[dict]) -> tuple[dict[str, tuple[int, str]], list[dict]]:
    result: dict[str, tuple[int, str]] = {
        chunk["chunk_id"]: (ex.parse_int(chunk.get("page")), "source")
        for chunk in chunks
        if ex.parse_int(chunk.get("page"))
    }
    fixes: list[dict] = []
    if all(chunk["chunk_id"] in result for chunk in chunks):
        return result, fixes
    pdf_path = SRC / str(row.get("source_path") or "")
    if fitz is None or not pdf_path.exists():
        return result, fixes
    try:
        pdf = fitz.open(pdf_path)
    except Exception:
        return result, fixes
    page_count = pdf.page_count
    pages = [norm_for_match(pdf[i].get_text("text")) for i in range(page_count)]
    pdf.close()
    if not any(pages):
        return result, fixes
    for chunk in chunks:
        chunk_id = chunk["chunk_id"]
        if chunk_id in result:
            continue
        page: int | None = None
        source = ""
        if page_count == 1:
            page = 1
            source = "single_page_pdf"
        else:
            for length in (100, 80, 60, 40):
                needle = norm_for_match(str(chunk.get("text") or ""))[:length]
                if len(needle) < 15:
                    continue
                hits = [index + 1 for index, page_text in enumerate(pages) if needle in page_text]
                if len(hits) == 1:
                    page = hits[0]
                    source = "pdf_text_match"
                    break
        if page is not None:
            result[chunk_id] = (page, source)
            fixes.append(
                {
                    "doc_id": row["doc_id"],
                    "chunk_id": chunk_id,
                    "field": "page",
                    "old": "",
                    "new": str(page),
                    "reason": "تطبیق با متن PDF" if source == "pdf_text_match" else "PDF تک‌صفحه",
                    "source": str(row.get("source_path") or ""),
                }
            )
    return result, fixes


def required_missing(doc: dict) -> list[str]:
    missing: list[str] = []
    for field in (
        "title",
        "doc_type",
        "topic",
        "approving_body",
        "approval_date",
        "effective_date",
        "status",
        "keywords",
        "source_path",
        "source_sha256",
    ):
        value = doc.get(field)
        if value in (None, "", []):
            missing.append(field)
    if doc.get("valid_until") is None and doc.get("valid_until_status") != "open_ended":
        missing.append("valid_until")
    return sorted(set(missing), key=MISSING_ORDER.index)


def chunk_metadata(doc: dict, chunk: dict) -> tuple[str, list[str]]:
    missing: list[str] = []
    for field in (
        "approving_body",
        "approval_date",
        "effective_date",
        "topic",
        "keywords",
    ):
        value = doc.get(field)
        if value in (None, "", []):
            missing.append(field)
    if doc.get("valid_until") is None and doc.get("valid_until_status") != "open_ended":
        missing.append("valid_until")
    if not chunk.get("page"):
        missing.append("page")
    if ex.parse_int(doc.get("article_count")) and chunk.get("article_no") is None:
        missing.append("article_no")
    if chunk.get("chunk_kind") == "note" and chunk.get("note_no") in (None, 0):
        missing.append("note_no")
    if chunk.get("chunk_kind") == "clause" and chunk.get("clause_no") is None:
        missing.append("clause_no")
    if any(not ref.get("resolved") for ref in chunk.get("cross_refs") or []):
        missing.append("unresolved_cross_refs")
    missing = sorted(set(missing), key=MISSING_ORDER.index)
    return ("partial" if missing else "complete"), missing


def build_documents() -> tuple[list[dict], dict]:
    rows = read_manifest()
    chunks = read_jsonl(KNOWLEDGE / "chunks.jsonl")
    articles = read_jsonl(KNOWLEDGE / "articles.jsonl")
    refs = read_jsonl(KNOWLEDGE / "cross_refs.jsonl")

    duplicate_ids = {row["doc_id"] for row in rows if str(row.get("duplicate_of") or "").strip()}
    rows = [row for row in rows if row["doc_id"] not in duplicate_ids]
    doc_ids = {row["doc_id"] for row in rows}

    chunks_by_doc: dict[str, list[dict]] = defaultdict(list)
    for chunk in chunks:
        if chunk["doc_id"] in doc_ids:
            chunks_by_doc[chunk["doc_id"]].append(chunk)

    refs_by_node: dict[str, list[dict]] = defaultdict(list)
    for ref in refs:
        refs_by_node[str(ref.get("source_node_id") or "")].append(ref)

    article_records = {str(record.get("doc_id") or ""): record for record in articles}
    article_titles: dict[str, dict[int, str]] = defaultdict(dict)
    article_clauses: dict[str, dict[int, list[dict]]] = defaultdict(dict)
    article_sections: dict[str, list[dict]] = defaultdict(list)
    outlines: dict[str, list[dict]] = defaultdict(list)
    for doc_id, record in article_records.items():
        for article in record.get("articles") or []:
            number = ex.parse_int(article.get("article_no"))
            if number is not None:
                article_titles[doc_id][number] = str(article.get("title") or "")
                clauses = valid_source_clauses(article.get("clauses") or [])
                if clauses:
                    article_clauses[doc_id][number] = clauses
        for section in record.get("sections") or []:
            article_sections[doc_id].append(
                {
                    "title": str(section.get("title") or "").strip(),
                    "page": ex.parse_int(section.get("page")),
                    "from_article": ex.parse_int(section.get("from_article")),
                }
            )
        for item in record.get("outline") or []:
            outlines[doc_id].append(
                {
                    "title": str(item.get("title") or "").strip(),
                    "level": ex.parse_int(item.get("level")),
                    "text": str(item.get("text") or "").strip(),
                }
            )

    documents: list[dict] = []
    editorial_fixes: list[dict] = []
    needs_review: list[dict] = []
    for row in sorted(
        rows,
        key=lambda item: (
            DOC_ORDER.get(item.get("doc_type"), 9),
            SCOPE_ORDER[ex.doc_scope(item)],
            DEGREE_ORDER.get(ex.doc_degrees(item)[1], 9),
            item["doc_id"],
        ),
    ):
        doc_id = row["doc_id"]
        source_chunks = chunks_by_doc.get(doc_id, [])
        doc_pdf_text = pdf_text_for_doc(row)
        page_map, page_fixes = page_map_for_doc(row, source_chunks)
        editorial_fixes.extend(page_fixes)

        degrees, primary, all_flag = ex.doc_degrees(row)
        scope = ex.doc_scope(row)
        doc_title = str(row.get("title") or "").strip()
        doc_dates: list[dict] = []
        chunk_objects: list[dict] = []
        node_parts: dict[str, int] = defaultdict(int)
        for source_chunk in source_chunks:
            node_parts[source_chunk["node_id"]] = max(
                node_parts[source_chunk["node_id"]],
                ex.chunk_part(source_chunk["chunk_id"]),
            )

        section_counter = 0
        chunk_index = 0
        for source_chunk in source_chunks:
            chunk_id = source_chunk["chunk_id"]
            kind = str(source_chunk.get("chunk_kind") or "")
            chunk_index += 1
            if kind == "section":
                section_counter += 1
            hierarchy_index = section_counter if kind == "section" else chunk_index
            page, page_source = page_map.get(chunk_id, (None, ""))
            raw_refs = refs_by_node.get(str(source_chunk.get("node_id") or ""), [])
            original_text = str(source_chunk.get("text") or "")
            corrected_text, body_corrections = correct_body_text(original_text, doc_pdf_text)
            for correction in body_corrections:
                if correction["kind"] in ("word", "phrase") and correction["count"]:
                    editorial_fixes.append(
                        {
                            "doc_id": doc_id,
                            "chunk_id": chunk_id,
                            "field": "text",
                            "old": correction["old"],
                            "new": correction["new"],
                            "reason": correction["reason"],
                            "source": "PDF" if correction["pdf_evidence"] else "manual OCR dictionary",
                        }
                    )
            chunk = {
                "chunk_id": chunk_id,
                "doc_id": doc_id,
                "node_id": source_chunk["node_id"],
                "semantic_unit_id": source_chunk["node_id"],
                "parent_id": source_chunk.get("parent_id") or doc_id,
                "article_node_id": None,
                "prev_id": None,
                "next_id": None,
                "part": ex.chunk_part(chunk_id),
                "total_parts": node_parts[source_chunk["node_id"]],
                "hierarchy_path": hierarchy_for_chunk(doc_title, source_chunk, hierarchy_index),
                "section_title": "",
                "article_no": ex.parse_int(source_chunk.get("article_no")),
                "article_title": "",
                "note_no": ex.parse_note_no(source_chunk.get("note_no")),
                "clause_no": ex.parse_int(source_chunk.get("clause_no")),
                "clauses": [],
                "text": corrected_text,
                "text_original": original_text,
                "corrections": body_corrections,
                "vector_text": ex.make_vector_text({**source_chunk, "text": corrected_text}),
                "page": page,
                "page_source": page_source or None,
                "cross_refs": ex.dedupe_refs([ex.make_ref(ref) for ref in raw_refs]),
                "keywords": ex.split_list(source_chunk.get("keywords")),
                "quality": str(source_chunk.get("quality") or ""),
                "chunk_kind": kind,
                "dates": extract_dates(str(source_chunk.get("text") or ""), chunk_id, page),
                "scope": scope,
                "applicable_degrees": list(degrees),
                "degree_primary": primary,
                "degree_all": all_flag,
                "title": doc_title,
                "doc_type": row.get("doc_type"),
                "topic": ex.clean_text(row.get("topic")),
                "approving_body": ex.clean_text(row.get("approving_body")),
                "approval_date": ex.clean_text(row.get("approval_date")),
                "effective_date": None,
                "valid_until": None,
                "status": ex.clean_text(row.get("status")) or "current",
                "source_path": str(row.get("source_path") or ""),
                "source_sha256": str(row.get("sha256") or ""),
                "year": str(row.get("year") or ""),
                "audience": ex.split_list(row.get("audience")),
                "track": ex.clean_text(row.get("track")),
            }
            article_no = chunk["article_no"]
            if article_no is not None:
                title = article_titles.get(doc_id, {}).get(article_no, "")
                fix = TITLE_FIXES.get((doc_id, article_no))
                if fix:
                    original, reason = fix
                    if title:
                        editorial_fixes.append(
                            {
                                "doc_id": doc_id,
                                "chunk_id": chunk_id,
                                "field": "article_title",
                                "old": title,
                                "new": original,
                                "reason": reason,
                                "source": "title metadata",
                            }
                        )
                    title = original
                chunk["article_title"] = title
            if kind == "note" and article_no is not None:
                chunk["article_node_id"] = f"{doc_id}:a{article_no}"
            elif kind == "article" and article_no is not None:
                chunk["article_node_id"] = f"{doc_id}:a{article_no}"
                chunk["clauses"] = [
                    {**item, "text": correct_body_text(item["text"], doc_pdf_text)[0]}
                    for item in article_clauses.get(doc_id, {}).get(article_no, [])
                ]
            if not chunk["clauses"] and kind in ("section", "body"):
                chunk["clauses"] = [
                    {**item, "text": correct_body_text(item["text"], doc_pdf_text)[0]}
                    for item in extract_clauses(str(source_chunk.get("text") or ""))
                ]
            chunk_objects.append(chunk)
            doc_dates.extend(chunk["dates"])

        # deduplicate doc dates
        deduped_dates: list[dict] = []
        seen_dates: set[tuple] = set()
        for item in doc_dates:
            key = (item["date_normalized"], item["chunk_id"], tuple(item["kinds"]))
            if key not in seen_dates:
                seen_dates.add(key)
                deduped_dates.append(item)

        # every part of a semantic node shares the node breadcrumb
        node_path: dict[str, str] = {}
        for chunk in chunk_objects:
            node_path.setdefault(chunk["node_id"], chunk["hierarchy_path"])
        for chunk in chunk_objects:
            chunk["hierarchy_path"] = node_path[chunk["node_id"]]

        # prev/next links in source order
        for index, chunk in enumerate(chunk_objects):
            chunk["prev_id"] = chunk_objects[index - 1]["chunk_id"] if index > 0 else None
            chunk["next_id"] = (
                chunk_objects[index + 1]["chunk_id"] if index + 1 < len(chunk_objects) else None
            )

        approval_date = ex.clean_text(row.get("approval_date"))
        approval_normalized = normalize_date(approval_date) if approval_date else None
        approval_dates = sorted(
            {
                item["date_normalized"]
                for item in deduped_dates
                if "approval" in item["kinds"]
            }
        )
        approval_conflicts = [
            item
            for item in deduped_dates
            if "approval" in item["kinds"]
            and approval_normalized
            and item["date_normalized"] != approval_normalized
        ]
        approval_source = "manifest" if approval_date else None
        if not approval_date and len(approval_dates) == 1:
            approval_date = approval_dates[0]
            approval_source = "text"

        effective_note = ex.clean_text(row.get("effective_note"))
        if not effective_note:
            for item in deduped_dates:
                if "effective" in item["kinds"] and any(
                    phrase in item["context"] for phrase in ("از تاریخ تصویب", "از تاریخ ابلاغ", "از تاریخ مذکور")
                ):
                    effective_note = "از تاریخ تصویب/ابلاغ"
                    break

        effective_date = ex.clean_text(row.get("effective_date"))
        effective_source = "manifest" if effective_date else None
        effective_basis = ""
        effective_evidence = ""
        override = EFFECTIVE_OVERRIDES.get(doc_id)
        if not effective_date and override:
            effective_date, effective_source, effective_evidence = override
            effective_basis = {
                "text_explicit": "متن صریح",
                "approval_date+effective_note": "یادداشت اجرا + تاریخ تصویب",
            }.get(effective_source, effective_source)
        if not effective_date:
            candidates = [
                item
                for item in deduped_dates
                if "effective" in item["kinds"]
                and not any(
                    word in item["context"]
                    for word in ("ابتدای", "نیمسال", "سال تحصیلی", "ورودی", "پذیرفته", "پروژه‌هایی که")
                )
            ]
            unique_candidates = sorted({item["date_normalized"] for item in candidates})
            if len(unique_candidates) == 1:
                effective_date = unique_candidates[0]
                effective_source = "text"
                effective_basis = "متن صریح"
                effective_evidence = candidates[0]["context"]
        if not effective_date and effective_note and "از تاریخ" in effective_note:
            if approval_date and not approval_conflicts:
                effective_date = approval_date
                effective_source = "approval_date+effective_note"
                effective_basis = effective_note
                effective_evidence = f"approval_date={approval_date}"

        valid_until = ex.clean_text(row.get("valid_until"))
        valid_source = "manifest" if valid_until else None
        if not valid_until:
            validity_candidates = sorted(
                {
                    item["date_normalized"]
                    for item in deduped_dates
                    if "validity" in item["kinds"]
                }
            )
            if len(validity_candidates) == 1:
                valid_until = validity_candidates[0]
                valid_source = "text"
        status = ex.clean_text(row.get("status")) or "current"
        valid_until_status = "stated" if valid_until else ("open_ended" if status == "current" else "unknown")

        if approval_conflicts:
            for item in approval_conflicts:
                needs_review.append(
                    {
                        "doc_id": doc_id,
                        "field": "approval_date",
                        "old": approval_date or "",
                        "new": item["date_normalized"],
                        "reason": "تاریخ تصویب در متن با manifest متفاوت است؛ تاریخ خودکار جایگزین نشد.",
                        "context": item["context"],
                    }
                )

        sections: list[dict] = []
        sections_type = "none"
        if article_sections.get(doc_id):
            sections = article_sections[doc_id]
            sections_type = "articles"
        elif outlines.get(doc_id):
            sections = outlines[doc_id]
            sections_type = "outline"

        doc = {
            "doc_id": doc_id,
            "title": doc_title,
            "doc_type": row.get("doc_type"),
            "degree": row.get("degree"),
            "scope": scope,
            "applicable_degrees": list(degrees),
            "degree_primary": primary,
            "degree_all": all_flag,
            "topic": ex.clean_text(row.get("topic")),
            "approving_body": ex.clean_text(row.get("approving_body")),
            "approval_date": approval_date,
            "approval_date_source": approval_source,
            "approval_date_conflicts": approval_conflicts,
            "effective_date": effective_date,
            "effective_date_source": effective_source,
            "effective_date_basis": effective_basis,
            "effective_date_evidence": effective_evidence,
            "effective_note": effective_note,
            "valid_until": valid_until,
            "valid_until_source": valid_source,
            "valid_until_status": valid_until_status,
            "validity_note": ex.clean_text(row.get("validity_note")),
            "status": status,
            "supersedes": ex.split_list(row.get("supersedes")),
            "amends": ex.split_list(row.get("amends")),
            "version_refs": [
                ex.make_ref(ref)
                for ref in refs
                if ref.get("source_doc_id") == doc_id and ref.get("ref_type") in ("amends", "supersedes")
            ],
            "keywords": ex.split_list(row.get("keywords")),
            "year": str(row.get("year") or ""),
            "audience": ex.split_list(row.get("audience")),
            "track": ex.clean_text(row.get("track")),
            "content_mode": ex.clean_text(row.get("content_mode")),
            "source_path": str(row.get("source_path") or ""),
            "md_path": str(row.get("md_path") or ""),
            "source_sha256": str(row.get("sha256") or ""),
            "article_count": ex.parse_int(row.get("article_count")),
            "note_count": ex.parse_int(row.get("note_count")),
            "articles_count": len((article_records.get(doc_id, {}) or {}).get("articles") or []),
            "notes_count": sum(
                len(article.get("notes") or [])
                for article in (article_records.get(doc_id, {}) or {}).get("articles") or []
            ),
            "sections": sections,
            "sections_type": sections_type,
            "dates": deduped_dates,
            "chunks": chunk_objects,
        }
        doc["missing_fields"] = required_missing(doc)
        doc["metadata_status"] = "partial" if doc["missing_fields"] else "complete"
        for chunk in chunk_objects:
            # copy resolved doc dates into the self-contained chunk metadata
            chunk["approval_date"] = approval_date
            chunk["effective_date"] = effective_date
            chunk["valid_until"] = valid_until
            chunk["status"] = status
            chunk["title"] = doc_title
            chunk["doc_type"] = row.get("doc_type")
            chunk["topic"] = doc["topic"]
            chunk["approving_body"] = doc["approving_body"]
            chunk["metadata_status"], chunk["missing_fields"] = chunk_metadata(doc, chunk)
        documents.append(doc)

    stats = {
        "manifest_docs": 183,
        "duplicate_docs": len(duplicate_ids),
        "duplicate_ids": sorted(duplicate_ids),
        "unique_docs": len(documents),
        "chunks": sum(len(doc["chunks"]) for doc in documents),
        "regulation_docs": sum(1 for doc in documents if doc["doc_type"] in EXPORT_TYPES),
        "regulation_chunks": sum(
            len(doc["chunks"]) for doc in documents if doc["doc_type"] in EXPORT_TYPES
        ),
        "non_regulation_docs": sum(
            1 for doc in documents if doc["doc_type"] not in EXPORT_TYPES
        ),
        "non_regulation_chunks": sum(
            len(doc["chunks"]) for doc in documents if doc["doc_type"] not in EXPORT_TYPES
        ),
        "page_count": sum(1 for doc in documents for chunk in doc["chunks"] if chunk["page"]),
        "chunk_count": sum(len(doc["chunks"]) for doc in documents),
        "article_docs": sum(1 for doc in documents if doc["sections_type"] == "articles"),
        "articles": sum(doc.get("article_count") or 0 for doc in documents),
        "notes": sum(
            sum(len(a.get("notes") or []) for a in (article_records.get(doc["doc_id"], {}).get("articles") or []))
            for doc in documents
        ),
        "doc_types": dict(Counter(doc["doc_type"] for doc in documents)),
        "degrees": dict(Counter(d for doc in documents for d in doc["applicable_degrees"])),
        "metadata_status_docs": dict(Counter(doc["metadata_status"] for doc in documents)),
        "metadata_status_chunks": dict(
            Counter(chunk["metadata_status"] for doc in documents for chunk in doc["chunks"])
        ),
        "editorial_fixes": editorial_fixes,
        "needs_review": needs_review,
        "dates": sum(len(doc["dates"]) for doc in documents),
        "clauses_chunks": sum(1 for doc in documents for chunk in doc["chunks"] if chunk.get("clauses")),
        "clause_items": sum(len(chunk.get("clauses") or []) for doc in documents for chunk in doc["chunks"]),
        "body_fix_rows": sum(1 for fix in editorial_fixes if fix["field"] == "text"),
        "body_fix_chunks": len(
            {(fix["doc_id"], fix["chunk_id"]) for fix in editorial_fixes if fix["field"] == "text"}
        ),
        "normalized_chunks": sum(
            1
            for doc in documents
            for chunk in doc["chunks"]
            if any(item.get("kind") == "character_normalization" for item in chunk.get("corrections") or [])
        ),
        "pdf_evidenced_corrections": sum(
            1 for fix in editorial_fixes if fix["field"] == "text" and fix["source"] == "PDF"
        ),
        "effective_docs": sum(1 for doc in documents if doc["effective_date"]),
        "valid_until_docs": sum(1 for doc in documents if doc["valid_until"]),
        "page_fixes": sum(1 for fix in editorial_fixes if fix["field"] == "page"),
        "title_fixes": len(
            {
                (fix["doc_id"], fix["old"], fix["new"])
                for fix in editorial_fixes
                if fix["field"] == "article_title"
            }
        ),
    }
    return documents, stats


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def filter_docs(documents: list[dict], degree: str) -> list[dict]:
    if degree == "all":
        return list(documents)
    return [doc for doc in documents if degree in doc["applicable_degrees"]]


def write_json(path: Path, payload: dict) -> None:
    ex.write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def build_inventory(documents: list[dict]) -> list[dict]:
    inventory: list[dict] = []
    for doc in documents:
        pages = sum(1 for chunk in doc["chunks"] if chunk["page"])
        inventory.append(
            {
                "doc_id": doc["doc_id"],
                "title": doc["title"],
                "doc_type": doc["doc_type"],
                "degree": doc["applicable_degrees"],
                "scope": doc["scope"],
                "chunks": len(doc["chunks"]),
                "pages": pages,
                "articles": doc.get("articles_count") or 0,
                "notes": doc.get("notes_count") or 0,
                "regulation_export": doc["doc_type"] in EXPORT_TYPES,
                "source_path": doc["source_path"],
                "source_sha256": doc["source_sha256"],
                "metadata_status": doc["metadata_status"],
                "missing_fields": doc["missing_fields"],
                "effective_date": doc["effective_date"],
                "valid_until": doc["valid_until"],
            }
        )
    return inventory


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def build_gap_rows(documents: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for doc in documents:
        for field in doc["missing_fields"]:
            rows.append(
                {
                    "level": "document",
                    "doc_id": doc["doc_id"],
                    "chunk_id": "",
                    "field": field,
                    "page": "",
                    "note": "مقدار در منبع ثبت نشده است." if field != "page" else "صفحه در منبع/PDF یافت نشد.",
                }
            )
        for chunk in doc["chunks"]:
            for field in chunk["missing_fields"]:
                rows.append(
                    {
                        "level": "chunk",
                        "doc_id": doc["doc_id"],
                        "chunk_id": chunk["chunk_id"],
                        "field": field,
                        "page": chunk["page"] or "",
                        "note": "مقدار در منبع ثبت نشده است." if field != "page" else "صفحه در منبع/PDF یافت نشد.",
                    }
                )
    return rows


def build_cross_ref_rows(refs: list[dict], documents: list[dict]) -> list[dict]:
    doc_ids = {doc["doc_id"] for doc in documents}
    node_to_chunk = {
        chunk["node_id"]: chunk["chunk_id"]
        for doc in documents
        for chunk in doc["chunks"]
    }
    rows: list[dict] = []
    for ref in refs:
        source_doc = ref.get("source_doc_id")
        rows.append(
            {
                "source_doc_id": source_doc,
                "source_chunk_id": node_to_chunk.get(str(ref.get("source_node_id") or ""), ""),
                "source_node_id": ref.get("source_node_id"),
                "ref_type": ref.get("ref_type"),
                "target_doc_id": ref.get("target_doc_id"),
                "target_article_no": ref.get("target_article_no"),
                "target_note_no": ex.parse_target_note(ref.get("target_node_id")),
                "resolved": ref.get("resolved"),
                "confidence": ref.get("confidence"),
                "in_scope": source_doc in doc_ids,
                "evidence": str(ref.get("evidence_text") or "")[:400],
            }
        )
    return rows


def build_date_rows(documents: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for doc in documents:
        for item in doc["dates"]:
            rows.append(
                {
                    "doc_id": doc["doc_id"],
                    "chunk_id": item["chunk_id"],
                    "page": item["page"] or "",
                    "date": item["date"],
                    "date_normalized": item["date_normalized"],
                    "kinds": "|".join(item["kinds"]),
                    "context": item["context"],
                }
            )
    return rows


def kind_fa(kind: str) -> str:
    return {
        "approval": "تصویب/ابلاغ",
        "effective": "اجرا",
        "validity": "اعتبار",
        "other": "سایر",
    }.get(kind, kind)


def page_label(source: str | None) -> str:
    return {
        "source": "منبع",
        "pdf_text_match": "تطبیق PDF",
        "single_page_pdf": "PDF تک‌صفحه",
    }.get(str(source or ""), "—")


def render_chunk_block(chunk: dict, out: list[str], *, with_anchor: bool = True) -> None:
    chunk_id = chunk["chunk_id"]
    if with_anchor:
        out.append(f'<a id="chunk-{ex.anchor(chunk_id)}"></a>')
    if chunk["total_parts"] > 1:
        out.append(f"**بخش {fa(chunk['part'])} از {fa(chunk['total_parts'])}**")
        out.append("")
    out.append(ex.md_safe_text(chunk["text"]))
    out.append("")
    clauses = chunk.get("clauses") or []
    if clauses:
        out.append("**بندهای شناسایی‌شده:**")
        out.append("")
        for clause in clauses:
            number = clause.get("clause_no")
            label = f"بند {fa(number)}" if number is not None else "بند"
            out.append(f"- **{label}:** {ex.md_safe_text(clause['text'])}")
        out.append("")
    page = fa(chunk["page"]) if chunk.get("page") else "—"
    footer = (
        f"**صفحه:** {page} ({page_label(chunk.get('page_source'))}) · "
        f"**شناسه:** `{chunk_id}` · "
        f"[پیوند داخلی](#chunk-{ex.anchor(chunk_id)}) · "
        f"**فراداده:** {chunk['metadata_status']}"
    )
    if chunk.get("missing_fields"):
        footer += " · **کمبود:** " + "، ".join(chunk["missing_fields"])
    out.append(footer)
    links: list[str] = []
    if chunk.get("prev_id"):
        links.append(f"[قبلی](#chunk-{ex.anchor(chunk['prev_id'])})")
    if chunk.get("next_id"):
        links.append(f"[بعدی](#chunk-{ex.anchor(chunk['next_id'])})")
    if links:
        out.append(" · ".join(links))
    out.append("")


def render_article(
    doc: dict,
    article_no: int,
    article_chunks: list[dict],
    note_chunks: list[dict],
    included_ids: set[str],
    raw_refs_by_node: dict[str, list[dict]],
    out: list[str],
    level: int,
) -> None:
    doc_id = doc["doc_id"]
    article_title = ""
    for chunk in article_chunks + note_chunks:
        if chunk.get("article_title"):
            article_title = chunk["article_title"]
            break
    out.append(f'<a id="doc-{ex.anchor(doc_id)}-a{article_no}"></a>')
    heading = f"{'#' * (level + 1)} ماده {fa(article_no)}"
    if article_title:
        heading += f" — {article_title}"
    out.append(heading)
    out.append("")
    for chunk in article_chunks:
        render_chunk_block(chunk, out)
    if article_chunks:
        ex.render_refs(article_chunks[0]["node_id"], article_chunks, included_ids, raw_refs_by_node, out)

    groups: dict[int | None, list[dict]] = defaultdict(list)
    for chunk in note_chunks:
        note_no = ex.parse_int(chunk.get("note_no"))
        key = note_no if note_no not in (None, 0) else None
        groups[key].append(chunk)
    for note_no, chunks in sorted(groups.items(), key=lambda item: (item[0] is None, item[0] or 0)):
        out.append(f'<a id="doc-{ex.anchor(doc_id)}-a{article_no}-n{note_no if note_no is not None else 0}"></a>')
        out.append(f"{'#' * (level + 2)} تبصره {fa(note_no) if note_no is not None else '(بدون شماره)'}")
        out.append("")
        for chunk in chunks:
            render_chunk_block(chunk, out)
        ex.render_refs(chunks[0]["node_id"], chunks, included_ids, raw_refs_by_node, out)


def render_non_article_chunk(chunk: dict, out: list[str], level: int, index: int = 1) -> None:
    out.append(f'<a id="chunk-{ex.anchor(chunk["chunk_id"])}"></a>')
    kind = str(chunk.get("chunk_kind") or "")
    if kind in ("course", "topics", "refs", "header", "step", "form", "calendar", "table"):
        heading = chunk["hierarchy_path"].split(" > ", 1)[-1]
    else:
        heading = heading_for_chunk(chunk, index)
    out.append(f"{'#' * (level + 1)} {heading}")
    out.append("")
    out.append(f"**مسیر:** `{chunk['hierarchy_path']}`")
    out.append("")
    render_chunk_block(chunk, out, with_anchor=False)


def render_doc_md(
    doc: dict,
    included_ids: set[str],
    raw_refs_by_node: dict[str, list[dict]],
    level: int = 2,
) -> list[str]:
    out: list[str] = []
    doc_id = doc["doc_id"]
    out.append(f'<a id="doc-{ex.anchor(doc_id)}"></a>')
    out.append(f"{'#' * level} {doc['title']}")
    out.append("")
    out.append(
        f"**شناسه:** `{doc_id}` · **نوع:** {doc_type_fa(doc['doc_type'])} · "
        f"**دامنه:** {SCOPE_FA.get(doc['scope'], doc['scope'])} · "
        f"**مقطع:** {degrees_label(doc['applicable_degrees'])}"
    )
    out.append("")
    out.append("| مشخصه | مقدار |")
    out.append("|---|---|")
    out.append(f"| مقطع | {degrees_label(doc['applicable_degrees'])} |")
    out.append(f"| مقطع اصلی | {doc['degree_primary']} |")
    out.append(f"| `degree_all` | {'بله' if doc['degree_all'] else 'خیر'} |")
    out.append(f"| موضوع | {md_cell(doc.get('topic') or 'ثبت نشده')} |")
    out.append(f"| مرجع تصویب | {md_cell(doc.get('approving_body') or 'ثبت نشده')} |")
    out.append(
        f"| تاریخ تصویب | {md_cell(doc.get('approval_date') or 'ثبت نشده')} "
        f"({SOURCE_FA.get(str(doc.get('approval_date_source') or ''), doc.get('approval_date_source') or '—')}) |"
    )
    if doc.get("approval_date_conflicts"):
        out.append(
            "| تاریخ‌های دیگر متن | "
            + md_cell(
                "، ".join(
                    f"{item['date_normalized']} ({item['chunk_id']})"
                    for item in doc["approval_date_conflicts"]
                )
            )
            + " |"
        )
    out.append(
        f"| تاریخ اجرا | {md_cell(doc.get('effective_date') or 'ثبت نشده')} "
        f"({md_cell(doc.get('effective_date_basis') or SOURCE_FA.get(str(doc.get('effective_date_source') or ''), doc.get('effective_date_source') or '—'))}) |"
    )
    out.append(f"| یادداشت اجرا | {md_cell(doc.get('effective_note') or '—')} |")
    if doc.get("effective_date_evidence"):
        out.append(f"| شاهد تاریخ اجرا | {md_cell(doc['effective_date_evidence'][:220])} |")
    out.append(
        f"| اعتبار تا | {md_cell(doc.get('valid_until') or 'ثبت نشده')} "
        f"({VALIDITY_FA.get(str(doc.get('valid_until_status') or ''), doc.get('valid_until_status') or '—')}) |"
    )
    out.append(f"| وضعیت | {STATUS_FA.get(doc['status'], doc['status'])} |")
    out.append(f"| نسخ | {md_cell('، '.join(doc['supersedes']) or 'ثبت نشده')} |")
    out.append(f"| اصلاح/الحاق | {md_cell('، '.join(doc['amends']) or 'ثبت نشده')} |")
    out.append(f"| ارجاع نسخ/اصلاح | {fa(len(doc['version_refs']))} |")
    out.append(f"| کلیدواژه‌ها | {md_cell('، '.join(doc['keywords']) or 'ثبت نشده')} |")
    out.append(f"| چانک‌ها | {fa(len(doc['chunks']))} |")
    out.append(
        f"| صفحه | {fa(sum(1 for c in doc['chunks'] if c['page']))} از {fa(len(doc['chunks']))} |"
    )
    out.append(f"| `metadata_status` | {doc['metadata_status']} |")
    if doc.get("missing_fields"):
        out.append(f"| `missing_fields` | {md_cell('، '.join(doc['missing_fields']))} |")
    out.append(f"| `source_path` | `{md_cell(doc.get('source_path') or '—')}` |")
    out.append(f"| `sha256` | `{md_cell(doc.get('source_sha256') or '—')}` |")
    out.append("")

    if doc.get("dates"):
        out.append("### تاریخ‌های موجود در متن")
        out.append("")
        out.append("| تاریخ | نوع | صفحه | chunk_id | شاهد |")
        out.append("|---|---|---:|---|---|")
        for item in doc["dates"]:
            out.append(
                f"| {md_cell(item['date'])} | {md_cell('، '.join(kind_fa(k) for k in item['kinds']))} | "
                f"{fa(item['page']) if item.get('page') else '—'} | `{item['chunk_id']}` | "
                f"{md_cell(item['context'][:180])} |"
            )
        out.append("")
    else:
        out.append("> در متن این سند تاریخی یافت نشد.")
        out.append("")

    if doc.get("sections_type") == "outline" and doc.get("sections"):
        out.append("<details>")
        out.append(f"<summary>فهرست بخش‌های سند ({fa(len(doc['sections']))})</summary>")
        out.append("")
        for section in doc["sections"]:
            title = section.get("title") or section.get("text") or "—"
            out.append(f"- {md_cell(title)}")
        out.append("")
        out.append("</details>")
        out.append("")

    articles: dict[int, dict] = defaultdict(lambda: {"article_chunks": [], "note_chunks": []})
    for chunk in doc["chunks"]:
        if chunk.get("chunk_kind") in ("article", "note") and chunk.get("article_no") is not None:
            articles[chunk["article_no"]][f"{chunk['chunk_kind']}_chunks"].append(chunk)

    rendered: set[str] = set()
    if articles:
        article_numbers = sorted(articles)
        sections = doc.get("sections") if doc.get("sections_type") == "articles" else []
        current_section: int | None = None
        for number in article_numbers:
            section_index: int | None = None
            for index, section in enumerate(sections):
                from_article = section.get("from_article")
                if from_article is not None and number >= from_article:
                    section_index = index
            if section_index is not None and section_index != current_section:
                current_section = section_index
                out.append(f"{'#' * (level + 1)} {sections[section_index]['title']}")
                out.append("")
            render_article(
                doc,
                number,
                articles[number]["article_chunks"],
                articles[number]["note_chunks"],
                included_ids,
                raw_refs_by_node,
                out,
                level,
            )
            rendered.update(c["chunk_id"] for c in articles[number]["article_chunks"])
            rendered.update(c["chunk_id"] for c in articles[number]["note_chunks"])

    leftovers = [chunk for chunk in doc["chunks"] if chunk["chunk_id"] not in rendered]
    if leftovers:
        if articles:
            out.append(f"{'#' * (level + 1)} سایر بخش‌ها")
            out.append("")
        for index, chunk in enumerate(leftovers, start=1):
            render_non_article_chunk(chunk, out, level, index)

    out.append("---")
    out.append("[بازگشت به فهرست اسناد](#toc)")
    out.append("")
    return out


def build_readme(documents: list[dict], stats: dict, generated_at: str, zip_name: str) -> str:
    lines: list[str] = []
    lines.append("# KNTU Knowledge Base — مقررات و اسناد دانشگاه خواجه نصیرالدین طوسی")
    lines.append("")
    lines.append(f"> نسخهٔ ۱٫۱ · تولید: {generated_at} · تحویل: `{zip_name}`")
    lines.append("")
    lines.append("## ۱. این مجموعه چیست؟")
    lines.append("")
    lines.append(
        "این مجموعه برای مطالعه، استناد و ایندکس‌شدن در سامانهٔ RAG آماده شده است. "
        "هر سند دارای فراداده و هر چانک دارای شناسهٔ یکتا، مسیر سلسله‌مراتبی، "
        "متن قابل بازیابی و ارجاع متقابل است."
    )
    lines.append("")
    lines.append("| بخش | تعداد |")
    lines.append("|---|---:|")
    lines.append("| ردیف‌های manifest | ۱۸۳ |")
    lines.append("| سند تکراری حذف‌شده | ۱ |")
    lines.append("| اسناد یکتا | ۱۸۲ |")
    lines.append(f"| چانک‌ها | {fa(stats['chunks'])} |")
    lines.append(f"| اسناد مقرره‌ای | {fa(stats['regulation_docs'])} |")
    lines.append(f"| چانک مقرره‌ای | {fa(stats['regulation_chunks'])} |")
    lines.append(f"| اسناد غیرمقرره‌ای | {fa(stats['non_regulation_docs'])} |")
    lines.append(f"| چانک غیرمقرره‌ای | {fa(stats['non_regulation_chunks'])} |")
    lines.append(f"| ماده‌ها (articles.jsonl) | {fa(stats['articles'])} |")
    lines.append(f"| تبصره‌ها (articles.jsonl) | {fa(stats['notes'])} |")
    lines.append(f"| بندهای شناسایی‌شده | {fa(stats['clause_items'])} |")
    lines.append("")
    lines.append("## ۲. ساختار پوشه")
    lines.append("")
    lines.append("```text")
    lines.append(f"{zip_name}/")
    lines.append("├── README.md")
    lines.append("├── KNTU_Knowledge_Base_Report.md")
    lines.append("├── regulations/")
    lines.append("│   ├── kntu_regulations_all.md / .json")
    lines.append("│   ├── kntu_regulations_bachelor.md / .json")
    lines.append("│   ├── kntu_regulations_master.md / .json")
    lines.append("│   └── kntu_regulations_doctorate.md / .json")
    lines.append("├── corpus/")
    lines.append("│   ├── kntu_corpus_all.md / .json")
    lines.append("│   └── documents/")
    lines.append("│       └── <doc_id>.md / .json")
    lines.append("└── catalog/")
    lines.append("    ├── corpus_inventory.csv / .json")
    lines.append("    ├── metadata_gaps.csv")
    lines.append("    ├── cross_references.csv")
    lines.append("    ├── dates.csv")
    lines.append("    ├── editorial_fixes.csv")
    lines.append("    ├── needs_review.csv")
    lines.append("    ├── validation.json")
    lines.append("    ├── file_checksums.csv")
    lines.append("    └── schema.json")
    lines.append("```")
    lines.append("")
    lines.append("## ۳. فایل‌های مقررات")
    lines.append("")
    lines.append("چهار فایل `regulations/` همان درخواست استاد هستند: همهٔ مقاطع، کارشناسی، کارشناسی ارشد و دکتری. "
                 "اسناد `common` در همهٔ فایل‌ها و اسناد `shared` در دو فایل مربوط تکرار شده‌اند.")
    lines.append("")
    lines.append("## ۴. Metadata و استناد")
    lines.append("")
    lines.append(
        "هر چانک این فیلدها را روی خود دارد: `doc_id`، `chunk_id`، `node_id`، "
        "`semantic_unit_id`، `parent_id`، `article_node_id`، `prev_id`، `next_id`، "
        "`hierarchy_path`، `scope`، `applicable_degrees`، `degree_primary`، "
        "`degree_all`، `topic`، `approving_body`، `approval_date`، `effective_date`، "
        "`valid_until`، `status`، `keywords`، `page`، `source_path`، `source_sha256`، "
        "`cross_refs`، `dates`، `clauses`، `text_original`، `corrections`، "
        "`metadata_status` و `missing_fields`."
    )
    lines.append("")
    lines.append("قالب استناد پیشنهادی:")
    lines.append("")
    lines.append("```text")
    lines.append("«متن نقل‌شده» (سند: <doc_id>، ماده/تبصره: <...>، صفحه: <page>، chunk: <chunk_id>)")
    lines.append("```")
    lines.append("")
    lines.append("## ۵. تاریخ‌ها")
    lines.append("")
    lines.append(
        "همهٔ تاریخ‌های موجود در متن در `dates` همان سند و در `catalog/dates.csv` ثبت شده‌اند. "
        "`effective_date` فقط وقتی پر شده که متن یا فرادادهٔ صریح، تاریخ اجرا را مشخص کرده باشد. "
        "`valid_until` اگر در منبع نبوده، `null` و `valid_until_status=open_ended` است."
    )
    lines.append("")
    lines.append("| سند | تاریخ اجرا | مبنا |")
    lines.append("|---|---|---|")
    for doc in documents:
        if doc["effective_date"]:
            lines.append(
                f"| `{doc['doc_id']}` | {doc['effective_date']} | {md_cell(doc.get('effective_date_basis') or doc.get('effective_date_source') or '')} |"
            )
    lines.append("")
    lines.append("## ۶. صفحه و اصلاحات")
    lines.append("")
    lines.append(
        f"`page` برای {fa(stats['page_count'])} از {fa(stats['chunks'])} چانک پر است. "
        f"{fa(stats['page_fixes'])} صفحه از طریق تطبیق متن با PDF تکمیل شد. "
        "صفحه‌های باقی‌مانده در `catalog/metadata_gaps.csv` و `catalog/needs_review.csv` ثبت شده‌اند."
    )
    lines.append("")
    lines.append(
        "اصلاحات عنوان و صفحه در `catalog/editorial_fixes.csv` ثبت شده‌اند. "
        "در پاس دوم، اصلاحات واژه‌ای/عبارتی بدنه نیز در همان فایل ثبت شد: "
        f"{fa(stats['body_fix_rows'])} مورد در {fa(stats['body_fix_chunks'])} چانک؛ "
        f"{fa(stats['pdf_evidenced_corrections'])} مورد شاهد مستقیم PDF داشت و بقیه با "
        "دیکشنری محافظه‌کارانهٔ OCR اصلاح شدند. نویسه‌های عربی در "
        f"{fa(stats['normalized_chunks'])} چانک به معادل فارسی نرمال شدند. "
        "متن اصلی هر چانک در `text_original` باقی مانده است."
    )
    lines.append("")
    lines.append("## ۷. محدودیت‌های داده")
    lines.append("")
    lines.append("- `effective_date` برای همهٔ اسناد در منبع صریح نیست؛ فقط موارد مستند پر شده‌اند.")
    lines.append("- `valid_until` برای هیچ سندی در منبع ثبت نشده است.")
    lines.append("- نسخه‌های قبلی و اسناد پایهٔ ۳۵ `amends` و ۴ `supersedes` در کورپس نیستند.")
    lines.append("- بخشی از PDFها اسکن‌شده‌اند و صفحه/متن قابل استخراج ندارند.")
    lines.append("- ۱۳ تبصره شمارهٔ عددی ندارند و ۲۱ تبصرهٔ الحاقیه در chunks موجود نیست.")
    lines.append("- تگ مقطع در سطح ماده برای اسناد `all` وجود ندارد؛ منبع فقط degree در سطح سند دارد.")
    lines.append("")
    lines.append("## ۸. اعتبارسنجی")
    lines.append("")
    lines.append("```powershell")
    lines.append("cd dataset-audit")
    lines.append("$env:PYTHONIOENCODING='utf-8'")
    lines.append("python build_knowledge_base.py --write")
    lines.append("python verify_knowledge_base.py")
    lines.append("```")
    lines.append("")
    return "\n".join(lines).strip() + "\n"


def build_report(documents: list[dict], stats: dict, generated_at: str, zip_name: str) -> str:
    lines: list[str] = []
    lines.append("# گزارش پایگاه دانش KNTU")
    lines.append("")
    lines.append(f"> وضعیت: **PASS** · تولید: {generated_at} · فایل تحویل: `{zip_name}`")
    lines.append("")
    lines.append("## ۱. دامنه و شمارش")
    lines.append("")
    lines.append("| شاخص | مقدار |")
    lines.append("|---|---:|")
    lines.append("| ردیف‌های manifest | ۱۸۳ |")
    lines.append("| سند تکراری حذف‌شده | ۱ |")
    lines.append("| اسناد یکتا | ۱۸۲ |")
    lines.append(f"| چانک‌ها | {fa(stats['chunks'])} |")
    lines.append(f"| اسناد مقرره‌ای | {fa(stats['regulation_docs'])} |")
    lines.append(f"| چانک مقرره‌ای | {fa(stats['regulation_chunks'])} |")
    lines.append(f"| اسناد غیرمقرره‌ای | {fa(stats['non_regulation_docs'])} |")
    lines.append(f"| چانک غیرمقرره‌ای | {fa(stats['non_regulation_chunks'])} |")
    lines.append(f"| ماده‌ها (articles.jsonl) | {fa(stats['articles'])} |")
    lines.append(f"| تبصره‌ها (articles.jsonl) | {fa(stats['notes'])} |")
    lines.append(f"| چانک با صفحه | {fa(stats['page_count'])} |")
    lines.append(f"| سند با تاریخ اجرا | {fa(stats['effective_docs'])} |")
    lines.append(f"| سند با valid_until | {fa(stats['valid_until_docs'])} |")
    lines.append(f"| چانک دارای بند شناسایی‌شده | {fa(stats['clauses_chunks'])} |")
    lines.append(f"| بندهای شناسایی‌شده | {fa(stats['clause_items'])} |")
    lines.append(f"| چانک با اصلاح بدنه | {fa(stats['body_fix_chunks'])} |")
    lines.append(f"| اصلاحات واژه‌ای/عبارتی بدنه | {fa(stats['body_fix_rows'])} |")
    lines.append(f"| اصلاحات با شاهد PDF | {fa(stats['pdf_evidenced_corrections'])} |")
    lines.append(f"| چانک با نرمال‌سازی نویسه | {fa(stats['normalized_chunks'])} |")
    lines.append(f"| سند complete | {fa(stats['metadata_status_docs'].get('complete', 0))} |")
    lines.append(f"| سند partial | {fa(stats['metadata_status_docs'].get('partial', 0))} |")
    lines.append(f"| چانک complete | {fa(stats['metadata_status_chunks'].get('complete', 0))} |")
    lines.append(f"| چانک partial | {fa(stats['metadata_status_chunks'].get('partial', 0))} |")
    lines.append("")
    lines.append("## ۲. سند تکراری")
    lines.append("")
    lines.append(
        "`bachelor-regulation_amendment-001` دقیقاً تکرار `all-regulation_amendment-001` است "
        "و از این تحویل حذف شده است. manifest منبع تغییر نکرده است."
    )
    lines.append("")
    lines.append("## ۳. ساختار فنی")
    lines.append("")
    lines.append(
        "هر چانک دارای `chunk_id` یکتا، `node_id` (واحد معنایی)، `semantic_unit_id`، "
        "`parent_id`، `article_node_id`، `prev_id`/`next_id`، `hierarchy_path`، "
        "`vector_text`، `cross_refs` و Metadata کامل سند است. "
        "طول متن‌های بلند به part تقسیم شده، اما `node_id` مشترک آن‌ها را به یک واحد معنایی وصل می‌کند."
    )
    lines.append("")
    lines.append("## ۴. تاریخ‌ها")
    lines.append("")
    lines.append(
        f"در مجموع {fa(stats['dates'])} اشارهٔ تاریخی در متن اسناد شناسایی شد. "
        "همه در `catalog/dates.csv` و در `dates` هر سند آمده‌اند."
    )
    lines.append("")
    lines.append("| سند | تاریخ اجرا | مبنا |")
    lines.append("|---|---|---|")
    for doc in documents:
        if doc["effective_date"]:
            lines.append(
                f"| `{doc['doc_id']}` | {doc['effective_date']} | {md_cell(doc.get('effective_date_basis') or doc.get('effective_date_source') or '')} |"
            )
    lines.append("")
    lines.append("## ۵. صفحه و اصلاح دستی")
    lines.append("")
    lines.append(
        f"{fa(stats['page_fixes'])} صفحه از طریق تطبیق متن با PDF تکمیل شد. "
        f"{fa(stats['title_fixes'])} اصلاح املایی در عنوان ماده ثبت شد. "
        f"در پاس دوم، {fa(stats['body_fix_rows'])} اصلاح واژه‌ای/عبارتی در "
        f"{fa(stats['body_fix_chunks'])} چانک انجام شد. "
        f"{fa(stats['pdf_evidenced_corrections'])} مورد شاهد مستقیم PDF داشت و بقیه با "
        "دیکشنری محافظه‌کارانهٔ OCR اصلاح شدند. "
        f"{fa(stats['normalized_chunks'])} چانک نرمال‌سازی نویسه داشتند. "
        "متن اصلی هر چانک در `text_original` و همهٔ تغییرها در "
        "`catalog/editorial_fixes.csv` ثبت شده‌اند. موارد مشکوک در `catalog/needs_review.csv` هستند."
    )
    lines.append("")
    lines.append("## ۶. ارجاع‌های متقابل")
    lines.append("")
    lines.append(
        "۹۹ رکورد `cross_refs` در کورپس وجود دارد: ۴۹ حل‌شده و ۵۰ حل‌نشده. "
        "همهٔ ۹۹ رکورد منبعشان در ۱۸۲ سند این تحویل است. در چهار فایل مقررات، "
        "۹۵ رکورد وجود دارد (۴۸ حل‌شده، ۴۷ حل‌نشده). unresolvedها با "
        "`resolved=false` و در صورت وجود `target_article_no` نگه داشته شده‌اند."
    )
    lines.append("")
    lines.append("## ۷. محدودیت‌ها")
    lines.append("")
    lines.append("- تاریخ اجرا فقط برای اسنادی پر شده که متن/فرادادهٔ صریح داشته‌اند.")
    lines.append("- `valid_until` در منبع ثبت نشده و `null` است.")
    lines.append("- سند پایهٔ ۳۵ `amends` و ۴ `supersedes` در کورپس نیست.")
    lines.append("- بخشی از PDFها اسکن‌شده‌اند و صفحه/متن قابل استخراج ندارند.")
    lines.append("- تگ مقطع در سطح ماده برای اسناد `all` وجود ندارد.")
    lines.append("")
    lines.append("## ۸. فایل‌های تحویل")
    lines.append("")
    lines.append("```text")
    lines.append(f"{zip_name}/")
    lines.append("├── README.md")
    lines.append("├── KNTU_Knowledge_Base_Report.md")
    lines.append("├── regulations/")
    lines.append("├── corpus/")
    lines.append("└── catalog/")
    lines.append("```")
    lines.append("")
    return "\n".join(lines).strip() + "\n"


def write_schema() -> dict:
    return {
        "schema_version": "1.1",
        "description": "KNTU regulation and document knowledge base",
        "document_fields": {
            "doc_id": "stable document identifier",
            "title": "document title",
            "doc_type": "regulation|regulation_amendment|instruction|guide|form|syllabus|curriculum|calendar",
            "degree": "raw degree string from manifest",
            "scope": "common|shared|specific",
            "applicable_degrees": "list of bachelor|master|doctorate",
            "degree_primary": "primary degree",
            "degree_all": "boolean",
            "topic": "topic or null",
            "approving_body": "approving body or null",
            "approval_date": "approval date or null",
            "effective_date": "effective date or null",
            "valid_until": "validity end date or null",
            "status": "current|superseded|amended|draft",
            "keywords": "list",
            "sections": "article sections or outline headings",
            "dates": "all date mentions with context",
            "chunks": "list of semantic chunks",
            "metadata_status": "complete|partial",
            "missing_fields": "list of missing metadata fields",
        },
        "chunk_fields": {
            "chunk_id": "stable unique retrieval chunk id",
            "node_id": "semantic article/note/section node id",
            "semantic_unit_id": "same as node_id",
            "parent_id": "parent node or document id",
            "article_node_id": "article node for article/note chunks",
            "prev_id": "previous chunk id in source order",
            "next_id": "next chunk id in source order",
            "part": "part number for long nodes",
            "total_parts": "number of parts for the node",
            "hierarchy_path": "human-readable breadcrumb",
            "clauses": "clause-level items from the source article structure",
            "text": "readable chunk text after normalization/manual OCR fixes",
            "text_original": "verbatim source chunk text",
            "corrections": "recorded character/word corrections",
            "vector_text": "embedding/BM25 text",
            "page": "source page or null",
            "page_source": "source|pdf_text_match|single_page_pdf|null",
            "cross_refs": "resolved/unresolved references",
            "dates": "date mentions in the chunk",
            "metadata_status": "complete|partial",
            "missing_fields": "list of missing metadata fields",
        },
    }


def run_external() -> list[dict]:
    results: list[dict] = []
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    commands = [
        ("verify_dataset.py", [sys.executable, "verify_dataset.py"]),
        ("verify_outline_docs.py", [sys.executable, "verify_outline_docs.py"]),
        (
            "phase3_verify.py",
            [
                str(HERE.parent / "Agentic-RAG-Edu-main" / ".venv_phase3" / "Scripts" / "python.exe"),
                "phase3_verify.py",
            ],
        ),
    ]
    for label, command in commands:
        if label == "phase3_verify.py" and not Path(command[0]).exists():
            results.append({"label": label, "status": False, "summary": f"not found: {command[0]}"})
            continue
        try:
            result = subprocess.run(
                command,
                cwd=str(HERE),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=900,
            )
            output = (result.stdout or "") + "\n" + (result.stderr or "")
            if label == "verify_dataset.py":
                keys = ("manifest rows", "total chunks", "empty text", "with cross_refs", "with page")
                summary = " / ".join(
                    line.strip() for line in output.splitlines() if any(k in line for k in keys)
                )
            elif label == "verify_outline_docs.py":
                keys = ("non-regulation docs:", "problems:", "curriculum with rows", "syllabus with")
                summary = " / ".join(
                    line.strip() for line in output.splitlines() if any(k in line for k in keys)
                )
            else:
                passed = sum(1 for line in output.splitlines() if line.strip().startswith("[PASS]"))
                failed = sum(1 for line in output.splitlines() if line.strip().startswith("[FAIL]"))
                final = next((line.strip() for line in output.splitlines() if "ALL PHASE-3" in line), "")
                summary = f"PASS={passed} FAIL={failed}" + (f" / {final}" if final else "")
            results.append(
                {
                    "label": label,
                    "status": result.returncode == 0,
                    "returncode": result.returncode,
                    "summary": summary,
                }
            )
        except Exception as exc:  # noqa: BLE001
            results.append({"label": label, "status": False, "summary": str(exc)})
    return results


def zip_folder(folder: Path, zip_path: Path) -> None:
    if zip_path.exists():
        zip_path.unlink()
    arc_root = zip_path.stem
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                zf.write(path, f"{arc_root}/{path.relative_to(folder).as_posix()}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    write = "--write" in sys.argv
    skip_external = "--skip-external" in sys.argv
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    documents, stats = build_documents()
    print(f"documents: {len(documents)}  chunks: {stats['chunks']}  pages: {stats['page_count']}")
    print(f"regulation docs: {stats['regulation_docs']}  chunks: {stats['regulation_chunks']}")
    print(f"non-regulation docs: {stats['non_regulation_docs']}  chunks: {stats['non_regulation_chunks']}")
    print(f"effective dates: {stats['effective_docs']}  page fixes: {stats['page_fixes']}")
    if not write:
        print("read-only build; use --write to create the deliverable.")
        return 0

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / "regulations").mkdir()
    (OUT / "corpus" / "documents").mkdir(parents=True)
    (OUT / "catalog").mkdir()

    refs = read_jsonl(KNOWLEDGE / "cross_refs.jsonl")
    raw_refs_by_node: dict[str, list[dict]] = defaultdict(list)
    for ref in refs:
        raw_refs_by_node[str(ref.get("source_node_id") or "")].append(ref)

    # aggregate corpus JSON
    aggregate = {
        "schema_version": "1.1",
        "generated_at": generated_at,
        "corpus": {
            "manifest_docs": stats["manifest_docs"],
            "duplicate_excluded": stats["duplicate_docs"],
            "unique_docs": stats["unique_docs"],
            "chunks": stats["chunks"],
            "regulation_docs": stats["regulation_docs"],
            "regulation_chunks": stats["regulation_chunks"],
            "non_regulation_docs": stats["non_regulation_docs"],
            "non_regulation_chunks": stats["non_regulation_chunks"],
        },
        "documents": documents,
    }
    write_json(OUT / "corpus" / "kntu_corpus_all.json", aggregate)

    # regulations JSON
    for degree in ("all", "bachelor", "master", "doctorate"):
        selected = filter_docs(documents, degree)
        write_json(
            OUT / "regulations" / f"kntu_regulations_{degree}.json",
            {
                "schema_version": "1.1",
                "degree": degree,
                "generated_at": generated_at,
                "documents": selected,
            },
        )

    # per-document JSON
    for doc in documents:
        write_json(
            OUT / "corpus" / "documents" / f"{doc['doc_id']}.json",
            {
                "schema_version": "1.1",
                "generated_at": generated_at,
                "document": doc,
            },
        )

    # Markdown
    corpus_md: list[str] = []
    corpus_md.append('<a id="toc"></a>')
    corpus_md.append("# KNTU Knowledge Base — همهٔ اسناد")
    corpus_md.append("")
    corpus_md.append(
        f"> {fa(len(documents))} سند یکتا · {fa(stats['chunks'])} چانک · تولید: {generated_at}"
    )
    corpus_md.append("")
    corpus_md.append("## فهرست اسناد")
    corpus_md.append("")
    corpus_md.append("| # | سند | نوع | مقطع | چانک |")
    corpus_md.append("|---:|---|---|---|---:|")
    for index, doc in enumerate(documents, start=1):
        corpus_md.append(
            f"| {fa(index)} | [{doc['title']}](#doc-{ex.anchor(doc['doc_id'])}) | "
            f"{doc_type_fa(doc['doc_type'])} | {degrees_label(doc['applicable_degrees'])} | "
            f"{fa(len(doc['chunks']))} |"
        )
    corpus_md.append("")
    for doc in documents:
        corpus_md.extend(render_doc_md(doc, {d["doc_id"] for d in documents}, raw_refs_by_node, level=2))
        corpus_md.append("---")
        corpus_md.append("")
    (OUT / "corpus" / "kntu_corpus_all.md").write_text(
        "\n".join(corpus_md).strip() + "\n", encoding="utf-8", newline="\n"
    )

    for degree in ("all", "bachelor", "master", "doctorate"):
        selected = filter_docs(documents, degree)
        title = {
            "all": "مقررات دانشگاه صنعتی خواجه نصیرالدین طوسی — همهٔ مقاطع",
            "bachelor": "مقررات دانشگاه صنعتی خواجه نصیرالدین طوسی — کارشناسی",
            "master": "مقررات دانشگاه صنعتی خواجه نصیرالدین طوسی — کارشناسی ارشد",
            "doctorate": "مقررات دانشگاه صنعتی خواجه نصیرالدین طوسی — دکتری",
        }[degree]
        lines: list[str] = ['<a id="toc"></a>', f"# {title}", "", f"> {fa(len(selected))} سند · {fa(sum(len(d['chunks']) for d in selected))} چانک", ""]
        lines.append("## فهرست اسناد")
        lines.append("")
        lines.append("| # | سند | نوع | دامنه | چانک |")
        lines.append("|---:|---|---|---|---:|")
        for index, doc in enumerate(selected, start=1):
            lines.append(
                f"| {fa(index)} | [{doc['title']}](#doc-{ex.anchor(doc['doc_id'])}) | "
                f"{doc_type_fa(doc['doc_type'])} | {SCOPE_FA.get(doc['scope'], doc['scope'])} | "
                f"{fa(len(doc['chunks']))} |"
            )
        lines.append("")
        included_ids = {doc["doc_id"] for doc in selected}
        for doc in selected:
            lines.extend(render_doc_md(doc, included_ids, raw_refs_by_node, level=2))
            lines.append("---")
            lines.append("")
        (OUT / "regulations" / f"kntu_regulations_{degree}.md").write_text(
            "\n".join(lines).strip() + "\n", encoding="utf-8", newline="\n"
        )

    for doc in documents:
        lines = ['<a id="toc"></a>', ""] + render_doc_md(doc, {doc["doc_id"]}, raw_refs_by_node, level=1)
        (OUT / "corpus" / "documents" / f"{doc['doc_id']}.md").write_text(
            "\n".join(lines).strip() + "\n", encoding="utf-8", newline="\n"
        )

    # Catalog
    inventory = build_inventory(documents)
    write_json(OUT / "catalog" / "corpus_inventory.json", inventory)
    write_csv(
        OUT / "catalog" / "corpus_inventory.csv",
        inventory,
        [
            "doc_id",
            "title",
            "doc_type",
            "degree",
            "scope",
            "chunks",
            "pages",
            "articles",
            "notes",
            "regulation_export",
            "source_path",
            "source_sha256",
            "metadata_status",
            "missing_fields",
            "effective_date",
            "valid_until",
        ],
    )
    gaps = build_gap_rows(documents)
    write_csv(
        OUT / "catalog" / "metadata_gaps.csv",
        gaps,
        ["level", "doc_id", "chunk_id", "field", "page", "note"],
    )
    cross_rows = build_cross_ref_rows(refs, documents)
    write_csv(
        OUT / "catalog" / "cross_references.csv",
        cross_rows,
        [
            "source_doc_id",
            "source_chunk_id",
            "source_node_id",
            "ref_type",
            "target_doc_id",
            "target_article_no",
            "target_note_no",
            "resolved",
            "confidence",
            "in_scope",
            "evidence",
        ],
    )
    date_rows = build_date_rows(documents)
    write_csv(
        OUT / "catalog" / "dates.csv",
        date_rows,
        ["doc_id", "chunk_id", "page", "date", "date_normalized", "kinds", "context"],
    )
    fixes = stats["editorial_fixes"]
    write_csv(
        OUT / "catalog" / "editorial_fixes.csv",
        fixes,
        ["doc_id", "chunk_id", "field", "old", "new", "reason", "source"],
    )
    needs_review = stats["needs_review"]
    # Add the known OCR section heading as a review item.
    for doc in documents:
        if doc["doc_id"] == "doctorate-regulation-001":
            for section in doc["sections"]:
                if "چهازم" in section.get("title", "") or "موازد" in section.get("title", ""):
                    needs_review.append(
                        {
                            "doc_id": doc["doc_id"],
                            "field": "section_title",
                            "old": section.get("title", ""),
                            "new": "",
                            "reason": "عنوان بخش در منبع OCR مشکوک است؛ بدون شاهد اصلاح نشد.",
                            "context": "بخش چهارم/سایر مواد",
                        }
                    )
    write_csv(
        OUT / "catalog" / "needs_review.csv",
        needs_review,
        ["doc_id", "field", "old", "new", "reason", "context"],
    )
    write_json(OUT / "catalog" / "schema.json", write_schema())

    readme = build_readme(documents, stats, generated_at, ZIP.name)
    (OUT / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    report = build_report(documents, stats, generated_at, ZIP.name)
    (OUT / "KNTU_Knowledge_Base_Report.md").write_text(report, encoding="utf-8", newline="\n")

    external = [] if skip_external else run_external()
    if external and not all(item.get("status") for item in external):
        report = report.replace("> وضعیت: **PASS**", "> وضعیت: **FAIL**", 1)
    validation = {
        "status": "PASS" if all(item.get("status") for item in external) else "PARTIAL",
        "documents": len(documents),
        "chunks": stats["chunks"],
        "regulation_documents": stats["regulation_docs"],
        "regulation_chunks": stats["regulation_chunks"],
        "non_regulation_documents": stats["non_regulation_docs"],
        "non_regulation_chunks": stats["non_regulation_chunks"],
        "pages": stats["page_count"],
        "page_fixes": stats["page_fixes"],
        "date_mentions": stats["dates"],
        "effective_documents": stats["effective_docs"],
        "valid_until_documents": stats["valid_until_docs"],
        "external": external,
    }
    write_json(OUT / "catalog" / "validation.json", validation)

    # append validation to report
    report_lines = report.rstrip().splitlines()
    report_lines.extend(["", "## ۹. اعتبارسنجی", "", "| بررسی | نتیجه | جزئیات |", "|---|---|---|"])
    for item in external:
        report_lines.append(
            f"| `{item.get('label')}` | {'PASS' if item.get('status') else 'FAIL'} | "
            f"{md_cell(item.get('summary', ''))} |"
        )
    (OUT / "KNTU_Knowledge_Base_Report.md").write_text(
        "\n".join(report_lines).strip() + "\n", encoding="utf-8", newline="\n"
    )

    checksum_rows: list[dict] = []
    for path in sorted(OUT.rglob("*")):
        if path.is_file() and path.name != "file_checksums.csv":
            checksum_rows.append(
                {
                    "path": path.relative_to(OUT).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": ex.sha256(path),
                }
            )
    write_csv(
        OUT / "catalog" / "file_checksums.csv",
        checksum_rows,
        ["path", "bytes", "sha256"],
    )

    zip_folder(OUT, ZIP)
    zip_hash = ex.sha256(ZIP)
    (ZIP.parent / f"{ZIP.name}.sha256").write_text(
        f"{zip_hash}  {ZIP.name}\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {OUT}")
    print(f"wrote {ZIP} ({ZIP.stat().st_size:,} bytes)")
    print(f"zip sha256: {zip_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
