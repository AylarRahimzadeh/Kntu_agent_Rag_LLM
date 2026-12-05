"""Phase 3.5 — professor-facing export of KNTU regulations.

Builds four JSON and four Markdown files from the frozen Phase-3 knowledge
files.  The script never writes to ``manifest.csv``, ``chunks.jsonl``,
``articles.jsonl`` or ``cross_refs.jsonl`` and never touches
``final_database/``.

Usage
-----
    python phase3_5_export.py --preflight
    python phase3_5_export.py --write

``--preflight`` is read-only.  ``--write`` first copies the current inputs to
``export/backups/pre-export-<timestamp>/`` and then writes the eight data
files plus ``README.md`` atomically.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

HERE = Path(__file__).resolve().parent
KNOWLEDGE = HERE / "knowledge"
EXPORT = HERE / "export"

MANIFEST = HERE / "manifest.csv"
CHUNKS = KNOWLEDGE / "chunks.jsonl"
ARTICLES = KNOWLEDGE / "articles.jsonl"
CROSS_REFS = KNOWLEDGE / "cross_refs.jsonl"
GOLD = KNOWLEDGE / "gold_questions.jsonl"

EXPORT_TYPES = {"regulation", "regulation_amendment", "instruction"}
DEGREES = ("bachelor", "master", "doctorate")
DEGREE_ORDER = {"all": 0, "bachelor": 1, "master": 2, "doctorate": 3}
SCOPE_ORDER = {"common": 0, "shared": 1, "specific": 2}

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
    "unresolved_cross_refs",
]

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
EN_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)

DEGREE_FA = {
    "all": "همه مقاطع",
    "bachelor": "کارشناسی",
    "master": "کارشناسی ارشد",
    "doctorate": "دکتری",
}
SCOPE_FA = {
    "common": "مشترک همه مقاطع",
    "shared": "مشترک بین مقاطع",
    "specific": "اختصاصی مقطع",
}
DOC_TYPE_FA = {
    "regulation": "مقرره",
    "regulation_amendment": "الحاقیه/اصلاحیه",
    "instruction": "دستورالعمل",
}
STATUS_FA = {
    "current": "جاری",
    "superseded": "منسوخ",
    "amended": "اصلاح‌شده",
    "draft": "پیش‌نویس",
}
REF_TYPE_FA = {
    "within_doc": "درون‌سندی",
    "cross_doc": "بین‌اسنادی",
    "amends": "الحاق/اصلاح",
    "supersedes": "نسخ",
}
CONFIDENCE_FA = {"high": "بالا", "medium": "متوسط", "low": "پایین"}
NON_REG_FA = {
    "form": "فرم",
    "syllabus": "سیلابس",
    "curriculum": "سرفصل/برنامه درسی",
    "guide": "راهنما",
    "calendar": "تقویم",
}


def fa(value: object) -> str:
    return str(value).translate(FA_DIGITS)


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def read_manifest() -> list[dict]:
    with MANIFEST.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def clean_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text in ("", "-", "None", "null"):
        return None
    return text


def parse_int(value: object) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if text in ("", "-"):
        return None
    text = text.translate(EN_DIGITS)
    try:
        return int(text)
    except ValueError:
        return None


def split_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        items: Iterable[object] = value
    else:
        items = str(value).split("|")
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item).strip()
        if text in ("", "-"):
            continue
        if text not in seen:
            seen.add(text)
            out.append(text)
    return out


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def anchor(value: object) -> str:
    text = str(value).replace(":", "-")
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")


def doc_degrees(row: dict) -> tuple[list[str], str, bool]:
    if str(row.get("degree_all", "")).strip().lower() == "yes":
        return list(DEGREES), "all", True
    degrees = [d.strip().lower() for d in str(row.get("degree", "")).split("|") if d.strip()]
    if not degrees:
        degrees = ["all"]
    return degrees, degrees[0], False


def doc_scope(row: dict) -> str:
    _, _, all_flag = doc_degrees(row)
    if all_flag:
        return "common"
    degrees, _, _ = doc_degrees(row)
    return "shared" if len(degrees) > 1 else "specific"


def degrees_label(degrees: list[str]) -> str:
    if set(degrees) == set(DEGREES):
        return DEGREE_FA["all"]
    return " و ".join(DEGREE_FA.get(d, d) for d in degrees)


def derive_heading(text: str, fallback: str, *, prefer_sentence: bool = False) -> str:
    line = next((ln.strip() for ln in str(text).splitlines() if ln.strip()), "")
    line = re.sub(r"^[#*\s]+", "", line)
    line = re.sub(r"^\d+[\.\-]\s*", "", line)
    line = line.replace("**", "").strip()
    if not line:
        return fallback
    if line.startswith("صفحه"):
        return fallback
    dot = line.find(".")
    colon = line.find(":")
    if prefer_sentence and 0 < dot <= 80:
        cut = line[:dot]
    elif line.startswith(("تبصره", "الحاق", "بند")) and colon > 0:
        cut = line[:colon]
    else:
        boundaries = [index for index in (dot, colon) if index > 0]
        cut = line[: min(boundaries)] if boundaries else line
    cut = cut.strip("*# ").strip()
    if "بسمه تعالی" in cut or cut.startswith("صفحه"):
        return fallback
    if 2 <= len(cut) <= 80:
        return cut
    return fallback


def parse_note_no(value: object) -> int | None:
    """Return a real note number; the parser's 0 sentinel means unnumbered."""
    number = parse_int(value)
    return None if number == 0 else number


def parse_target_note(target_node_id: object) -> int | None:
    if not target_node_id:
        return None
    match = re.search(r":n(\d+)(?:[a-z])?(?::p\d+)?$", str(target_node_id))
    if not match:
        return None
    number = int(match.group(1))
    return None if number == 0 else number


def chunk_part(chunk_id: str) -> int:
    match = re.search(r":p(\d+)$", chunk_id)
    return int(match.group(1)) if match else 1


def make_hierarchy(doc_title: str, chunk: dict, section_index: int = 1) -> str:
    parts = [doc_title]
    kind = chunk.get("chunk_kind") or ""
    article_no = parse_int(chunk.get("article_no"))
    note_no = parse_int(chunk.get("note_no"))
    clause_no = parse_int(chunk.get("clause_no"))
    if kind in ("article", "note"):
        if article_no is not None:
            parts.append(f"ماده {fa(article_no)}")
        if note_no not in (None, 0):
            parts.append(f"تبصره {fa(note_no)}")
        elif kind == "note":
            parts.append("تبصره (بدون شماره)")
        if clause_no is not None:
            parts.append(f"بند {fa(clause_no)}")
    elif kind == "amendment":
        parts.append("الحاقیه")
        if article_no is not None:
            parts.append(f"ماده {fa(article_no)}")
    elif kind == "section":
        heading = derive_heading(
            chunk.get("text", ""),
            f"بخش {fa(section_index)}",
            prefer_sentence=True,
        )
        parts.append(heading.replace(" > ", " "))
    elif kind == "body":
        parts.append("پیوست")
    else:
        parts.append(kind or "بخش")
    return " > ".join(parts)


