"""Read-only knowledge-base browser + safe metadata overrides.

The Phase-3 admin page is intentionally a *view* over the frozen dataset:
``manifest.csv`` is the document index, ``knowledge/articles.jsonl`` holds the
article/note tree, ``knowledge/outline.jsonl`` holds the non-article outline,
and ``final_database/`` holds the original files.  Nothing here indexes or
rewrites the corpus.

The legacy sidecar JSON (``metadata_overrides.json``) is still supported for
year/approving_body/topic edits.  The supervisor-only Jalali metadata path
(``/api/admin/dataset/{doc_id}/metadata``) delegates to
``metadata_edit_service``, which writes the manifest and knowledge JSONL with a
timestamped backup and sets ``reindex_pending``.  Both paths expose
``reindex_pending`` so a metadata change never silently diverges from Chroma.
"""

from __future__ import annotations

import csv
import json
import logging
import mimetypes
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import config

logger = logging.getLogger(__name__)

_ALLOWED_PATCH_FIELDS = {"year", "approving_body", "topic", "status"}
_ALLOWED_STATUS = {"current", "superseded", "amended", "draft"}
_MAX_PATCH_LEN = 500

_manifest_cache: dict[str, Any] = {"mtime": None, "rows": []}
_articles_cache: dict[str, Any] = {"mtime": None, "rows": {}}
_outline_cache: dict[str, Any] = {"mtime": None, "rows": {}}
_chunks_cache: dict[str, Any] = {"mtime": None, "rows": {}}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _norm(text: str) -> str:
    """Lightweight Persian normalisation for in-document search."""
    text = (text or "").replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip().casefold()


