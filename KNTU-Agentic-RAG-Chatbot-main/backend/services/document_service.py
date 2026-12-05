from __future__ import annotations

import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from config import ALLOWED_EXTENSIONS, REINDEX_JOB_LEASE_SECONDS, UPLOAD_DIR
from database import SessionLocal
from fastapi import HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from models import Document, DocumentIndexEvent, ReindexItem, ReindexJob
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from services import rag_remote, settings_service
from services import regulation_metadata as regmeta

logger = logging.getLogger(__name__)

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)

DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100
SORT_OPTIONS = {
    "date_desc",
    "date_asc",
    "name_asc",
    "name_desc",
    "year_desc",
    "year_asc",
    "size_desc",
}

ACTION_LABELS = {
    "upload": "بارگذاری سند",
    "publish": "انتشار از ویزارد",
    "reprocess": "بازایندکس سند",
    "reindex": "بازسازی ایندکس",
    "metadata": "ویرایش شناسنامه",
    "status": "تغییر وضعیت",
}


def _detect_type(suffix: str) -> str:
    return "pdf" if suffix.lower() == ".pdf" else "markdown"


def _validate_upload_file(file: UploadFile) -> str:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="فقط فایل‌های .md و .pdf و .txt و .docx مجاز هستند",
        )
    return suffix


def _read_markdown(path: Path) -> Optional[str]:
    """Return a file's text if it is ingestible markdown, else None.

    Only ``.md`` is sent to the engine — the RAG ingestion pipeline parses
    Markdown structure; PDFs/others are stored but not indexed (yet).
    """
    if path.suffix.lower() != ".md" or not path.exists():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning("could not read %s as utf-8 markdown: %s", path, exc)
        return None


def _strip_frontmatter(markdown: str) -> str:
    return _FRONTMATTER_RE.sub("", markdown or "", count=1).strip()


def _ocr_provenance(doc: Document) -> tuple[List[int], Optional[str]]:
    """Return ``(fallback_pages, quality)`` recorded in a document's front-matter.

    Only locally converted scans carry these keys; normal text uploads return
    ``([], None)``. Used by the admin UI to warn that some pages were recovered
    by a lower-quality local OCR fallback.
    """
    markdown = _read_markdown(UPLOAD_DIR / doc.filename)
    if not markdown:
        return [], None
    metadata, _body = regmeta.split_frontmatter(markdown)
    raw_pages = metadata.get("ocr_fallback_pages") or []
    if isinstance(raw_pages, str):
        raw_pages = [
            part.strip() for part in raw_pages.strip("[] ").split(",") if part.strip()
        ]
    pages: List[int] = []
    for page in raw_pages:
        try:
            pages.append(int(page))
        except (TypeError, ValueError):
            continue
    quality = metadata.get("ocr_quality")
    return sorted(set(pages)), str(quality) if quality else None


def _extract_chunks(markdown: str, limit: int = 80) -> List[Dict[str, Any]]:
    """Approximate the engine's Markdown chunks for the details drawer.

    The remote engine owns the real chunking. This deterministic preview groups
    each heading with the text below it (or falls back to paragraphs), so the
    admin can see what the document contains without exposing the engine API.
    """
    body = _strip_frontmatter(markdown)
    if not body:
        return []

    matches = list(_HEADING_RE.finditer(body))
    parts: List[tuple[Optional[str], str]] = []
    if matches:
        lead = body[: matches[0].start()].strip()
        if lead:
            parts.append((None, lead))
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
            parts.append((match.group(2).strip(), body[match.end() : end].strip()))
    else:
        parts = [(None, part.strip()) for part in re.split(r"\n\s*\n", body) if part.strip()]

    chunks: List[Dict[str, Any]] = []
    for index, (heading, text) in enumerate(parts[:limit], start=1):
        clean = " ".join(text.split())
        if not clean and not heading:
            continue
        chunks.append(
            {
                "id": f"chunk-{index}",
                "index": index,
                "heading": heading,
                "preview": (clean[:240] + "…") if len(clean) > 240 else clean,
                "chars": len(text),
            }
        )
    return chunks


def log_index_event(
    db: Session,
    doc: Document,
    action: str,
    status: str,
    *,
    detail: Optional[str] = None,
    actor: Optional[str] = None,
    commit: bool = True,
) -> DocumentIndexEvent:
    event = DocumentIndexEvent(
        document_id=doc.id,
        action=action,
        status=status,
        detail=detail or ACTION_LABELS.get(action),
        actor=actor,
    )
    db.add(event)
    if commit:
        db.commit()
        db.refresh(event)
    else:
        db.flush()
    return event