def make_vector_text(chunk: dict) -> str:
    parts: list[str] = []
    title = str(chunk.get("title") or "").strip()
    if title:
        parts.append(f"سند: {title}")
    year = str(chunk.get("year") or "").strip()
    if year and year != "-":
        parts.append(f"سال: {fa(year)} ({year})")
    article_no = parse_int(chunk.get("article_no"))
    note_no = parse_int(chunk.get("note_no"))
    clause_no = parse_int(chunk.get("clause_no"))
    if article_no:
        parts.append(f"ماده {fa(article_no)} ({article_no})")
    if note_no:
        parts.append(f"تبصره {fa(note_no)} ({note_no})")
    if clause_no:
        parts.append(f"بند {fa(clause_no)} ({clause_no})")
    keywords = chunk.get("keywords") or []
    if keywords:
        parts.append("کلیدواژه: " + "، ".join(str(k) for k in keywords[:12]))
    parts.append(str(chunk.get("text") or ""))
    return "\n".join(parts)


def make_ref(raw: dict) -> dict:
    resolved = bool(raw.get("resolved"))
    return {
        "target_doc_id": clean_text(raw.get("target_doc_id")) if resolved else None,
        "target_article_no": parse_int(raw.get("target_article_no")),
        "target_note_no": parse_target_note(raw.get("target_node_id")),
        "resolved": resolved,
        "ref_type": str(raw.get("ref_type") or ""),
        "confidence": str(raw.get("confidence") or ""),
    }


def dedupe_refs(refs: list[dict]) -> list[dict]:
    out: list[dict] = []
    seen: set[tuple] = set()
    for ref in refs:
        key = (
            ref.get("target_doc_id"),
            ref.get("target_article_no"),
            ref.get("target_note_no"),
            ref.get("resolved"),
            ref.get("ref_type"),
            ref.get("confidence"),
        )
        if key not in seen:
            seen.add(key)
            out.append(ref)
    return out


def chunk_missing(chunk: dict, doc_row: dict, raw_refs: list[dict]) -> tuple[str, list[str]]:
    missing: list[str] = []
    if not chunk.get("page"):
        missing.append("page")
    if parse_int(doc_row.get("article_count")) and chunk.get("article_no") is None:
        missing.append("article_no")
    if chunk.get("chunk_kind") == "note" and chunk.get("note_no") in (None, 0):
        missing.append("note_no")
    if chunk.get("chunk_kind") == "clause" and chunk.get("clause_no") is None:
        missing.append("clause_no")
    for field in ("approving_body", "approval_date", "topic"):
        if not clean_text(doc_row.get(field)):
            missing.append(field)
    if not clean_text(doc_row.get("effective_date")):
        missing.append("effective_date")
    if not clean_text(doc_row.get("valid_until")):
        missing.append("valid_until")
    if not chunk.get("keywords"):
        missing.append("keywords")
    if any(not ref.get("resolved") for ref in raw_refs):
        missing.append("unresolved_cross_refs")
    missing = sorted(set(missing), key=MISSING_ORDER.index)
    return ("partial" if missing else "complete"), missing


def load_articles_meta() -> tuple[dict[str, dict[int, str]], dict[str, list[dict]], list[dict]]:
    records = read_jsonl(ARTICLES)
    titles: dict[str, dict[int, str]] = defaultdict(dict)
    sections: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        doc_id = str(record.get("doc_id") or "")
        for article in record.get("articles") or []:
            number = parse_int(article.get("article_no"))
            if number is not None:
                titles[doc_id][number] = str(article.get("title") or "")
        for section in record.get("sections") or []:
            sections[doc_id].append(
                {
                    "title": str(section.get("title") or "").strip(),
                    "page": parse_int(section.get("page")),
                    "from_article": parse_int(section.get("from_article")),
                }
            )
        sections[doc_id].sort(
            key=lambda item: (
                item["from_article"] is None,
                item["from_article"] or 0,
            )
        )
    return titles, sections, records


def build_documents() -> tuple[list[dict], dict]:
    rows = read_manifest()
    chunks = read_jsonl(CHUNKS)
    refs = read_jsonl(CROSS_REFS)
    titles, sections, article_records = load_articles_meta()

    eligible = [
        row
        for row in rows
        if row.get("doc_type") in EXPORT_TYPES and not str(row.get("duplicate_of", "")).strip()
    ]
    duplicates = [
        row
        for row in rows
        if row.get("doc_type") in EXPORT_TYPES and str(row.get("duplicate_of", "")).strip()
    ]
    doc_ids = {row["doc_id"] for row in eligible}

    chunks_by_doc: dict[str, list[dict]] = defaultdict(list)
    for chunk in chunks:
        chunks_by_doc[chunk["doc_id"]].append(chunk)

    refs_by_node: dict[str, list[dict]] = defaultdict(list)
    for ref in refs:
        refs_by_node[str(ref.get("source_node_id") or "")].append(ref)

    documents: list[dict] = []
    for row in sorted(
        eligible,
        key=lambda item: (
            SCOPE_ORDER[doc_scope(item)],
            DEGREE_ORDER.get(doc_degrees(item)[1], 9),
            item["doc_id"],
        ),
    ):
        doc_id = row["doc_id"]
        degrees, primary, all_flag = doc_degrees(row)
        scope = doc_scope(row)
        doc_title = str(row.get("title") or "").strip()
        doc_chunks = chunks_by_doc.get(doc_id, [])
        doc_sections = sections.get(doc_id, [])

        section_counter = 0
        chunk_objects: list[dict] = []
        for source_chunk in doc_chunks:
            raw_refs = refs_by_node.get(str(source_chunk.get("node_id") or ""), [])
            chunk = {
                "chunk_id": source_chunk["chunk_id"],
                "doc_id": doc_id,
                "node_id": source_chunk["node_id"],
                "parent_id": source_chunk.get("parent_id") or doc_id,
                "hierarchy_path": "",
                "article_no": parse_int(source_chunk.get("article_no")),
                "article_title": "",
                "note_no": parse_note_no(source_chunk.get("note_no")),
                "clause_no": parse_int(source_chunk.get("clause_no")),
                "text": str(source_chunk.get("text") or ""),
                "vector_text": "",
                "page": parse_int(source_chunk.get("page")),
                "cross_refs": dedupe_refs([make_ref(ref) for ref in raw_refs]),
                "keywords": split_list(source_chunk.get("keywords")),
                "quality": str(source_chunk.get("quality") or ""),
                "metadata_status": "",
                "missing_fields": [],
                "scope": scope,
                "applicable_degrees": list(degrees),
                "degree_primary": primary,
                "degree_all": all_flag,
                "chunk_kind": str(source_chunk.get("chunk_kind") or ""),
            }
            article_no = chunk["article_no"]
            if article_no is not None:
                chunk["article_title"] = titles.get(doc_id, {}).get(article_no, "")
            if chunk["chunk_kind"] == "section":
                section_counter += 1
            chunk["hierarchy_path"] = make_hierarchy(doc_title, source_chunk, section_counter)
            vector_source = dict(source_chunk)
            vector_source["keywords"] = chunk["keywords"]
            chunk["vector_text"] = make_vector_text(vector_source)
            status, missing = chunk_missing(chunk, row, raw_refs)
            chunk["metadata_status"] = status
            chunk["missing_fields"] = missing
            chunk_objects.append(chunk)

        documents.append(
            {
                "doc_id": doc_id,
                "title": doc_title,
                "doc_type": row["doc_type"],
                "scope": scope,
                "applicable_degrees": list(degrees),
                "degree_primary": primary,
                "degree_all": all_flag,
                "topic": clean_text(row.get("topic")),
                "approving_body": clean_text(row.get("approving_body")),
                "approval_date": clean_text(row.get("approval_date")),
                "effective_date": clean_text(row.get("effective_date")),
                "valid_until": clean_text(row.get("valid_until")),
                "status": clean_text(row.get("status")) or "current",
                "supersedes": split_list(row.get("supersedes")),
                "amends": split_list(row.get("amends")),
                "keywords": split_list(row.get("keywords")),
                "sections": doc_sections,
                "chunks": chunk_objects,
            }
        )

    # ---- statistics -------------------------------------------------
    all_chunks = [chunk for doc in documents for chunk in doc["chunks"]]
    in_scope_refs = [ref for ref in refs if ref.get("source_doc_id") in doc_ids]
    outside_refs = [ref for ref in refs if ref.get("source_doc_id") not in doc_ids]
    per_degree: dict[str, dict] = {}
    for degree in ("all", "bachelor", "master", "doctorate"):
        selected = (
            documents
            if degree == "all"
            else [doc for doc in documents if degree in doc["applicable_degrees"]]
        )
        selected_ids = {doc["doc_id"] for doc in selected}
        selected_chunks = [chunk for doc in selected for chunk in doc["chunks"]]
        degree_refs = [ref for ref in refs if ref.get("source_doc_id") in selected_ids]
        per_degree[degree] = {
            "docs": len(selected),
            "chunks": len(selected_chunks),
            "refs": len(degree_refs),
            "resolved": sum(1 for ref in degree_refs if ref.get("resolved")),
            "unresolved": sum(1 for ref in degree_refs if not ref.get("resolved")),
        }

    article_docs = [
        record
        for record in article_records
        if record.get("doc_id") in doc_ids and record.get("articles")
    ]
    article_count = sum(len(record.get("articles") or []) for record in article_docs)
    note_count = sum(
        len(article.get("notes") or [])
        for record in article_docs
        for article in record.get("articles") or []
    )
    missing_counts = Counter(
        field for chunk in all_chunks for field in chunk["missing_fields"]
    )
    status_counts = Counter(chunk["metadata_status"] for chunk in all_chunks)
    stats = {
        "manifest_rows": len(rows),
        "eligible_before": len(eligible) + len(duplicates),
        "duplicates": len(duplicates),
        "duplicate_ids": [row["doc_id"] for row in duplicates],
        "doc_count": len(documents),
        "chunk_count": len(all_chunks),
        "unique_chunks": len({chunk["chunk_id"] for chunk in all_chunks}),
        "page_count": sum(1 for chunk in all_chunks if chunk.get("page")),
        "article_docs": len(article_docs),
        "article_count": article_count,
        "note_count": note_count,
        "refs_total": len(refs),
        "refs_in_scope": len(in_scope_refs),
        "refs_outside": len(outside_refs),
        "refs_resolved": sum(1 for ref in in_scope_refs if ref.get("resolved")),
        "refs_unresolved": sum(1 for ref in in_scope_refs if not ref.get("resolved")),
        "refs_total_resolved": sum(1 for ref in refs if ref.get("resolved")),
        "refs_total_unresolved": sum(1 for ref in refs if not ref.get("resolved")),
        "per_degree": per_degree,
        "missing_counts": dict(missing_counts),
        "status_counts": dict(status_counts),
        "article_docs_detail": [
            {
                "doc_id": record["doc_id"],
                "articles": len(record.get("articles") or []),
                "notes": sum(
                    len(article.get("notes") or [])
                    for article in record.get("articles") or []
                ),
            }
            for record in article_docs
        ],
    }
    return documents, stats