def _read_jsonl(path: Path) -> List[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _split_list(value: str) -> List[str]:
    return [part.strip() for part in (value or "").split("|") if part.strip()]


def _as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _load_manifest() -> List[dict]:
    path = config.DATASET_MANIFEST
    mtime = path.stat().st_mtime if path.exists() else None
    if _manifest_cache["mtime"] == mtime and _manifest_cache["rows"]:
        return _manifest_cache["rows"]
    rows: List[dict] = []
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                row["degree_list"] = _split_list(row.get("degree", ""))
                row["audience_list"] = _split_list(row.get("audience", ""))
                row["article_count"] = _as_int(row.get("article_count"))
                row["note_count"] = _as_int(row.get("note_count"))
                row["has_articles"] = False
                rows.append(row)
    _manifest_cache.update({"mtime": mtime, "rows": rows})
    return rows


def _load_articles() -> Dict[str, dict]:
    path = config.DATASET_ARTICLES
    mtime = path.stat().st_mtime if path.exists() else None
    if _articles_cache["mtime"] == mtime and _articles_cache["rows"]:
        return _articles_cache["rows"]
    rows = {row["doc_id"]: row for row in _read_jsonl(path)}
    _articles_cache.update({"mtime": mtime, "rows": rows})
    return rows


def _load_outline() -> Dict[str, dict]:
    path = config.DATASET_OUTLINE
    mtime = path.stat().st_mtime if path.exists() else None
    if _outline_cache["mtime"] == mtime and _outline_cache["rows"]:
        return _outline_cache["rows"]
    rows = {row["doc_id"]: row for row in _read_jsonl(path)}
    _outline_cache.update({"mtime": mtime, "rows": rows})
    return rows


def _load_chunks() -> Dict[str, List[dict]]:
    """Map doc_id → chunks for UI fallback on outline-less curricula."""
    path = config.DATASET_CHUNKS
    mtime = path.stat().st_mtime if path.exists() else None
    if _chunks_cache["mtime"] == mtime and _chunks_cache["rows"]:
        return _chunks_cache["rows"]
    rows: Dict[str, List[dict]] = {}
    for row in _read_jsonl(path):
        rows.setdefault(row["doc_id"], []).append(row)
    _chunks_cache.update({"mtime": mtime, "rows": rows})
    return rows


def _outline_from_chunks(doc_id: str) -> List[dict]:
    """Build clickable outline items from stored chunks when phase-2 outline
    extraction produced nothing (observed for several curriculum tables).

    This is a *display* fallback only; it does not pretend the chunk is a
    heading.  The full Markdown endpoint remains the authoritative table view.
    """
    labels = {
        "course": "درس",
        "topics": "سرفصل",
        "body": "متن",
        "section": "بخش",
        "step": "گام",
        "header": "سرصفحه",
        "refs": "ارجاع",
        "calendar": "تقویم",
        "form": "فرم",
        "amendment": "الحاقیه",
    }
    items: List[dict] = []
    for index, chunk in enumerate(_load_chunks().get(doc_id) or [], start=1):
        text = (chunk.get("text") or "").strip()
        if not text:
            continue
        kind = chunk.get("chunk_kind") or "body"
        first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
        title = first_line[:80] if first_line and not first_line.startswith("|") else ""
        items.append({
            "title": title or f"{labels.get(kind, kind)} {index}",
            "level": 1,
            "text": text,
            "page": chunk.get("page"),
            "chunk_id": chunk.get("chunk_id"),
            "chunk_kind": kind,
        })
    return items


def _load_overrides() -> Dict[str, dict]:
    path = config.DATASET_OVERRIDES
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        logger.warning("dataset overrides file is unreadable: %s", path)
        return {}


def _save_overrides(data: Dict[str, dict]) -> None:
    path = config.DATASET_OVERRIDES
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    tmp.replace(path)


def _apply_overrides(row: dict, overrides: Dict[str, dict]) -> dict:
    merged = dict(row)
    patch = overrides.get(row["doc_id"]) or {}
    for key in _ALLOWED_PATCH_FIELDS:
        if key in patch:
            merged[key] = patch[key]
    merged["degree_list"] = _split_list(merged.get("degree", ""))
    merged["audience_list"] = _split_list(merged.get("audience", ""))
    merged["has_overrides"] = bool(patch)
    merged["override_fields"] = sorted(patch)
    return merged


def _parent_approval_date(row: dict) -> str:
    """Read the parent's Jalali approval date via ``parent_doc_id``.

    The parent date is intentionally never stored on the child row.
    """
    parent_id = str(row.get("parent_doc_id") or "").strip()
    if parent_id in ("", "-"):
        return "-"
    for candidate in _load_manifest():
        if candidate.get("doc_id") == parent_id:
            return candidate.get("approval_date") or "-"
    return "-"


def _doc_payload(row: dict, articles: Dict[str, dict]) -> dict:
    doc = articles.get(row["doc_id"]) or {}
    return {
        "doc_id": row["doc_id"],
        "title": row.get("title") or "",
        "degree": row.get("degree") or "",
        "degree_list": row.get("degree_list") or [],
        "degree_all": str(row.get("degree_all", "")).lower() in ("yes", "true", "1"),
        "doc_type": row.get("doc_type") or "",
        "audience": row.get("audience") or "",
        "audience_list": row.get("audience_list") or [],
        "track": row.get("track") or "",
        "year": row.get("year") or "-",
        "status": row.get("status") or "current",
        "topic": row.get("topic") or "",
        "approving_body": row.get("approving_body") or "-",
        "approval_date": row.get("approval_date") or "-",
        "amendment_date": row.get("amendment_date") or "-",
        "effective_date": row.get("effective_date") or "-",
        "valid_until": row.get("valid_until") or "-",
        "parent_doc_id": row.get("parent_doc_id") or "-",
        "parent_approval_date": _parent_approval_date(row),
        "amends": row.get("amends") or "-",
        "supersedes": row.get("supersedes") or "-",
        "superseded_by": row.get("superseded_by") or "-",
        "article_count": _as_int(row.get("article_count")),
        "note_count": _as_int(row.get("note_count")),
        "content_mode": row.get("content_mode") or "text",
        "duplicate_of": row.get("duplicate_of") or "",
        "flags": row.get("flags") or "",
        "source_path": row.get("source_path") or "",
        "md_path": row.get("md_path") or "",
        "source_ext": Path(row.get("source_path") or "").suffix.lower(),
        "has_articles": bool(doc.get("articles")),
        "has_overrides": bool(row.get("has_overrides")),
        "override_fields": row.get("override_fields") or [],
        "file_available": bool(row.get("source_path"))
        and (config.FINAL_DATABASE_DIR / row["source_path"]).exists(),
    }


def _find_row(doc_id: str) -> dict:
    for row in _load_manifest():
        if row["doc_id"] == doc_id:
            return row
    raise KeyError(doc_id)


def _snippet(text: str, needle: str, radius: int = 70) -> str:
    flat = re.sub(r"\s+", " ", text or "").strip()
    idx = _norm(flat).find(_norm(needle))
    if idx < 0:
        return flat[: radius * 2]
    start = max(0, idx - radius)
    end = min(len(flat), idx + len(needle) + radius)
    return ("…" if start else "") + flat[start:end] + ("…" if end < len(flat) else "")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def list_documents(
    *,
    degree: Optional[str] = None,
    doc_type: Optional[str] = None,
    year: Optional[str] = None,
    q: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> dict:
    articles = _load_articles()
    overrides = _load_overrides()
    rows = [_apply_overrides(row, overrides) for row in _load_manifest()]

    if degree and degree != "all":
        rows = [
            row for row in rows
            if degree in row["degree_list"] or "all" in row["degree_list"]
        ]
    if doc_type:
        rows = [row for row in rows if row.get("doc_type") == doc_type]
    if year:
        rows = [row for row in rows if str(row.get("year") or "") == str(year)]
    if q:
        needle = _norm(q)
        rows = [
            row for row in rows
            if needle in _norm(" ".join([
                row.get("title", ""),
                row.get("doc_id", ""),
                row.get("topic", ""),
                row.get("approving_body", ""),
                row.get("keywords", ""),
            ]))
        ]

    rows.sort(key=lambda row: (row.get("title") or "", row.get("doc_id") or ""))
    total = len(rows)
    page = max(1, int(page))
    page_size = min(100, max(1, int(page_size)))
    start = (page - 1) * page_size
    items = [_doc_payload(row, articles) for row in rows[start:start + page_size]]

    all_rows = [_apply_overrides(row, overrides) for row in _load_manifest()]
    facets = {
        "degrees": sorted({d for row in all_rows for d in row["degree_list"]}),
        "doc_types": sorted({row.get("doc_type") for row in all_rows if row.get("doc_type")}),
        "years": sorted(
            {str(row.get("year")) for row in all_rows if row.get("year") not in ("", "-", None)},
            reverse=True,
        ),
        "total": len(all_rows),
    }
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "facets": facets,
    }


def get_document(doc_id: str) -> dict:
    row = _apply_overrides(_find_row(doc_id), _load_overrides())
    articles = _load_articles()
    doc = articles.get(doc_id) or {}
    payload = _doc_payload(row, articles)
    sections = list(doc.get("sections") or [])
    if sections and doc.get("articles"):
        first_article = min(
            int(item.get("article_no") or 0) for item in doc["articles"]
        )
        first_section = min(
            int(item.get("from_article") or 0) for item in sections
        )
        # Some phase-2 section indexes start at article 13 (the doctorate
        # regulation), which used to hide articles 1-12 from the tree.  Add an
        # explicit synthetic heading instead of silently dropping them.
        if first_section > first_article:
            sections.insert(0, {
                "title": "مواد آغازین",
                "from_article": first_article,
                "page": None,
            })
    payload["sections"] = sections
    payload["articles"] = [
        {
            "article_no": article.get("article_no"),
            "title": article.get("title") or "",
            "page": article.get("page"),
            "note_count": len(article.get("notes") or []),
            "clause_count": len(article.get("clauses") or []),
            "cross_refs": article.get("cross_refs") or [],
            "quality": article.get("quality") or "",
        }
        for article in (doc.get("articles") or [])
    ]
    outline = doc.get("outline")
    if outline is None:
        outline = (_load_outline().get(doc_id) or {}).get("sections") or []
    if not doc.get("articles"):
        outline_text = sum(len((section.get("text") or "")) for section in outline)
        if not outline or outline_text < 20:
            # Phase-2 outline extraction returned [] or a heading with no
            # body for several curriculum tables; use their chunks so the
            # officer can still open every unit.
            outline = _outline_from_chunks(doc_id)
            payload["outline_source"] = "chunks"
    payload["outline"] = [
        {
            "title": section.get("title") or "",
            "level": section.get("level", 1),
            "text": (section.get("text") or "")[:4000],
            "page": section.get("page"),
            "chunk_id": section.get("chunk_id"),
            "chunk_kind": section.get("chunk_kind"),
        }
        for section in outline
    ]
    try:
        from services import settings_service

        payload["reindex_pending"] = settings_service.is_reindex_pending()
    except Exception:  # pragma: no cover - optional in unit tests
        payload["reindex_pending"] = False
    return payload


def document_markdown(doc_id: str) -> dict:
    """Return the Markdown body (front-matter stripped) for full-document view.

    This is the authoritative table-preserving view: ``articles.jsonl`` and
    ``outline.jsonl`` are useful structure, but several converted documents
    (curriculum grids, forms) only retain their tables in Markdown.
    """
    row = _find_row(doc_id)
    md_rel = row.get("md_path") or ""
    if not md_rel:
        raise FileNotFoundError(doc_id)
    root = config.DATASET_MD_DIR.resolve()
    path = (root / md_rel).resolve()
    if root not in path.parents and path != root:
        raise PermissionError("markdown path escapes final_database_md")
    if not path.exists():
        raise FileNotFoundError(path)
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"\A---\r?\n.*?\r?\n---\r?\n", "", text, count=1, flags=re.S)
    return {
        "doc_id": doc_id,
        "title": row.get("title") or "",
        "md_path": md_rel,
        "markdown": text,
    }


