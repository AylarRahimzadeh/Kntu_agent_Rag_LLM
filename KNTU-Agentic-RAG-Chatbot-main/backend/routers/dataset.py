"""Admin knowledge-base browser (Phase 3).

Read-only views over the frozen `dataset-audit` corpus plus a small sidecar
PATCH for document metadata.  Authorization intentionally reuses the existing
admin dependency (`_require_admin` = role ``admin``); the roadmap's
``_require_officer`` name refers to the same education-officer role.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from routers.admin import _require_admin as _require_officer
from routers.admin import _require_super_admin
from schemas import DatasetMetadataPatch, DatasetPatch
from services import dataset_service, metadata_edit_service

router = APIRouter(prefix="/admin/dataset", tags=["dataset"])


@router.get("")
def list_dataset(
    degree: Optional[str] = Query(default=None),
    doc_type: Optional[str] = Query(default=None),
    year: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: dict = Depends(_require_officer),
):
    """Filtered document list (183 rows from manifest.csv)."""
    try:
        return dataset_service.list_documents(
            degree=degree,
            doc_type=doc_type,
            year=year,
            q=q,
            page=page,
            page_size=page_size,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=f"dataset is unavailable: {exc}")


@router.get("/{doc_id}")
def get_dataset_document(
    doc_id: str,
    _: dict = Depends(_require_officer),
):
    """Document metadata + section/article tree (no article bodies)."""
    try:
        return dataset_service.get_document(doc_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="سند یافت نشد")


@router.get("/{doc_id}/markdown")
def get_dataset_markdown(
    doc_id: str,
    _: dict = Depends(_require_officer),
):
    """Full Markdown body (tables preserved) for the document viewer."""
    try:
        return dataset_service.document_markdown(doc_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="سند یافت نشد")
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="فایل مارک‌داون در دسترس نیست")
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/{doc_id}/articles/{article_no}")
def get_dataset_article(
    doc_id: str,
    article_no: int,
    _: dict = Depends(_require_officer),
):
    """One article with notes, clauses and resolved cross-references."""
    try:
        return dataset_service.get_article(doc_id, article_no)
    except KeyError:
        raise HTTPException(status_code=404, detail="ماده یافت نشد")


@router.get("/{doc_id}/sentences")
def get_dataset_sentences(
    doc_id: str,
    article_no: Optional[int] = Query(default=None),
    _: dict = Depends(_require_officer),
):
    """Sentence-split article/note/outline text for quick review."""
    try:
        return dataset_service.get_sentences(doc_id, article_no=article_no)
    except KeyError:
        raise HTTPException(status_code=404, detail="سند یافت نشد")


@router.get("/{doc_id}/search")
def search_dataset_document(
    doc_id: str,
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=30, ge=1, le=100),
    _: dict = Depends(_require_officer),
):
    """In-document search over articles, notes, clauses and outline."""
    try:
        return dataset_service.search_document(doc_id, q, limit=limit)
    except KeyError:
        raise HTTPException(status_code=404, detail="سند یافت نشد")


@router.get("/{doc_id}/file")
def get_dataset_file(
    doc_id: str,
    _: dict = Depends(_require_officer),
):
    """Stream the original PDF/DOC/DOCX/JPG for side-by-side review."""
    try:
        path, media_type = dataset_service.file_path(doc_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="سند یافت نشد")
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="فایل اصلی در دسترس نیست")
    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail="مسیر فایل خارج از پایگاه داده است",
        ) from exc
    except OSError as exc:
        # Windows Search can hold the duplicate regulation PDF open.
        raise HTTPException(
            status_code=409,
            detail=f"فایل اصلی موقتاً قفل است: {exc}",
        ) from exc
    return FileResponse(
        path,
        media_type=media_type,
        filename=path.name,
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.patch("/{doc_id}/metadata")
def patch_dataset_metadata(
    doc_id: str,
    body: DatasetMetadataPatch,
    actor: dict = Depends(_require_super_admin),
):
    """Supervisor-only Jalali metadata edit (manifest + knowledge JSONL).

    The shared service validates, backs up, writes atomically, appends an audit
    entry and sets ``reindex_pending``.
    """
    patch = body.model_dump(exclude_unset=True)
    try:
        result = metadata_edit_service.update_document_metadata(
            doc_id, patch, actor=actor.get("username"), write=True
        )
    except metadata_edit_service.MetadataValidationError as exc:
        if any(
            error.get("code") == "doc_id_not_in_manifest"
            for error in exc.errors
        ):
            raise HTTPException(status_code=404, detail="سند یافت نشد")
        raise HTTPException(
            status_code=422,
            detail={"errors": exc.errors, "warnings": exc.warnings},
        ) from exc
    document = dataset_service.get_document(doc_id)
    document["metadata_update"] = result
    document["parent"] = result.get("parent")
    document["reindex_pending"] = bool(result.get("reindex_pending"))
    return document


@router.patch("/{doc_id}")
def patch_dataset_document(
    doc_id: str,
    body: DatasetPatch,
    actor: dict = Depends(_require_super_admin),
):
    """Legacy sidecar edit (supervisor only); new edits use ``/metadata``."""
    patch = body.model_dump(exclude_unset=True)
    try:
        return dataset_service.update_document(
            doc_id, patch, actor=actor.get("username")
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="سند یافت نشد")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