def _filtered_query(
    db: Session,
    *,
    status: Optional[str] = None,
    doc_type: Optional[str] = None,
    year: Optional[int] = None,
    search: Optional[str] = None,
):
    query = db.query(Document)
    if status and status != "all":
        query = query.filter(Document.status == status)
    if doc_type and doc_type != "all":
        if doc_type in {"markdown", "md"}:
            query = query.filter(Document.file_type.in_(["markdown", "md"]))
        else:
            query = query.filter(Document.file_type == doc_type)
    if year:
        query = query.filter(Document.regulation_year == year)
    term = (search or "").strip()
    if term:
        like = f"%{term}%"
        query = query.filter(
            or_(
                Document.original_name.ilike(like),
                Document.regulation_title.ilike(like),
                Document.regulation_key.ilike(like),
                Document.issued_by.ilike(like),
            )
        )
    return query


def _apply_sort(query, sort: Optional[str]):
    sort = sort if sort in SORT_OPTIONS else "date_desc"
    ordering = {
        "date_desc": (Document.uploaded_at.desc(), Document.id.desc()),
        "date_asc": (Document.uploaded_at.asc(), Document.id.asc()),
        "name_asc": (Document.original_name.asc(), Document.id.desc()),
        "name_desc": (Document.original_name.desc(), Document.id.desc()),
        "year_desc": (Document.regulation_year.desc(), Document.id.desc()),
        "year_asc": (Document.regulation_year.asc(), Document.id.desc()),
        "size_desc": (Document.size_bytes.desc(), Document.id.desc()),
    }[sort]
    return query.order_by(*ordering)