def get_article(doc_id: str, article_no: int) -> dict:
    doc = _load_articles().get(doc_id) or {}
    articles = doc.get("articles") or []
    article = next(
        (item for item in articles if int(item.get("article_no", -1)) == int(article_no)),
        None,
    )
    if article is None:
        raise KeyError(f"{doc_id}:a{article_no}")

    by_no = {int(item.get("article_no", -1)): item for item in articles}

    def resolve(refs: Iterable[Any]) -> List[dict]:
        resolved: List[dict] = []
        for ref in refs or []:
            if isinstance(ref, int):
                target = by_no.get(ref)
                resolved.append({
                    "raw": ref,
                    "doc_id": doc_id,
                    "article_no": ref,
                    "title": (target or {}).get("title") or "",
                    "page": (target or {}).get("page"),
                    "exists": target is not None,
                })
            else:
                text = str(ref)
                match = re.search(r":a(\d+)", text)
                resolved.append({
                    "raw": text,
                    "doc_id": text.split(":", 1)[0] if ":" in text else doc_id,
                    "article_no": int(match.group(1)) if match else None,
                    "title": "",
                    "page": None,
                    "exists": True,
                })
        return resolved

    return {
        "doc_id": doc_id,
        "article_no": article.get("article_no"),
        "title": article.get("title") or "",
        "page": article.get("page"),
        "text": article.get("text") or "",
        "quality": article.get("quality") or "",
        "notes": [
            {
                "note_no": note.get("note_no"),
                "page": note.get("page"),
                "text": note.get("text") or "",
                "cross_refs": resolve(note.get("cross_refs") or []),
            }
            for note in (article.get("notes") or [])
        ],
        "clauses": [
            {
                "clause_no": clause.get("clause_no"),
                "text": clause.get("text") or "",
            }
            for clause in (article.get("clauses") or [])
        ],
        "cross_refs": resolve(article.get("cross_refs") or []),
    }


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟])\s+|\n+")