def filter_documents(documents: list[dict], degree: str) -> list[dict]:
    if degree == "all":
        return list(documents)
    return [doc for doc in documents if degree in doc["applicable_degrees"]]


def build_payload(degree: str, documents: list[dict], generated_at: str) -> dict:
    return {
        "schema_version": "1.0",
        "degree": degree,
        "generated_at": generated_at,
        "documents": documents,
    }


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def write_json(path: Path, payload: dict) -> None:
    write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def copy_with_hash(src: Path, dst: Path, lines: list[str]) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    lines.append(f"{sha256(dst)}  {dst.relative_to(EXPORT).as_posix()}")


def backup_inputs() -> Path:
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = EXPORT / "backups" / f"pre-export-{timestamp}"
    (backup_dir / "knowledge").mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    copy_with_hash(MANIFEST, backup_dir / "manifest.csv", lines)
    copy_with_hash(CHUNKS, backup_dir / "knowledge" / "chunks.jsonl", lines)
    copy_with_hash(ARTICLES, backup_dir / "knowledge" / "articles.jsonl", lines)
    copy_with_hash(CROSS_REFS, backup_dir / "knowledge" / "cross_refs.jsonl", lines)
    if GOLD.exists():
        copy_with_hash(GOLD, backup_dir / "knowledge" / "gold_questions.jsonl", lines)

    existing = [
        path
        for path in sorted(EXPORT.glob("kntu_regulations_*"))
        if path.is_file()
    ]
    if existing:
        (backup_dir / "existing_export").mkdir(parents=True, exist_ok=True)
        for path in existing:
            copy_with_hash(
                path,
                backup_dir / "existing_export" / path.name,
                lines,
            )
    for name in ("README.md", "phase3_5_export_report.md"):
        path = EXPORT / name
        if path.exists():
            copy_with_hash(path, backup_dir / "existing_export" / name, lines)

    (backup_dir / "SHA256SUMS.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    return backup_dir


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------


def md_safe_text(text: str) -> str:
    text = str(text).replace("\r\n", "\n").replace("\r", "\n").strip()
    lines: list[str] = []
    for line in text.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("#"):
            line = line[: len(line) - len(stripped)] + "\\" + stripped
        lines.append(line)
    return "\n".join(lines)


def render_chunk_block(
    chunk: dict, total_parts: int, out: list[str], *, with_anchor: bool = True
) -> None:
    chunk_id = chunk["chunk_id"]
    if with_anchor:
        out.append(f'<a id="chunk-{anchor(chunk_id)}"></a>')
    part = chunk_part(chunk_id)
    if total_parts > 1:
        out.append(f"**بخش {fa(part)} از {fa(total_parts)}**")
        out.append("")
    out.append(md_safe_text(chunk["text"]))
    out.append("")
    page = fa(chunk["page"]) if chunk.get("page") else "—"
    missing = chunk.get("missing_fields") or []
    extra_missing = [m for m in missing if m not in ("effective_date", "valid_until")]
    footer = (
        f"**صفحه:** {page} · **شناسه:** `{chunk_id}` · "
        f"[پیوند داخلی](#chunk-{anchor(chunk_id)}) · "
        f"**فراداده:** {chunk['metadata_status']}"
    )
    if extra_missing:
        footer += " · **کمبود:** " + "، ".join(extra_missing)
    out.append(footer)
    out.append("")


def unique_refs(refs: list[dict]) -> list[dict]:
    out: list[dict] = []
    seen: set[tuple] = set()
    for ref in refs:
        key = (
            ref.get("source_node_id"),
            ref.get("ref_type"),
            ref.get("target_doc_id"),
            ref.get("target_article_no"),
            ref.get("target_note_no"),
            ref.get("resolved"),
            ref.get("confidence"),
        )
        if key not in seen:
            seen.add(key)
            out.append(ref)
    return out


def render_refs(
    node_id: str,
    chunks: list[dict],
    included_ids: set[str],
    raw_refs_by_node: dict[str, list[dict]],
    out: list[str],
) -> None:
    raw_refs = raw_refs_by_node.get(node_id, [])
    if not raw_refs:
        return
    out.append("**ارجاع‌های متقابل:**")
    out.append("")
    seen: set[tuple] = set()
    for ref in raw_refs:
        key = (
            ref.get("ref_type"),
            ref.get("target_doc_id"),
            ref.get("target_article_no"),
            ref.get("target_note_no"),
            ref.get("resolved"),
            ref.get("confidence"),
        )
        if key in seen:
            continue
        seen.add(key)
        ref_type = REF_TYPE_FA.get(str(ref.get("ref_type")), str(ref.get("ref_type") or "ارجاع"))
        target_doc = clean_text(ref.get("target_doc_id"))
        target_article = parse_int(ref.get("target_article_no"))
        target_note = parse_target_note(ref.get("target_node_id"))
        resolved = bool(ref.get("resolved"))
        confidence = CONFIDENCE_FA.get(str(ref.get("confidence")), str(ref.get("confidence") or "—"))
        if target_doc:
            target = f"`{target_doc}`"
            if target_article is not None:
                target += f"، ماده {fa(target_article)}"
            if target_note is not None:
                target += f"، تبصره {fa(target_note)}"
            if target_article is None:
                target += "، کل سند"
        elif target_article is not None:
            target = f"ماده {fa(target_article)} (سند مقصد در کورپس نیست)"
        else:
            target = "سند مقصد در کورپس نیست"
        state = "حل‌شده" if resolved else "حل‌نشده"
        line = f"- {ref_type} → {target} — {state} (اطمینان: {confidence})"
        if resolved and target_doc and target_doc in included_ids:
            if target_article is None:
                link = f"#doc-{anchor(target_doc)}"
            elif target_note is None:
                link = f"#doc-{anchor(target_doc)}-a{target_article}"
            else:
                link = f"#doc-{anchor(target_doc)}-a{target_article}-n{target_note}"
            line += f" · [مقصد]({link})"
        out.append(line)
    out.append("")


def note_groups(chunks: list[dict]) -> list[tuple[int | None, list[dict]]]:
    groups: dict[int | None, list[dict]] = defaultdict(list)
    for chunk in chunks:
        note_no = parse_int(chunk.get("note_no"))
        key = note_no if note_no not in (None, 0) else None
        groups[key].append(chunk)
    return sorted(groups.items(), key=lambda item: (item[0] is None, item[0] or 0))


def render_article(
    doc: dict,
    article_no: int,
    article_chunks: list[dict],
    note_chunks: list[dict],
    included_ids: set[str],
    raw_refs_by_node: dict[str, list[dict]],
    total_parts: dict[str, int],
    out: list[str],
) -> None:
    doc_id = doc["doc_id"]
    article_title = ""
    for chunk in article_chunks + note_chunks:
        if chunk.get("article_title"):
            article_title = chunk["article_title"]
            break
    out.append(f'<a id="doc-{anchor(doc_id)}-a{article_no}"></a>')
    heading = f"#### ماده {fa(article_no)}"
    if article_title:
        heading += f" — {article_title}"
    out.append(heading)
    out.append("")
    for chunk in article_chunks:
        render_chunk_block(chunk, total_parts.get(chunk["node_id"], 1), out)
    if article_chunks:
        render_refs(
            article_chunks[0]["node_id"],
            article_chunks,
            included_ids,
            raw_refs_by_node,
            out,
        )
    for note_no, chunks in note_groups(note_chunks):
        note_anchor = f"doc-{anchor(doc_id)}-a{article_no}-n{note_no if note_no is not None else 0}"
        out.append(f'<a id="{note_anchor}"></a>')
        if note_no is not None:
            out.append(f"##### تبصره {fa(note_no)}")
        else:
            out.append("##### تبصره (بدون شماره)")
        out.append("")
        for chunk in chunks:
            render_chunk_block(chunk, total_parts.get(chunk["node_id"], 1), out)
        render_refs(
            chunks[0]["node_id"],
            chunks,
            included_ids,
            raw_refs_by_node,
            out,
        )


def render_non_article_chunk(
    doc: dict,
    chunk: dict,
    section_index: int,
    included_ids: set[str],
    raw_refs_by_node: dict[str, list[dict]],
    total_parts: dict[str, int],
    out: list[str],
) -> None:
    kind = chunk.get("chunk_kind")
    heading = derive_heading(
        chunk.get("text", ""),
        "",
        prefer_sentence=(kind == "section"),
    )
    if kind == "amendment":
        if heading.startswith(("تبصره", "الحاق", "بند")):
            title = heading
        else:
            title = "الحاقیه"
            if chunk.get("article_no") is not None:
                title += f" ماده {fa(chunk['article_no'])}"
    elif kind == "section":
        title = heading or f"بخش {fa(section_index)}"
    elif kind == "body":
        if heading and not heading.startswith("این الحاقیه"):
            title = f"پیوست — {heading}"
        else:
            title = "پیوست"
    else:
        title = heading or (kind or "بخش")
    out.append(f'<a id="chunk-{anchor(chunk["chunk_id"])}"></a>')
    out.append(f"### {title}")
    out.append("")
    out.append(f"**مسیر:** `{chunk['hierarchy_path']}`")
    out.append("")
    node_parts = total_parts.get(chunk["node_id"], 1)
    render_chunk_block(chunk, node_parts, out, with_anchor=False)
    if chunk_part(chunk["chunk_id"]) >= node_parts:
        render_refs(
            chunk["node_id"],
            [chunk],
            included_ids,
            raw_refs_by_node,
            out,
        )


def render_document_md(
    doc: dict,
    included_ids: set[str],
    raw_refs_by_node: dict[str, list[dict]],
    out: list[str],
) -> None:
    doc_id = doc["doc_id"]
    chunks = doc["chunks"]
    total_parts: dict[str, int] = defaultdict(int)
    for chunk in chunks:
        total_parts[chunk["node_id"]] = max(
            total_parts[chunk["node_id"]], chunk_part(chunk["chunk_id"])
        )

    out.append(f'<a id="doc-{anchor(doc_id)}"></a>')
    out.append(f"## {doc['title']}")
    out.append("")
    out.append(
        f"**شناسه:** `{doc_id}` · **نوع:** {DOC_TYPE_FA.get(doc['doc_type'], doc['doc_type'])} · "
        f"**دامنه:** {SCOPE_FA.get(doc['scope'], doc['scope'])} · "
        f"**مقطع:** {degrees_label(doc['applicable_degrees'])}"
    )
    out.append("")
    out.append("| مشخصه | مقدار |")
    out.append("|---|---|")
    out.append(f"| مقطع | {degrees_label(doc['applicable_degrees'])} |")
    out.append(f"| مقطع اصلی | {DEGREE_FA.get(doc['degree_primary'], doc['degree_primary'])} |")
    out.append(f"| `degree_all` | {'بله' if doc['degree_all'] else 'خیر'} |")
    out.append(f"| موضوع | {doc['topic'] or 'ثبت نشده'} |")
    out.append(f"| مرجع تصویب | {doc['approving_body'] or 'ثبت نشده'} |")
    out.append(f"| تاریخ تصویب | {doc['approval_date'] or 'ثبت نشده'} |")
    out.append(f"| تاریخ اجرا | {doc['effective_date'] or 'ثبت نشده'} |")
    out.append(f"| اعتبار تا | {doc['valid_until'] or 'ثبت نشده'} |")
    out.append(f"| وضعیت | {STATUS_FA.get(doc['status'], doc['status'])} |")
    out.append(f"| نسخ | {('، '.join(f'`{x}`' for x in doc['supersedes'])) or 'ثبت نشده'} |")
    out.append(f"| اصلاح/الحاق | {('، '.join(f'`{x}`' for x in doc['amends'])) or 'ثبت نشده'} |")
    out.append(f"| کلیدواژه‌ها | {('، '.join(doc['keywords'])) or 'ثبت نشده'} |")
    out.append(f"| چانک‌ها | {fa(len(chunks))} |")
    out.append(
        f"| صفحه | {fa(sum(1 for c in chunks if c.get('page')))} از {fa(len(chunks))} |"
    )
    out.append("")

    raw_doc_refs = unique_refs(
        [
            ref
            for chunk in chunks
            for ref in raw_refs_by_node.get(chunk["node_id"], [])
        ]
    )
    unresolved_count = sum(1 for ref in raw_doc_refs if not ref.get("resolved"))
    if unresolved_count:
        out.append(
            f"> {fa(unresolved_count)} ارجاع متقابل حل‌نشده در این سند وجود دارد؛ "
            "این ارجاع‌ها حذف نشده‌اند و در پایان ماده/تبصرهٔ مربوط علامت خورده‌اند."
        )
        out.append("")
    if all(not c.get("page") for c in chunks):
        out.append("> صفحهٔ این سند در منبع قابل استخراج نبود؛ مقدار صفحه حدس زده نشده است.")
        out.append("")
    if doc_id == "doctorate-regulation-001":
        out.append(
            "> عنوان‌های بخش این سند عیناً از منبع استخراج شده‌اند و ممکن است "
            "در OCR مخدوش باشند؛ متن اصلاح نشده است."
        )
        out.append("")
    if doc_id == "all-regulation_amendment-001":
        out.append(
            "> در `manifest.csv` برای این سند ۵۴ تبصره شمارش شده، اما ۳۳ چانک در "
            "`chunks.jsonl` موجود است؛ متن‌های موجود بدون بازسازی منتشر می‌شوند."
        )
        out.append("")

    articles: dict[int, dict] = defaultdict(
        lambda: {"article_chunks": [], "note_chunks": []}
    )
    for chunk in chunks:
        if chunk.get("chunk_kind") in ("article", "note") and chunk.get("article_no") is not None:
            articles[chunk["article_no"]][f"{chunk['chunk_kind']}_chunks"].append(chunk)

    if articles:
        article_numbers = sorted(articles)
        out.append("<details>")
        out.append(f"<summary>فهرست ماده‌ها ({fa(len(article_numbers))} ماده)</summary>")
        out.append("")
        for number in article_numbers:
            title = ""
            for chunk in articles[number]["article_chunks"] + articles[number]["note_chunks"]:
                if chunk.get("article_title"):
                    title = chunk["article_title"]
                    break
            label = f"ماده {fa(number)}"
            if title:
                label += f" — {title}"
            out.append(f"- [{label}](#doc-{anchor(doc_id)}-a{number})")
        out.append("")
        out.append("</details>")
        out.append("")

        sections = doc.get("sections") or []
        current_section: int | None = None
        for number in article_numbers:
            section_index: int | None = None
            for index, section in enumerate(sections):
                from_article = section.get("from_article")
                if from_article is not None and number >= from_article:
                    section_index = index
            if section_index is not None and section_index != current_section:
                current_section = section_index
                section = sections[section_index]
                out.append(f"### {section['title']}")
                out.append("")
                if section.get("page"):
                    out.append(f"*صفحهٔ شروع: {fa(section['page'])}*")
                    out.append("")
            render_article(
                doc,
                number,
                articles[number]["article_chunks"],
                articles[number]["note_chunks"],
                included_ids,
                raw_refs_by_node,
                total_parts,
                out,
            )
    else:
        non_article = [
            chunk
            for chunk in chunks
            if chunk.get("chunk_kind") in ("amendment", "section", "body")
        ]
        if non_article:
            out.append("<details>")
            out.append(f"<summary>فهرست بخش‌ها ({fa(len(non_article))} بخش)</summary>")
            out.append("")
            for index, chunk in enumerate(non_article, start=1):
                heading = derive_heading(
                    chunk["text"],
                    "",
                    prefer_sentence=(chunk.get("chunk_kind") == "section"),
                )
                if chunk.get("chunk_kind") == "amendment":
                    label = heading if heading.startswith(("تبصره", "الحاق", "بند")) else "الحاقیه"
                    if not heading.startswith(("تبصره", "الحاق", "بند")) and chunk.get("article_no") is not None:
                        label += f" ماده {fa(chunk['article_no'])}"
                elif chunk.get("chunk_kind") == "section":
                    label = heading or f"بخش {fa(index)}"
                else:
                    label = "پیوست"
                out.append(f"- [{label}](#chunk-{anchor(chunk['chunk_id'])})")
            out.append("")
            out.append("</details>")
            out.append("")
            section_counter = 0
            for chunk in non_article:
                if chunk.get("chunk_kind") == "section":
                    section_counter += 1
                render_non_article_chunk(
                    doc,
                    chunk,
                    section_counter,
                    included_ids,
                    raw_refs_by_node,
                    total_parts,
                    out,
                )

    out.append("---")
    out.append("[بازگشت به فهرست اسناد](#toc)")
    out.append("")


def build_markdown(
    degree: str,
    documents: list[dict],
    raw_refs_by_node: dict[str, list[dict]],
    generated_at: str,
) -> str:
    title = {
        "all": "مقررات دانشگاه صنعتی خواجه نصیرالدین طوسی — همهٔ مقاطع",
        "bachelor": "مقررات دانشگاه صنعتی خواجه نصیرالدین طوسی — کارشناسی",
        "master": "مقررات دانشگاه صنعتی خواجه نصیرالدین طوسی — کارشناسی ارشد",
        "doctorate": "مقررات دانشگاه صنعتی خواجه نصیرالدین طوسی — دکتری",
    }[degree]
    included_ids = {doc["doc_id"] for doc in documents}
    out: list[str] = []
    out.append('<a id="toc"></a>')
    out.append(f"# {title}")
    out.append("")
    out.append(
        f"> **دامنه:** {fa(len(documents))} سند، {fa(sum(len(doc['chunks']) for doc in documents))} چانک  "
    )
    out.append(f"> **تولید:** {generated_at} · **نسخهٔ اسکیما:** ۱٫۰  ")
    out.append(
        "> **منبع:** `manifest.csv` + `knowledge/chunks.jsonl` + "
        "`knowledge/articles.jsonl` + `knowledge/cross_refs.jsonl`"
    )
    out.append("")
    out.append("## راهنمای خواندن")
    out.append("")
    out.append(
        "این فایل نسخهٔ انسانی و خوانای export است. هر سند با فراداده، بخش/فصل، "
        "ماده، تبصره و متن آمده است. `chunk_id` هر واحد در پایان آن آمده و به "
        "لنگر داخلی همان چانک وصل است."
    )
    out.append("")
    out.append(
        "برچسب `common` یعنی سند برای همهٔ مقاطع است؛ `shared` یعنی برای دو مقطع "
        "مشترک است؛ `specific` یعنی فقط برای مقطع همین فایل. سند `shared` در "
        "فایل هر دو مقطع تکرار می‌شود و سند `common` در همهٔ فایل‌ها."
    )
    out.append("")
    out.append(
        "مقدار «ثبت نشده» یعنی داده در منبع نبوده و ساخته نشده است. "
        "ارجاع‌های حل‌نشده با برچسب «حل‌نشده» آمده‌اند و حذف نشده‌اند."
    )
    out.append("")
    out.append("## فهرست اسناد")
    out.append("")
    out.append("| # | سند | نوع | دامنه | مقطع | چانک |")
    out.append("|---:|---|---|---|---|---:|")
    for index, doc in enumerate(documents, start=1):
        out.append(
            f"| {fa(index)} | [{doc['title']}](#doc-{anchor(doc['doc_id'])}) | "
            f"{DOC_TYPE_FA.get(doc['doc_type'], doc['doc_type'])} | "
            f"{SCOPE_FA.get(doc['scope'], doc['scope'])} | "
            f"{degrees_label(doc['applicable_degrees'])} | {fa(len(doc['chunks']))} |"
        )
    out.append("")
    for doc in documents:
        render_document_md(doc, included_ids, raw_refs_by_node, out)
    return "\n".join(out).strip() + "\n"


def build_readme(
    documents: list[dict],
    stats: dict,
    generated_at: str,
    output_hashes: dict[str, str],
    backup_dir: Path,
) -> str:
    rows = read_manifest()
    non_reg = [
        row
        for row in rows
        if row.get("doc_type") not in EXPORT_TYPES
    ]
    non_reg_counts = Counter(row["doc_type"] for row in non_reg)
    out: list[str] = []
    out.append("# Export مقررات دانشگاه صنعتی خواجه نصیرالدین طوسی")
    out.append("")
    out.append(
        f"> نسخهٔ ۱٫۰ · تولید: {generated_at} · دامنه: مقررات، الحاقیه‌ها و "
        "دستورالعمل‌های رسمی"
    )
    out.append("")
    out.append("## ۱. این پوشه چیست؟")
    out.append("")
    out.append(
        "این پوشه چهار فایل JSON و چهار فایل Markdown برای مطالعهٔ استاد فراهم "
        "می‌کند. هر جفت فایل یک مقطع را پوشش می‌دهد و فایل `all` همهٔ اسناد را "
        "یک‌جا دارد. متن‌ها از کورپس ثابت `dataset-audit/knowledge/` گرفته شده‌اند "
        "و هیچ متن یا تاریخی بازسازی نشده است."
    )
    out.append("")
    out.append("| فایل | مقطع | اسناد | چانک |")
    out.append("|---|---|---:|---:|")
    for degree in ("all", "bachelor", "master", "doctorate"):
        info = stats["per_degree"][degree]
        out.append(
            f"| `kntu_regulations_{degree}.json` / `.md` | "
            f"{DEGREE_FA[degree]} | {fa(info['docs'])} | {fa(info['chunks'])} |"
        )
    out.append(
        f"| `README.md` | راهنما | — | — |"
    )
    out.append(
        f"| `phase3_5_export_report.md` | گزارش پوشش و اعتبارسنجی | — | — |"
    )
    out.append("")
    out.append("## ۲. قاعدهٔ مقطع و `scope`")
    out.append("")
    out.append("| حالت سند | `scope` | `applicable_degrees` | حضور در فایل‌ها |")
    out.append("|---|---|---|---|")
    out.append("| `degree=all` | `common` | `bachelor`, `master`, `doctorate` | همهٔ چهار فایل |")
    out.append("| یک مقطع | `specific` | همان مقطع | فقط فایل همان مقطع و `all` |")
    out.append("| `bachelor + master` | `shared` | `bachelor`, `master` | `bachelor`، `master` و `all` |")
    out.append("")
    out.append(
        "برای اسناد `shared`، مقدار `degree_primary` مطابق convention فاز ۳ "
        "اولین مقطع در ترتیب `bachelor → master → doctorate` است. برای فیلتر "
        "درست، از `applicable_degrees` استفاده کنید، نه `degree_primary`."
    )
    out.append("")
    out.append("## ۳. ساختار JSON")
    out.append("")
    out.append(
        "هر فایل JSON این کلیدهای سطح بالا را دارد: `schema_version`، `degree`، "
        "`generated_at` و `documents`. هر سند شامل `doc_id`، `title`، `doc_type`، "
        "`scope`، `applicable_degrees`، `degree_primary`، `degree_all`، `topic`، "
        "`approving_body`، `approval_date`، `effective_date`، `valid_until`، "
        "`status`، `supersedes`، `amends`، `keywords`، `sections` و `chunks` است."
    )
    out.append("")
    out.append(
        "هر چانک شامل `chunk_id`، `doc_id`، `node_id`، `parent_id`، `hierarchy_path`، "
        "`article_no`، `article_title`، `note_no`، `clause_no`، `text`، "
        "`vector_text`، `page`، `cross_refs`، `keywords`، `quality`، "
        "`metadata_status`، `missing_fields` و فیلدهای مقطع است. "
        "`chunk_kind` هم به‌عنوان فیلد کمکی اضافه شده است."
    )
    out.append("")
    out.append(
        "`cross_refs` هر چانک چهار فیلد اصلی دارد: `target_doc_id`، "
        "`target_article_no`، `target_note_no` و `resolved`؛ دو فیلد کمکی "
        "`ref_type` و `confidence` هم برای تفکیک ارجاع‌های اصلاح/نسخ و "
        "درون/بین‌سندی اضافه شده‌اند. اگر سند مقصد شناخته نشده باشد، "
        "`target_doc_id=null` و `resolved=false` است؛ شمارهٔ ماده‌ای که در متن "
        "ذکر شده ممکن است حتی در حالت unresolved پر باشد."
    )
    out.append("")
    out.append("## ۴. ساختار Markdown")
    out.append("")
    out.append(
        "هر فایل MD عنوان سند، فراداده، بخش/فصل، ماده، تبصره، متن، صفحه، "
        "ارجاع‌های متقابل و `chunk_id` را نشان می‌دهد. هر چانک یک لنگر داخلی "
        "با شناسهٔ `chunk-...` دارد و لینک «پیوند داخلی» به همان لنگر می‌رود. "
        "برای اسناد بدون ماده، بخش‌ها از سرآغاز متن چانک عنوان گرفته‌اند."
    )
    out.append("")
    out.append("## ۵. فراداده و سیاست null")
    out.append("")
    out.append(
        "هیچ تاریخ اجرا، تاریخ اعتبار، نسخه یا شمارهٔ تبصره‌ای ساخته نشده است. "
        "اگر داده در منبع نبوده، مقدار `null` یا `[]` گذاشته شده و "
        "`metadata_status=partial` با `missing_fields` ثبت شده است. تعریف "
        "سخت‌گیرانه: نبود `effective_date` و `valid_until` در سطح چانک هم "
        "`partial` ایجاد می‌کند؛ بنابراین همهٔ چانک‌ها partial هستند و این "
        "وضعیت داده است، نه خطای export."
    )
    out.append("")
    out.append(
        "`hierarchy_path` برای مواد و تبصره‌ها به شکل «عنوان سند > ماده X > تبصره Y» "
        "است. برای الحاقیه‌ها «عنوان سند > الحاقیه > ماده X»، برای بخش‌ها "
        "«عنوان سند > عنوان بخش» و برای پیوست «عنوان سند > پیوست» ساخته شده است."
    )
    out.append("")
    out.append("## ۶. ارجاع‌های متقابل")
    out.append("")
    out.append(
        f"در `cross_refs.jsonl` فعلی {fa(stats['refs_total'])} رکورد وجود دارد: "
        f"{fa(stats['refs_total_resolved'])} حل‌شده و "
        f"{fa(stats['refs_total_unresolved'])} حل‌نشده. از این تعداد، "
        f"{fa(stats['refs_in_scope'])} رکورد منبعش در ۱۲ سند این export است "
        f"({fa(stats['refs_resolved'])} حل‌شده و "
        f"{fa(stats['refs_unresolved'])} حل‌نشده). چهار رکورد از اسناد "
        "غیرمقرره‌ای بیرون از دامنه می‌آید."
    )
    out.append("")
    out.append(
        "۳۵ ارجاع `amends` و ۴ ارجاع `supersedes` همه حل‌نشده‌اند، چون سند پایهٔ "
        "آن‌ها در کورپس نیست. این ارجاع‌ها با `resolved=false` و در صورت وجود "
        "`target_article_no` نگه داشته شده‌اند. در MD، نوع، اطمینان و وضعیت "
        "حل/عدم حل نمایش داده می‌شود."
    )
    out.append("")
    out.append(
        "ارجاع‌های سطح گره روی همهٔ partهای همان `node_id` تکرار شده‌اند تا هیچ "
        "part بدون ارجاع نماند؛ آمار ۹۵/۴۸/۴۷ یکتا بر اساس `(node_id, target)` است."
    )
    out.append("")
    out.append("## ۷. محدودیت‌های شناخته‌شده")
    out.append("")
    out.append(
        f"- `page` برای {fa(stats['chunk_count'] - stats['page_count'])} چانک از "
        f"{fa(stats['chunk_count'])} چانک خالی است؛ حدس زده نشده."
    )
    out.append(
        "- `effective_date` و `valid_until` برای هیچ سندی در منبع ثبت نشده‌اند."
    )
    out.append(
        "- ۱۳ چانک تبصره شمارهٔ عددی ندارند (`n0`/`null`) و با «تبصره (بدون شماره)» علامت خورده‌اند."
    )
    out.append(
        "- `all-regulation_amendment-001` در manifest ۵۴ تبصره شمارش‌شده دارد، اما ۳۳ چانک در ایندکس دارد؛ ۲۱ مورد در کورپس موجود نیست."
    )
    out.append(
        "- `note_count` در `manifest.csv` شمارش خام رشتهٔ «تبصره» است و با تعداد تبصره‌های ساختاری `articles.jsonl` (۱۹۷) یکی نیست؛ ملاک این export ساختار `articles.jsonl` و `chunks.jsonl` است."
    )
    out.append(
        "- دو عنوان بخش سند دکتری در منبع OCR مخدوش‌اند و بدون اصلاح نقل شده‌اند."
    )
    out.append(
        "- هیچ چانک بندی (`clause`) در دامنه وجود ندارد؛ `clause_no` همه `null` است."
    )
    out.append("")
    out.append("## ۸. اعتبارسنجی و بازتولید")
    out.append("")
    out.append("```powershell")
    out.append("cd dataset-audit")
    out.append("$env:PYTHONIOENCODING='utf-8'")
    out.append("python phase3_5_export.py --preflight")
    out.append("python phase3_5_export.py --write")
    out.append("python phase3_5_verify.py")
    out.append("python verify_dataset.py")
    out.append("python verify_outline_docs.py")
    out.append("..\\Agentic-RAG-Edu-main\\.venv_phase3\\Scripts\\python.exe phase3_verify.py")
    out.append("```")
    out.append("")
    out.append("## ۹. checksum خروجی‌ها")
    out.append("")
    out.append("| فایل | SHA-256 |")
    out.append("|---|---|")
    for name, digest in sorted(output_hashes.items()):
        out.append(f"| `{name}` | `{digest}` |")
    out.append("")
    out.append(
        f"backup ورودی‌ها: `{backup_dir.relative_to(HERE).as_posix()}`"
    )
    out.append("")
    out.append("## ۱۰. پیوست: اسناد غیرمقرره‌ای خارج از دامنه")
    out.append("")
    out.append(
        "این اسناد در هشت فایل export نیامده‌اند و فقط برای شفافیت دامنه "
        "فهرست شده‌اند. آن‌ها در کورپس و `final_database_md/` باقی می‌مانند."
    )
    out.append("")
    out.append("| نوع | تعداد |")
    out.append("|---|---:|")
    for doc_type, label in NON_REG_FA.items():
        out.append(f"| {label} | {fa(non_reg_counts.get(doc_type, 0))} |")
    out.append(f"| **جمع** | **{fa(len(non_reg))}** |")
    out.append("")
    out.append("<details>")
    out.append(f"<summary>فهرست {fa(len(non_reg))} سند غیرمقرره‌ای</summary>")
    out.append("")
    for doc_type, label in NON_REG_FA.items():
        items = [row for row in non_reg if row["doc_type"] == doc_type]
        if not items:
            continue
        out.append(f"### {label} ({fa(len(items))})")
        out.append("")
        for row in sorted(items, key=lambda item: item["doc_id"]):
            out.append(f"- `{row['doc_id']}` — {row['title']}")
        out.append("")
    out.append("</details>")
    out.append("")
    out.append(
        "سند تکراری `bachelor-regulation_amendment-001` (نسخهٔ `all-regulation_amendment-001`) "
        "در هیچ فایلی نیامده است."
    )
    out.append("")
    return "\n".join(out).strip() + "\n"


# ---------------------------------------------------------------------------
# Preflight
# ---------------------------------------------------------------------------


def print_stats(documents: list[dict], stats: dict) -> None:
    print("=" * 78)
    print("PHASE 3.5 PREFLIGHT")
    print("=" * 78)
    print(f"manifest rows          : {stats['manifest_rows']}")
    print(f"eligible before dedupe : {stats['eligible_before']}")
    print(f"duplicates             : {stats['duplicates']} {stats['duplicate_ids']}")
    print(f"export documents       : {stats['doc_count']}")
    print(f"export chunks          : {stats['chunk_count']}")
    print(f"unique chunk ids       : {stats['unique_chunks']}")
    print(f"chunks with page       : {stats['page_count']}")
    print(f"article docs           : {stats['article_docs']}")
    print(f"articles               : {stats['article_count']}")
    print(f"notes                  : {stats['note_count']}")
    print(
        f"cross_refs             : {stats['refs_total']} "
        f"({stats['refs_total_resolved']} resolved / {stats['refs_total_unresolved']} unresolved)"
    )
    print(
        f"in-scope refs          : {stats['refs_in_scope']} "
        f"({stats['refs_resolved']} resolved / {stats['refs_unresolved']} unresolved)"
    )
    print(f"out-of-scope refs      : {stats['refs_outside']}")
    print("-" * 78)
    print(f"{'degree':<12} {'docs':>5} {'chunks':>7} {'refs':>6} {'resolved':>9} {'unresolved':>10}")
    for degree in ("all", "bachelor", "master", "doctorate"):
        info = stats["per_degree"][degree]
        print(
            f"{degree:<12} {info['docs']:>5} {info['chunks']:>7} {info['refs']:>6} "
            f"{info['resolved']:>9} {info['unresolved']:>10}"
        )
    print("-" * 78)
    print(f"{'doc_id':<36} {'scope':<9} {'degree':<20} {'chunks':>6} {'pages':>6}")
    for doc in documents:
        print(
            f"{doc['doc_id']:<36} {doc['scope']:<9} "
            f"{'+'.join(doc['applicable_degrees']):<20} "
            f"{len(doc['chunks']):>6} {sum(1 for c in doc['chunks'] if c['page']):>6}"
        )
    print("-" * 78)
    print("missing_fields counts:")
    for field in MISSING_ORDER:
        value = stats["missing_counts"].get(field, 0)
        if value:
            print(f"  {field:<24} {value:>5}")
    print("metadata_status:", stats["status_counts"])
    print("=" * 78)


def preflight(documents: list[dict], stats: dict) -> None:
    errors: list[str] = []

    def expect(condition: bool, message: str) -> None:
        if not condition:
            errors.append(message)

    expect(stats["manifest_rows"] == 183, "manifest rows != 183")
    expect(stats["eligible_before"] == 13, "eligible before dedupe != 13")
    expect(stats["duplicates"] == 1, "duplicate count != 1")
    expect(stats["doc_count"] == 12, "export document count != 12")
    expect(stats["chunk_count"] == 388, "export chunk count != 388")
    expect(stats["unique_chunks"] == 388, "unique chunk ids != 388")
    expect(stats["article_docs"] == 8, "article docs != 8")
    expect(stats["article_count"] == 123, "articles != 123")
    expect(stats["note_count"] == 197, "notes != 197")
    expect(stats["refs_total"] == 99, "cross_refs total != 99")
    expect(stats["refs_in_scope"] == 95, "in-scope cross_refs != 95")
    expect(stats["refs_outside"] == 4, "out-of-scope cross_refs != 4")

    expected_degrees = {
        "all": (12, 388),
        "bachelor": (7, 290),
        "master": (5, 254),
        "doctorate": (7, 336),
    }
    for degree, (docs_expected, chunks_expected) in expected_degrees.items():
        info = stats["per_degree"][degree]
        expect(
            info["docs"] == docs_expected,
            f"{degree}: docs {info['docs']} != {docs_expected}",
        )
        expect(
            info["chunks"] == chunks_expected,
            f"{degree}: chunks {info['chunks']} != {chunks_expected}",
        )

    for doc in documents:
        expect(bool(doc["chunks"]), f"{doc['doc_id']}: no chunks")
        for chunk in doc["chunks"]:
            expect(bool(chunk["text"].strip()), f"{chunk['chunk_id']}: empty text")
            expect(
                bool(chunk["hierarchy_path"].strip()),
                f"{chunk['chunk_id']}: empty hierarchy_path",
            )
            expect(
                chunk["scope"] == doc["scope"],
                f"{chunk['chunk_id']}: scope mismatch",
            )
            expect(
                chunk["applicable_degrees"] == doc["applicable_degrees"],
                f"{chunk['chunk_id']}: degree mismatch",
            )

    # Duplicate must not leak into chunks.
    for duplicate_id in stats["duplicate_ids"]:
        expect(
            not any(doc["doc_id"] == duplicate_id for doc in documents),
            f"duplicate {duplicate_id} exported",
        )

    # Every article/note object in articles.jsonl must have a chunk.
    article_titles, _, article_records = load_articles_meta()
    doc_ids = {doc["doc_id"] for doc in documents}
    chunks = read_jsonl(CHUNKS)
    chunk_keys = {
        (chunk["doc_id"], parse_int(chunk.get("article_no")), parse_int(chunk.get("note_no")))
        for chunk in chunks
    }
    missing_article_chunks: list[str] = []
    missing_note_chunks: list[str] = []
    for record in article_records:
        if record.get("doc_id") not in doc_ids or not record.get("articles"):
            continue
        for article in record["articles"]:
            article_no = parse_int(article.get("article_no"))
            if article_no is not None and (record["doc_id"], article_no, None) not in chunk_keys:
                missing_article_chunks.append(f"{record['doc_id']}:a{article_no}")
            for note in article.get("notes") or []:
                note_no = parse_int(note.get("note_no"))
                normalized = note_no if note_no not in (None, 0) else 0
                found = any(
                    chunk["doc_id"] == record["doc_id"]
                    and parse_int(chunk.get("article_no")) == article_no
                    and (parse_int(chunk.get("note_no")) or 0) == normalized
                    for chunk in chunks
                )
                if not found:
                    missing_note_chunks.append(f"{record['doc_id']}:a{article_no}:n{note_no}")
    expect(not missing_article_chunks, f"articles without chunks: {missing_article_chunks[:5]}")
    expect(not missing_note_chunks, f"notes without chunks: {missing_note_chunks[:5]}")

    # All in-scope refs must have a source node in chunks.
    node_ids = {chunk["node_id"] for chunk in chunks}
    refs = read_jsonl(CROSS_REFS)
    missing_ref_sources = [
        ref["source_node_id"]
        for ref in refs
        if ref.get("source_doc_id") in doc_ids and ref.get("source_node_id") not in node_ids
    ]
    expect(not missing_ref_sources, f"refs without source nodes: {missing_ref_sources[:5]}")

    # Resolved refs must point to an exported doc.
    bad_targets = [
        (ref.get("source_node_id"), ref.get("target_doc_id"))
        for ref in refs
        if ref.get("source_doc_id") in doc_ids
        and ref.get("resolved")
        and ref.get("target_doc_id") not in doc_ids
    ]
    expect(not bad_targets, f"resolved refs with out-of-scope target: {bad_targets[:5]}")

    print_stats(documents, stats)
    if errors:
        print("PREFLIGHT FAILED")
        for error in errors:
            print("  -", error)
        raise SystemExit(1)
    print("PREFLIGHT OK")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true", help="read-only checks")
    parser.add_argument("--write", action="store_true", help="write export files")
    args = parser.parse_args()
    if not args.preflight and not args.write:
        parser.error("one of --preflight or --write is required")
    if args.preflight and args.write:
        parser.error("choose either --preflight or --write")

    sys.stdout.reconfigure(encoding="utf-8")
    generated_at = (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )
    documents, stats = build_documents()
    preflight(documents, stats)
    if args.preflight:
        print("read-only preflight complete; no files written.")
        return 0

    backup_dir = backup_inputs()
    print(f"backup: {backup_dir}")

    EXPORT.mkdir(parents=True, exist_ok=True)
    output_hashes: dict[str, str] = {}
    for degree in ("all", "bachelor", "master", "doctorate"):
        selected = filter_documents(documents, degree)
        payload = build_payload(degree, selected, generated_at)
        json_path = EXPORT / f"kntu_regulations_{degree}.json"
        write_json(json_path, payload)
        output_hashes[json_path.name] = sha256(json_path)
        print(f"wrote {json_path.name}: {len(selected)} docs, "
              f"{sum(len(doc['chunks']) for doc in selected)} chunks")

    raw_refs_by_node: dict[str, list[dict]] = defaultdict(list)
    for ref in read_jsonl(CROSS_REFS):
        raw_refs_by_node[str(ref.get("source_node_id") or "")].append(ref)
    for degree in ("all", "bachelor", "master", "doctorate"):
        selected = filter_documents(documents, degree)
        md = build_markdown(degree, selected, raw_refs_by_node, generated_at)
        md_path = EXPORT / f"kntu_regulations_{degree}.md"
        write_text(md_path, md)
        output_hashes[md_path.name] = sha256(md_path)
        print(f"wrote {md_path.name}: {len(md):,} chars")

    readme = build_readme(documents, stats, generated_at, output_hashes, backup_dir)
    readme_path = EXPORT / "README.md"
    write_text(readme_path, readme)
    output_hashes[readme_path.name] = sha256(readme_path)
    print(f"wrote {readme_path.name}: {len(readme):,} chars")
    print("WRITE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