def query_documents(
    db: Session,
    *,
    status: Optional[str] = None,
    doc_type: Optional[str] = None,
    year: Optional[int] = None,
    search: Optional[str] = None,
    sort: Optional[str] = None,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> Dict[str, Any]:
    page = max(1, int(page or 1))
    page_size = min(MAX_PAGE_SIZE, max(1, int(page_size or DEFAULT_PAGE_SIZE)))
    query = _filtered_query(
        db, status=status, doc_type=doc_type, year=year, search=search
    )
    total = query.count()
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    items = (
        _apply_sort(query, sort)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    # Attach front-matter OCR provenance for the list badge (transient
    # attributes; Pydantic's from_attributes reads them).
    for doc in items:
        fallback_pages, quality = _ocr_provenance(doc)
        setattr(doc, "ocr_fallback_pages", fallback_pages)
        setattr(doc, "ocr_quality", quality)
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def list_document_ids(
    db: Session,
    *,
    status: Optional[str] = None,
    doc_type: Optional[str] = None,
    year: Optional[int] = None,
    search: Optional[str] = None,
) -> List[int]:
    query = _filtered_query(
        db, status=status, doc_type=doc_type, year=year, search=search
    ).with_entities(Document.id)
    return [row[0] for row in query.all()]


def document_stats(db: Session) -> Dict[str, Any]:
    docs = db.query(Document).all()
    status_counts = {"indexed": 0, "pending": 0, "error": 0}
    for doc in docs:
        status_counts[doc.status] = status_counts.get(doc.status, 0) + 1
    years = sorted({doc.regulation_year for doc in docs if doc.regulation_year})
    types = sorted({doc.file_type for doc in docs if doc.file_type})
    return {
        "total": len(docs),
        "indexed": status_counts.get("indexed", 0),
        "pending": status_counts.get("pending", 0),
        "error": status_counts.get("error", 0),
        "current": sum(1 for doc in docs if doc.is_current),
        "metadata_complete": sum(1 for doc in docs if doc.metadata_complete),
        "years": years,
        "types": types,
    }


def csv_rows(
    db: Session,
    *,
    status: Optional[str] = None,
    doc_type: Optional[str] = None,
    year: Optional[int] = None,
    search: Optional[str] = None,
    sort: Optional[str] = None,
) -> List[List[Any]]:
    docs = _apply_sort(
        _filtered_query(
            db, status=status, doc_type=doc_type, year=year, search=search
        ),
        sort,
    ).all()
    return [
        [
            doc.id,
            doc.original_name,
            doc.status,
            doc.regulation_year or "",
            doc.file_type,
            doc.uploaded_at.isoformat() if doc.uploaded_at else "",
            doc.regulation_title or "",
            doc.approval_date or "",
            doc.issued_by or "",
            "بله" if doc.is_current else "خیر",
            "بله" if doc.metadata_confirmed else "خیر",
            doc.metadata_complete and "بله" or "خیر",
            doc.size_bytes,
            doc.uploaded_by,
            doc.remote_doc_id or "",
        ]
        for doc in docs
    ]


CSV_HEADERS = [
    "id",
    "نام فایل",
    "وضعیت",
    "سال تصویب",
    "نوع",
    "تاریخ بارگذاری",
    "عنوان آیین‌نامه",
    "تاریخ تصویب",
    "مرجع تصویب",
    "نسخه جاری",
    "شناسنامه تأییدشده",
    "شناسنامه کامل",
    "حجم (بایت)",
    "بارگذاری‌کننده",
    "شناسه موتور",
]


def get_document_detail(doc_id: int, db: Session) -> Dict[str, Any]:
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="سند یافت نشد")

    path = UPLOAD_DIR / doc.filename
    markdown = _read_markdown(path)
    chunks: List[Dict[str, Any]] = []
    preview = None
    preview_kind = "unavailable"
    content_chars = 0
    notes: List[str] = []
    fallback_pages: List[int] = []
    ocr_quality: Optional[str] = None

    if markdown is not None:
        content_chars = len(markdown)
        preview_kind = "markdown"
        body = _strip_frontmatter(markdown)
        preview = body[:6000]
        if len(body) > 6000:
            notes.append("پیش‌نمایش به ۶٬۰۰۰ کاراکتر محدود شده است.")
        chunks = _extract_chunks(markdown)
        fallback_pages, ocr_quality = _ocr_provenance(doc)
    elif doc.file_type == "pdf":
        notes.append("پیش‌نمایش متن PDF در پنل ذخیره نمی‌شود؛ فایل اصلی در پایگاه دانش نگه داشته شده است.")
    elif not path.exists():
        notes.append("فایل ذخیره‌شده روی دیسک پیدا نشد.")
    else:
        notes.append("برای این نوع فایل پیش‌نمایش متنی در دسترس نیست.")

    events = (
        db.query(DocumentIndexEvent)
        .filter(DocumentIndexEvent.document_id == doc.id)
        .order_by(DocumentIndexEvent.created_at.desc(), DocumentIndexEvent.id.desc())
        .all()
    )
    history = [
        {
            "id": event.id,
            "action": event.action,
            "status": event.status,
            "detail": event.detail or ACTION_LABELS.get(event.action, event.action),
            "actor": event.actor,
            "created_at": event.created_at,
            "synthetic": False,
        }
        for event in events
    ]
    if not history:
        # Documents created before this log existed still get one honest row.
        history = [
            {
                "id": 0,
                "action": "upload",
                "status": doc.status,
                "detail": "ثبت اولیهٔ سند (تاریخچهٔ دقیق برای این سند ثبت نشده است)",
                "actor": doc.uploaded_by,
                "created_at": doc.uploaded_at,
                "synthetic": True,
            }
        ]

    return {
        "document": doc,
        "preview": preview,
        "preview_kind": preview_kind,
        "content_chars": content_chars,
        "content_chunks": len(chunks),
        "chunks": chunks,
        "index_history": history,
        "notes": notes,
        "ocr_fallback_pages": fallback_pages,
        "ocr_quality": ocr_quality,
    }


def _ensure_document_metadata(
    markdown: str, filename: str, *, confirmed: bool
) -> tuple[str, dict, bool]:
    """Return ``(markdown, metadata, confirmed)`` with front-matter materialised.

    A direct Markdown upload may already carry front-matter (then it is treated
    as confirmed by the uploader). Otherwise the same deterministic extractor
    used by the ingestion wizard proposes values and they are written into the
    file so the RAG engine receives them. The admin can edit them later.
    """
    metadata = regmeta.parse_frontmatter(markdown)
    if regmeta.has_meaningful_metadata(metadata):
        # Normalise/refresh the block without discarding extra keys.
        normalised = regmeta.upsert_frontmatter(markdown, metadata)
        return normalised, metadata, confirmed

    candidates = regmeta.extract_candidates(markdown, filename)
    metadata = candidates["suggested"]
    if regmeta.has_meaningful_metadata(metadata):
        return regmeta.upsert_frontmatter(markdown, metadata), metadata, False
    return markdown, metadata, False


async def save_upload(file: UploadFile, username: str, db: Session) -> Document:
    suffix = _validate_upload_file(file)

    stored_name = f"{uuid.uuid4()}{suffix}"
    dest = UPLOAD_DIR / stored_name

    content = await file.read()
    dest.write_bytes(content)

    markdown = _read_markdown(dest)
    metadata: dict = {}
    metadata_confirmed = False
    if markdown is not None:
        markdown, metadata, metadata_confirmed = _ensure_document_metadata(
            markdown, file.filename or "", confirmed=False
        )
        dest.write_text(markdown, encoding="utf-8")

    doc = Document(
        filename=stored_name,
        original_name=file.filename,
        file_type=_detect_type(suffix),
        uploaded_by=username,
        status="pending",
        size_bytes=len(content),
        regulation_title=metadata.get("regulation_title"),
        regulation_key=metadata.get("regulation_key"),
        regulation_year=metadata.get("regulation_year"),
        approval_date=metadata.get("approval_date"),
        issued_by=metadata.get("issued_by"),
        is_current=bool(metadata.get("is_current", True)),
        metadata_confirmed=metadata_confirmed,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Push the document to the remote engine so it is indexed into the active
    # model's collection. Off-loaded to a thread so the blocking HTTP call
    # doesn't stall the event loop. A remote failure leaves the file stored
    # locally with status "error" — the admin can retry via "reprocess".
    if rag_remote.is_enabled() and markdown is not None:
        try:
            result = await run_in_threadpool(
                rag_remote.index_document,
                regmeta.engine_document_name(metadata, file.filename or ""),
                markdown,
            )
            doc.remote_doc_id = result.get("doc_id")
            doc.status = "indexed"
        except rag_remote.RemoteUnavailable:
            logger.warning(
                "remote indexing failed for %s — stored locally only.", file.filename
            )
            doc.status = "error"
        db.commit()
        db.refresh(doc)

    log_index_event(
        db,
        doc,
        "upload",
        doc.status,
        detail="بارگذاری مستقیم فایل" if markdown is not None else "ذخیرهٔ فایل غیرقابل‌ایندکس",
        actor=username,
    )
    return doc


async def save_uploads(
    files: Sequence[UploadFile], username: str, db: Session
) -> List[Document]:
    """Store and index multiple uploads.

    All file extensions are validated before anything is written, so a bad file
    does not leave a partially-created batch. Indexing still happens per document:
    if the remote engine rejects one Markdown file, that row is kept locally with
    status="error" and the rest of the batch continues.
    """
    files = list(files or [])
    if not files:
        raise HTTPException(
            status_code=400, detail="هیچ فایلی برای بارگذاری ارسال نشده است"
        )
    for file in files:
        _validate_upload_file(file)

    docs: List[Document] = []
    for file in files:
        docs.append(await save_upload(file, username, db))
    return docs


def list_documents(db: Session) -> List[Document]:
    return db.query(Document).order_by(Document.uploaded_at.desc()).all()


def _delete_remote_chunks(doc: Document) -> None:
    """Delete a document's remote chunks before removing the local row.

    No-op for PDFs/non-indexed documents (remote_doc_id is NULL) and for fully
    offline/mock mode. Raises RemoteUnavailable when the Kaggle engine is enabled
    but cannot confirm deletion.
    """
    if rag_remote.is_enabled() and doc.remote_doc_id:
        rag_remote.delete_document(doc.remote_doc_id)


def _delete_local_record(doc: Document, db: Session) -> None:
    try:
        (UPLOAD_DIR / doc.filename).unlink(missing_ok=True)
    except Exception:
        pass
    db.query(DocumentIndexEvent).filter(
        DocumentIndexEvent.document_id == doc.id
    ).delete(synchronize_session=False)
    db.delete(doc)


def delete_document(doc_id: int, db: Session) -> None:
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="سند یافت نشد")

    # If this document was indexed on the engine, its chunks MUST be removed
    # there BEFORE we drop the local record — otherwise the bot could keep
    # returning the deleted (stale) document. We fail loudly and KEEP the record
    # if the engine can't be reached, so the index is never left inconsistent;
    # the admin simply retries once the connection is back.
    try:
        _delete_remote_chunks(doc)
    except rag_remote.RemoteUnavailable:
        logger.warning(
            "remote delete failed for doc_id=%s — keeping the record.",
            doc.remote_doc_id,
        )
        raise HTTPException(
            status_code=503,
            detail="حذف از موتور انجام نشد چون سرور موتور در دسترس نیست. "
            "اتصال را بررسی و دوباره تلاش کنید.",
        )

    _delete_local_record(doc, db)
    db.commit()


def delete_documents(doc_ids: Sequence[int], db: Session) -> dict:
    """Bulk-delete selected documents locally and from the remote engine.

    Deletion is intentionally per-document and best-effort: a row is deleted
    locally only after its remote chunks are deleted (or when it was never
    indexed remotely). If Kaggle/ngrok is down for one document, that document is
    left in the table with a failure reason while other safe deletions continue.
    """
    unique_ids = list(dict.fromkeys(int(i) for i in (doc_ids or [])))
    if not unique_ids:
        raise HTTPException(status_code=400, detail="هیچ سندی برای حذف انتخاب نشده است")

    docs = db.query(Document).filter(Document.id.in_(unique_ids)).all()
    docs_by_id = {doc.id: doc for doc in docs}

    deleted_ids: list[int] = []
    failed: list[dict] = []

    for doc_id in unique_ids:
        doc = docs_by_id.get(doc_id)
        if doc is None:
            failed.append({"id": doc_id, "reason": "سند یافت نشد"})
            continue
        try:
            _delete_remote_chunks(doc)
        except rag_remote.RemoteUnavailable:
            logger.warning(
                "remote bulk delete failed for doc_id=%s — keeping local row.",
                doc.remote_doc_id,
            )
            failed.append(
                {
                    "id": doc_id,
                    "name": doc.original_name,
                    "reason": "حذف از موتور RAG انجام نشد؛ اتصال Kaggle/ngrok را بررسی کنید",
                }
            )
            continue

        _delete_local_record(doc, db)
        deleted_ids.append(doc_id)

    db.commit()
    return {
        "requested": len(unique_ids),
        "deleted": len(deleted_ids),
        "failed_count": len(failed),
        "deleted_ids": deleted_ids,
        "failed": failed,
    }


def reprocess_document(
    doc_id: int, db: Session, *, actor: Optional[str] = None
) -> Document:
    """Re-index a single document on the remote engine (admin "reprocess").

    Re-sends the stored markdown so the engine drops and rebuilds this doc's
    chunks with the current settings. Falls back to a status flip when the
    engine is offline or the file is not ingestible markdown.
    """
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="سند یافت نشد")

    markdown = _read_markdown(UPLOAD_DIR / doc.filename)
    metadata = regmeta.metadata_from_object(doc)
    if markdown is not None and regmeta.has_meaningful_metadata(metadata):
        markdown = regmeta.upsert_frontmatter(markdown, metadata)
        (UPLOAD_DIR / doc.filename).write_text(markdown, encoding="utf-8")

    if rag_remote.is_enabled() and markdown is not None:
        try:
            result = rag_remote.index_document(
                regmeta.engine_document_name(metadata, doc.original_name), markdown
            )
            doc.remote_doc_id = result.get("doc_id")
            doc.status = "indexed"
        except rag_remote.RemoteUnavailable:
            doc.status = "error"
    else:
        # No remote (or non-markdown): keep the Phase-1 mock behaviour.
        doc.status = "indexed"

    db.commit()
    db.refresh(doc)
    log_index_event(
        db,
        doc,
        "reprocess",
        doc.status,
        detail="بازایندکس دستی سند",
        actor=actor,
    )
    return doc


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _write_text_atomic(path: Path, text: str) -> None:
    """Write Markdown/front-matter atomically (temp file + os.replace)."""
    tmp = path.with_name(f"{path.name}.tmp-{uuid.uuid4().hex[:8]}")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _job_dict(job: Optional[ReindexJob]) -> Optional[dict]:
    if job is None:
        return None
    return {
        "id": job.id,
        "status": job.status,
        "actor": job.actor,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "heartbeat_at": job.heartbeat_at.isoformat() if job.heartbeat_at else None,
        "total": job.total,
        "processed": job.processed,
        "failed": job.failed,
        "error": job.error,
    }