def _sentences_for(text: str) -> List[str]:
    return [part.strip() for part in _SENTENCE_SPLIT.split(text or "") if part.strip()]


def get_sentences(doc_id: str, article_no: Optional[int] = None) -> dict:
    doc = _load_articles().get(doc_id) or {}
    sentences: List[dict] = []
    articles = doc.get("articles") or []
    if articles:
        for article in articles:
            if article_no is not None and int(article.get("article_no", -1)) != int(article_no):
                continue
            for index, text in enumerate(_sentences_for(article.get("text") or ""), start=1):
                sentences.append({
                    "article_no": article.get("article_no"),
                    "note_no": None,
                    "page": article.get("page"),
                    "sentence_no": index,
                    "text": text,
                })
            for note in article.get("notes") or []:
                for index, text in enumerate(_sentences_for(note.get("text") or ""), start=1):
                    sentences.append({
                        "article_no": article.get("article_no"),
                        "note_no": note.get("note_no"),
                        "page": note.get("page"),
                        "sentence_no": index,
                        "text": text,
                    })
    else:
        outline = doc.get("outline")
        if outline is None:
            outline = (_load_outline().get(doc_id) or {}).get("sections") or []
        if not outline or sum(len(s.get("text") or "") for s in outline) < 20:
            outline = _outline_from_chunks(doc_id)
        for section in outline:
            for index, text in enumerate(_sentences_for(section.get("text") or ""), start=1):
                sentences.append({
                    "article_no": None,
                    "note_no": None,
                    "page": None,
                    "sentence_no": index,
                    "text": text,
                })
    return {"doc_id": doc_id, "count": len(sentences), "sentences": sentences}


