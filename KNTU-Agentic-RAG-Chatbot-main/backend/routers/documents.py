from __future__ import annotations

import csv
import io
from typing import List, Optional

from database import get_db
from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import Response
from schemas import (
    DocumentBulkDeleteRequest,
    DocumentBulkReindexRequest,
    DocumentDetailOut,
    DocumentOut,
    DocumentPageOut,
    DocumentStatsOut,
    DocumentStatusUpdate,
    RegulationMetadataIn,
)
from services import auth_service, document_service
from sqlalchemy.orm import Session

router = APIRouter(prefix="/documents", tags=["documents"])


def _require_admin(
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
):
    user = auth_service.get_user_from_header(x_demo_user)
    if not user or user["role"] != "admin":
        raise HTTPException(status_code=403, detail="دسترسی فقط برای مسئول آموزش")
    return user


@router.post("/upload", response_model=DocumentOut)
async def upload(
    file: UploadFile = File(...),
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    doc = await document_service.save_upload(file, user["username"], db)
    return doc


@router.post("/upload/batch", response_model=List[DocumentOut])
async def upload_batch(
    files: List[UploadFile] = File(...),
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Upload and index multiple documents in one request.

    Markdown files are pushed to the remote Kaggle RAG service one-by-one so each
    gets its own engine doc_id for later deletion/re-indexing. Non-Markdown files
    are stored locally exactly like the single-upload path and remain unindexed.
    """
    return await document_service.save_uploads(files, user["username"], db)


@router.get("/", response_model=DocumentPageOut)
def list_docs(
    status: Optional[str] = Query(default=None),
    doc_type: Optional[str] = Query(default=None, alias="type"),
    year: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort: Optional[str] = Query(default="date_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Filtered, sorted and paginated document list for the admin page.

    Filters live in the URL on the frontend, so refresh/back keeps the view.
    """
    return document_service.query_documents(
        db,
        status=status,
        doc_type=doc_type,
        year=year,
        search=search,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/stats", response_model=DocumentStatsOut)
def document_stats(
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    return document_service.document_stats(db)


@router.get("/ids")
def document_ids(
    status: Optional[str] = Query(default=None),
    doc_type: Optional[str] = Query(default=None, alias="type"),
    year: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """IDs for «حذف همه» without pulling every document row."""
    return document_service.list_document_ids(
        db, status=status, doc_type=doc_type, year=year, search=search
    )


@router.get("/export.csv")
def export_documents(
    status: Optional[str] = Query(default=None),
    doc_type: Optional[str] = Query(default=None, alias="type"),
    year: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort: Optional[str] = Query(default="date_desc"),
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """CSV export of the current filtered view (UTF-8 BOM for Excel)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(document_service.CSV_HEADERS)
    writer.writerows(
        document_service.csv_rows(
            db, status=status, doc_type=doc_type, year=year, search=search, sort=sort
        )
    )
    content = "\ufeff" + buffer.getvalue()
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="documents.csv"'},
    )


@router.post("/bulk-delete")
def bulk_delete_docs(
    body: DocumentBulkDeleteRequest,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Delete selected documents locally and from the remote RAG index.

    Documents already indexed on Kaggle are deleted from the remote engine first;
    a document is removed from the local DB only after its remote chunks are gone,
    so stale ChromaDB vectors are not left behind when the engine is unreachable.
    """
    return document_service.delete_documents(body.ids, db)


@router.post("/bulk-reindex")
def bulk_reindex_docs(
    body: DocumentBulkReindexRequest,
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Re-index several selected documents in one request."""
    return document_service.reprocess_documents(
        body.ids, db, actor=user["username"]
    )


@router.get("/{doc_id}/detail", response_model=DocumentDetailOut)
def document_detail(
    doc_id: int,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Preview text, approximate chunks and the index-event history."""
    return document_service.get_document_detail(doc_id, db)


@router.delete("/{doc_id}")
def delete_doc(
    doc_id: int,
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    document_service.delete_document(doc_id, db)
    return {"message": "سند حذف شد"}


@router.patch("/{doc_id}/status", response_model=DocumentOut)
def patch_status(
    doc_id: int,
    body: DocumentStatusUpdate,
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    return document_service.update_status(
        doc_id, body.status, db, actor=user["username"]
    )


@router.patch("/{doc_id}/metadata", response_model=DocumentOut)
def patch_metadata(
    doc_id: int,
    body: RegulationMetadataIn,
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Confirm/edit the regulation year, date, title and issuer."""
    return document_service.update_document_metadata(
        doc_id, body.model_dump(), db, actor=user["username"]
    )


@router.post("/{doc_id}/reprocess", response_model=DocumentOut)
def reprocess(
    doc_id: int,
    user: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Re-index a single document on the remote engine (drops + rebuilds its
    chunks with the current settings). Falls back to a status flip when the
    engine is offline."""
    return document_service.reprocess_document(doc_id, db, actor=user["username"])


@router.get("/reindex-status")
def reindex_status(
    _: dict = Depends(_require_admin),
    db: Session = Depends(get_db),
):
    """Whether a full re-index is pending (e.g. after an embedding-model switch)
    and how many documents exist — shown as a warning on the settings AND
    documents pages so the admin always notices."""
    return document_service.reindex_status(db)


@router.post("/reindex")
def reindex_all(
    user: dict = Depends(_require_admin),
):
    """Re-index all locally-stored documents on the remote engine.

    Phase 2: the endpoint takes no request-scoped Session. The service owns
    short Sessions (job creation, per-document result) and runs the remote call
    outside any transaction. A second concurrent request receives HTTP 409.
    """
    return document_service.reindex_all(actor=user["username"])