def _recover_stale_jobs(db: Session, now: datetime) -> int:
    """Mark RUNNING jobs with an expired heartbeat as INTERRUPTED.

    Called at startup and before starting a new job. Their unfinished items are
    marked FAILED with ``job interrupted`` so the admin can see what was lost;
    a new job re-sends every Markdown document idempotently.
    """
    cutoff = now - timedelta(seconds=REINDEX_JOB_LEASE_SECONDS)
    recovered = 0
    for job in db.query(ReindexJob).filter(ReindexJob.status == "RUNNING").all():
        heartbeat = _as_utc(job.heartbeat_at) or _as_utc(job.started_at)
        if heartbeat is not None and heartbeat >= cutoff:
            continue
        job.status = "INTERRUPTED"
        job.finished_at = now
        job.error = "heartbeat expired"
        db.query(ReindexItem).filter(
            ReindexItem.job_id == job.id,
            ReindexItem.status.in_(["PENDING", "INDEXING"]),
        ).update(
            {"status": "FAILED", "error": "job interrupted"},
            synchronize_session=False,
        )
        recovered += 1
    if recovered:
        db.commit()
    return recovered


def recover_interrupted_jobs() -> int:
    """Startup hook: recover jobs left RUNNING by a killed process."""
    db = SessionLocal()
    try:
        return _recover_stale_jobs(db, _utcnow())
    finally:
        db.close()