def search_document(doc_id: str, q: str, limit: int = 30) -> dict:
    needle = _norm(q)
    if not needle:
        return {"doc_id": doc_id, "q": q, "matches": []}
    doc = _load_articles().get(doc_id) or {}
    matches: List[dict] = []

    def add(kind: str, text: str, article_no=None, note_no=None, page=None) -> None:
        if needle in _norm(text):
            matches.append({
                "kind": kind,
                "article_no": article_no,
                "note_no": note_no,
                "page": page,
                "snippet": _snippet(text, q),
            })

    for article in doc.get("articles") or []:
        add("article", article.get("text") or "", article.get("article_no"), None, article.get("page"))
        for note in article.get("notes") or []:
            add(
                "note", note.get("text") or "", article.get("article_no"),
                note.get("note_no"), note.get("page"),
            )
        for clause in article.get("clauses") or []:
            add("clause", clause.get("text") or "", article.get("article_no"), None, article.get("page"))

    outline = doc.get("outline")
    if outline is None:
        outline = (_load_outline().get(doc_id) or {}).get("sections") or []
    if not outline or sum(len(s.get("text") or "") for s in outline) < 20:
        outline = _outline_from_chunks(doc_id)
    for section in outline:
        add("outline", section.get("text") or "", None, None, section.get("page"))

    return {"doc_id": doc_id, "q": q, "matches": matches[: max(1, int(limit))]}


def file_path(doc_id: str) -> tuple[Path, str]:
    """Resolve the original file path and media type, safe against traversal."""
    row = _find_row(doc_id)
    source_path = row.get("source_path") or ""
    if not source_path:
        raise FileNotFoundError(doc_id)
    root = config.FINAL_DATABASE_DIR.resolve()
    path = (root / source_path).resolve()
    if root not in path.parents and path != root:
        raise PermissionError("source path escapes final_database")
    if not path.exists():
        raise FileNotFoundError(path)
    # FileResponse opens the file later; probe one byte now so a Windows-locked
    # duplicate PDF becomes a controlled 409 instead of a mid-stream 500.
    try:
        with path.open("rb") as fh:
            fh.read(1)
    except OSError as exc:
        raise OSError(f"cannot read {path.name}: {exc}") from exc
    media_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    return path, media_type


def update_document(doc_id: str, patch: dict, *, actor: Optional[str] = None) -> dict:
    unknown = set(patch) - _ALLOWED_PATCH_FIELDS
    if unknown:
        raise ValueError(f"unsupported fields: {sorted(unknown)}")

    row = _find_row(doc_id)
    clean: Dict[str, str] = {}
    for key, value in patch.items():
        if value is None:
            continue
        text = str(value).strip()
        if len(text) > _MAX_PATCH_LEN:
            raise ValueError(f"{key} is too long")
        if key == "year":
            text = text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
        if key == "status" and text not in _ALLOWED_STATUS:
            raise ValueError(f"invalid status: {text}")
        if key == "year" and text not in ("", "-") and not re.fullmatch(r"\d{2,4}", text):
            raise ValueError("year must be digits, '-' or empty")
        clean[key] = text

    if not clean:
        return get_document(doc_id)

    overrides = _load_overrides()
    entry = dict(overrides.get(doc_id) or {})
    entry.update(clean)
    entry["updated_at"] = datetime.now(timezone.utc).isoformat()
    if actor:
        entry["updated_by"] = actor
    overrides[doc_id] = entry
    _save_overrides(overrides)
    logger.info(
        "dataset override doc_id=%s fields=%s actor=%s", doc_id, sorted(clean), actor
    )
    result = get_document(doc_id)
    result["reindex_pending"] = True
    result["note"] = (
        "این ویرایش در فایل sidecar ذخیره شد؛ تا بازسازی ایندکس/متادیتای موتور، "
        "بازیابی از مقادیر قبلی استفاده می‌کند."
    )
    return result