def _start_job(actor: Optional[str]) -> tuple[int, List[Dict[str, Any]]]:
    """Create the job + per-document items in one short transaction.

    Raises HTTP 409 when another RUNNING job exists. The partial unique index
    is the real inter-process lock; this check only produces a clean error.
    """
    db = SessionLocal()
    try:
        _recover_stale_jobs(db, _utcnow())
        running = (
            db.query(ReindexJob)
            .filter(ReindexJob.status == "RUNNING")
            .first()
        )
        if running is not None:
            raise HTTPException(
                status_code=409,
                detail=f"بازسازی ایندکس دیگری در حال اجراست (job {running.id})",
            )

        docs = (
            db.query(Document)
            .order_by(Document.id)
            .all()
        )
        docs = [
            {
                "id": doc.id,
                "filename": doc.filename,
                "original_name": doc.original_name,
                "metadata": regmeta.metadata_from_object(doc),
            }
            for doc in docs
            if Path(doc.filename).suffix.lower() == ".md"
        ]

        now = _utcnow()
        job = ReindexJob(
            status="RUNNING",
            actor=actor,
            started_at=now,
            heartbeat_at=now,
            total=len(docs),
            processed=0,
            failed=0,
        )
        db.add(job)
        db.flush()
        if docs:
            db.add_all(
                [
                    ReindexItem(
                        job_id=job.id,
                        document_id=entry["id"],
                        status="PENDING",
                    )
                    for entry in docs
                ]
            )
        db.commit()
        return int(job.id), docs
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="بازسازی ایندکس دیگری در حال اجراست",
        ) from exc
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _claim_item(job_id: int, document_id: int) -> bool:
    db = SessionLocal()
    try:
        item = (
            db.query(ReindexItem)
            .filter(
                ReindexItem.job_id == job_id,
                ReindexItem.document_id == document_id,
            )
            .first()
        )
        if item is None or item.status in ("INDEXED", "FAILED"):
            return False
        item.status = "INDEXING"
        item.updated_at = _utcnow()
        job = db.get(ReindexJob, job_id)
        if job is not None:
            job.heartbeat_at = _utcnow()
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _finish_item(
    job_id: int,
    document_id: int,
    *,
    ok: bool,
    remote_doc_id: Optional[str] = None,
    error: Optional[str] = None,
) -> None:
    """Record one document's outcome in a short transaction.

    This is the only place that writes Document/Item/Event for an item, so a
    remote call can never run inside this transaction.
    """
    db = SessionLocal()
    try:
        item = (
            db.query(ReindexItem)
            .filter(
                ReindexItem.job_id == job_id,
                ReindexItem.document_id == document_id,
            )
            .first()
        )
        if item is None:
            return
        already_done = item.status in ("INDEXED", "FAILED")
        item.status = "INDEXED" if ok else "FAILED"
        item.error = error
        if remote_doc_id:
            item.remote_doc_id = remote_doc_id
        item.updated_at = _utcnow()

        doc = db.get(Document, document_id)
        if doc is not None:
            if remote_doc_id:
                doc.remote_doc_id = remote_doc_id
            doc.status = "indexed" if ok else "error"

        job = db.get(ReindexJob, job_id)
        actor = job.actor if job is not None else None
        event = (
            db.query(DocumentIndexEvent)
            .filter(
                DocumentIndexEvent.job_id == job_id,
                DocumentIndexEvent.document_id == document_id,
                DocumentIndexEvent.action == "reindex",
            )
            .first()
        )
        event_status = "indexed" if ok else "error"
        detail = "بازسازی کامل ایندکس" if ok else (error or "بازسازی ایندکس ناموفق بود")
        if event is None:
            db.add(
                DocumentIndexEvent(
                    document_id=document_id,
                    job_id=job_id,
                    action="reindex",
                    status=event_status,
                    detail=detail,
                    actor=actor,
                )
            )
        else:
            event.status = event_status
            event.detail = detail
            event.actor = actor

        if job is not None:
            job.heartbeat_at = _utcnow()
            if not already_done:
                job.processed = (job.processed or 0) + 1
                if not ok:
                    job.failed = (job.failed or 0) + 1

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _mark_item_failed_safe(
    job_id: int,
    document_id: int,
    *,
    error: str,
    remote_doc_id: Optional[str] = None,
) -> None:
    """Fallback after ``_finish_item`` itself failed (DB error after remote)."""
    db = SessionLocal()
    try:
        item = (
            db.query(ReindexItem)
            .filter(
                ReindexItem.job_id == job_id,
                ReindexItem.document_id == document_id,
            )
            .first()
        )
        if item is None:
            return
        already_done = item.status in ("INDEXED", "FAILED")
        item.status = "FAILED"
        item.error = (error or "db error")[:2000]
        if remote_doc_id:
            item.remote_doc_id = remote_doc_id
        item.updated_at = _utcnow()

        doc = db.get(Document, document_id)
        if doc is not None:
            doc.status = "error"
            if remote_doc_id:
                doc.remote_doc_id = remote_doc_id

        job = db.get(ReindexJob, job_id)
        if job is not None:
            job.heartbeat_at = _utcnow()
            if not already_done:
                job.processed = (job.processed or 0) + 1
                job.failed = (job.failed or 0) + 1
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("could not record failed reindex item job=%s doc=%s", job_id, document_id)
    finally:
        db.close()


def _finish_job(job_id: int, *, fatal_error: Optional[str] = None) -> dict:
    db = SessionLocal()
    try:
        job = db.get(ReindexJob, job_id)
        if job is None:
            return {"job_id": job_id, "status": "MISSING", "indexed": 0, "failed": 0}
        indexed = (
            db.query(func.count(ReindexItem.id))
            .filter(ReindexItem.job_id == job_id, ReindexItem.status == "INDEXED")
            .scalar()
            or 0
        )
        failed = (
            db.query(func.count(ReindexItem.id))
            .filter(ReindexItem.job_id == job_id, ReindexItem.status == "FAILED")
            .scalar()
            or 0
        )
        job.processed = int(indexed + failed)
        job.failed = int(failed)
        job.status = "FAILED" if fatal_error else "COMPLETED"
        job.error = fatal_error
        job.finished_at = _utcnow()
        job.heartbeat_at = job.finished_at
        db.commit()
        if failed == 0 and fatal_error is None:
            # The active collection now matches the documents — clear the
            # display flag atomically, outside the DB transaction.
            settings_service.set_reindex_pending(False)
        return {
            "job_id": job_id,
            "status": job.status,
            "total": job.total,
            "processed": job.processed,
            "indexed": int(indexed),
            "failed": int(failed),
            "error": fatal_error,
        }
    except Exception:
        db.rollback()
        logger.exception("could not finalize reindex job %s", job_id)
        return {
            "job_id": job_id,
            "status": "FAILED",
            "indexed": 0,
            "failed": 0,
            "error": "could not finalize job",
        }
    finally:
        db.close()


def reindex_all(*, actor: Optional[str] = None) -> dict:
    """Re-index every locally-stored .md document on the remote engine.

    Phase 2 contract:
      * one RUNNING job enforced by a partial unique index (409 for a second);
      * the document list is a short read/DTO, then the Session closes;
      * the remote call runs **outside** any DB transaction;
      * each document's outcome is written in its own short transaction;
      * one failed document never aborts the rest;
      * Markdown and ``index_state.json`` writes are atomic;
      * a DB failure after a successful remote call leaves a FAILED item with
        the remote id for reconciliation.

    Idempotent: the engine drops a document's previous chunks before re-adding,
    and the content-hash ``doc_id`` is model-independent, so ``remote_doc_id``
    stays valid across model switches.
    """
    if not rag_remote.is_enabled():
        return {"total": 0, "indexed": 0, "failed": 0, "note": "remote engine disabled"}

    job_id, docs = _start_job(actor)
    fatal_error: Optional[str] = None
    try:
        for entry in docs:
            if not _claim_item(job_id, entry["id"]):
                continue

            document_id = entry["id"]
            filename = entry["filename"]
            metadata = entry["metadata"] or {}
            markdown = _read_markdown(UPLOAD_DIR / filename)
            if markdown is None:
                try:
                    _finish_item(
                        job_id,
                        document_id,
                        ok=False,
                        error="filesystem: markdown not readable",
                    )
                except Exception:
                    logger.exception("reindex markdown failure record failed doc=%s", document_id)
                    _mark_item_failed_safe(
                        job_id, document_id, error="filesystem: markdown not readable"
                    )
                continue

            if regmeta.has_meaningful_metadata(metadata):
                markdown = regmeta.upsert_frontmatter(markdown, metadata)
                try:
                    _write_text_atomic(UPLOAD_DIR / filename, markdown)
                except OSError as exc:
                    logger.warning("reindex frontmatter write failed for %s: %s", filename, exc)
                    try:
                        _finish_item(
                            job_id,
                            document_id,
                            ok=False,
                            error=f"filesystem: {exc}",
                        )
                    except Exception:
                        logger.exception("reindex filesystem failure record failed doc=%s", document_id)
                        _mark_item_failed_safe(
                            job_id, document_id, error=f"filesystem: {exc}"
                        )
                    continue

            try:
                result = rag_remote.index_document(
                    regmeta.engine_document_name(metadata, entry["original_name"]),
                    markdown,
                )
            except rag_remote.RemoteUnavailable as exc:
                logger.warning("reindex remote unavailable for doc=%s: %s", document_id, exc)
                try:
                    _finish_item(
                        job_id,
                        document_id,
                        ok=False,
                        error=f"remote_unavailable: {exc}",
                    )
                except Exception:
                    logger.exception("reindex remote failure record failed doc=%s", document_id)
                    _mark_item_failed_safe(
                        job_id, document_id, error=f"remote_unavailable: {exc}"
                    )
                continue
            except Exception as exc:  # noqa: BLE001 — per-document isolation
                logger.exception("reindex remote error for doc=%s", document_id)
                try:
                    _finish_item(
                        job_id,
                        document_id,
                        ok=False,
                        error=f"remote_error: {exc}",
                    )
                except Exception:
                    _mark_item_failed_safe(
                        job_id, document_id, error=f"remote_error: {exc}"
                    )
                continue

            remote_doc_id = (result or {}).get("doc_id")
            try:
                _finish_item(
                    job_id,
                    document_id,
                    ok=True,
                    remote_doc_id=remote_doc_id,
                )
            except Exception as exc:  # noqa: BLE001 — remote succeeded, DB failed
                logger.exception(
                    "reindex DB write failed after successful remote index doc=%s", document_id
                )
                _mark_item_failed_safe(
                    job_id,
                    document_id,
                    error=f"db_error_after_remote: {exc}",
                    remote_doc_id=remote_doc_id,
                )
    except Exception as exc:  # noqa: BLE001 — fatal loop error, close the job
        fatal_error = f"{type(exc).__name__}: {exc}"
        logger.exception("reindex job %s failed", job_id)

    return _finish_job(job_id, fatal_error=fatal_error)


def reindex_status(db: Session) -> dict:
    """Whether a full re-index is pending, plus the latest job state.

    Phase 2: this endpoint is **read-only** — it no longer mutates the persisted
    flag. The flag is written only when a job finishes (atomically). ``pending``
    is derived from the engine's live chunk count when reachable, otherwise from
    the persisted flag.
    """
    doc_count = db.query(Document).count()
    last_job = (
        db.query(ReindexJob).order_by(ReindexJob.id.desc()).first()
    )

    pending: Optional[bool] = None
    if rag_remote.is_enabled():
        try:
            indexed = rag_remote.health().get("indexed_chunks") or 0
            pending = doc_count > 0 and indexed == 0
        except rag_remote.RemoteUnavailable:
            pending = None
    if pending is None:
        pending = settings_service.is_reindex_pending()

    running = bool(last_job is not None and last_job.status == "RUNNING")
    return {
        "pending_reindex": bool(pending or running),
        "document_count": doc_count,
        "running_job": running,
        "last_job": _job_dict(last_job),
    }


def update_document_metadata(
    doc_id: int, payload: Dict[str, Any], db: Session, *, actor: Optional[str] = None
) -> Document:
    """Edit a document's regulation identity card and re-index it.

    The stored Markdown is the source of truth: the new metadata is written as
    YAML front-matter and the document is sent to the engine again so chunk
    metadata (and therefore answers) immediately reflect the change.
    """
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="سند یافت نشد")

    metadata = regmeta.validate_metadata(payload)
    if not metadata.get("source_filename"):
        metadata["source_filename"] = (
            regmeta.metadata_from_object(doc).get("source_filename")
            or doc.original_name
        )
    markdown = _read_markdown(UPLOAD_DIR / doc.filename)
    if markdown is not None:
        markdown = regmeta.upsert_frontmatter(markdown, metadata)
        (UPLOAD_DIR / doc.filename).write_text(markdown, encoding="utf-8")

    regmeta.apply_metadata_to_object(doc, metadata)
    doc.metadata_confirmed = True

    if rag_remote.is_enabled() and markdown is not None:
        try:
            result = rag_remote.index_document(
                regmeta.engine_document_name(metadata, doc.original_name), markdown
            )
            doc.remote_doc_id = result.get("doc_id")
            doc.status = "indexed"
        except rag_remote.RemoteUnavailable:
            doc.status = "error"

    db.commit()
    db.refresh(doc)
    log_index_event(
        db,
        doc,
        "metadata",
        doc.status,
        detail="شناسنامهٔ آیین‌نامه تأیید/ویرایش شد",
        actor=actor,
    )
    return doc


def update_status(
    doc_id: int, status: str, db: Session, *, actor: Optional[str] = None
) -> Document:
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="سند یافت نشد")
    doc.status = status
    db.commit()
    db.refresh(doc)
    log_index_event(
        db, doc, "status", doc.status, detail=f"وضعیت به {status} تغییر کرد", actor=actor
    )
    return doc


def reprocess_documents(
    doc_ids: Sequence[int], db: Session, *, actor: Optional[str] = None
) -> dict:
    """Bulk re-index selected documents, best-effort per row."""
    unique_ids = list(dict.fromkeys(int(i) for i in (doc_ids or [])))
    if not unique_ids:
        raise HTTPException(status_code=400, detail="هیچ سندی انتخاب نشده است")

    results = []
    indexed = failed = 0
    for doc_id in unique_ids:
        try:
            doc = reprocess_document(doc_id, db, actor=actor)
            results.append(
                {"id": doc_id, "status": doc.status, "name": doc.original_name}
            )
            if doc.status == "indexed":
                indexed += 1
            else:
                failed += 1
        except HTTPException as exc:
            failed += 1
            results.append({"id": doc_id, "status": "error", "reason": exc.detail})
    return {
        "requested": len(unique_ids),
        "indexed": indexed,
        "failed_count": failed,
        "results": results,
    }


def get_document_count(db: Session) -> int:
    return db.query(Document).count()


def get_status_counts(db: Session) -> dict:
    docs = db.query(Document).all()
    counts = {"indexed": 0, "pending": 0, "error": 0}
    for d in docs:
        counts[d.status] = counts.get(d.status, 0) + 1
    return counts
