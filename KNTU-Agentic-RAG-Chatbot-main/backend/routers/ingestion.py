from __future__ import annotations

from typing import Any, Dict, List, Optional

from database import get_db
from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile
from pydantic import BaseModel
from schemas import RegulationMetadataIn
from sqlalchemy.orm import Session

from services import auth_service, ingestion_service
from services import regulation_metadata as regmeta

router = APIRouter(prefix="/ingestion", tags=["ingestion"])


def _require_officer(
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
) -> dict:
    user = auth_service.get_user_from_header(x_demo_user)
    if not user or user.get("role") != "admin":
        raise HTTPException(
            status_code=403,
            detail="دسترسی به بخش بارگذاری آیین‌نامه فقط برای مسئولان آموزش مجاز است",
        )
    return user


class MarkdownUpdateRequest(BaseModel):
    markdown: str


class NodeUpdateRequest(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None


class NodeReviewRequest(BaseModel):
    node_ids: List[str]
    approved: bool = True


def _serialize_job(job) -> Dict[str, Any]:
    metadata = regmeta.metadata_from_object(job)
    return {
        "id": job.id,
        "created_by": job.created_by,
        "original_filename": job.original_filename,
        "status": job.status,
        "current_step": job.current_step,
        "error": job.error,
        "pdf_path": job.pdf_path,
        "raw_md_path": job.raw_md_path,
        "approved_md_path": job.approved_md_path,
        "md_sha256": job.md_sha256,
        "doc_id": job.doc_id,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
        "approved_by": job.approved_by,
        "approved_at": job.approved_at.isoformat() if job.approved_at else None,
        "metadata": metadata,
        "metadata_confirmed": bool(getattr(job, "metadata_confirmed", False)),
        "metadata_warning": regmeta.metadata_warning(
            metadata, bool(getattr(job, "metadata_confirmed", False))
        ),
    }


@router.post("/jobs")
async def create_job(
    file: UploadFile = File(...),
    user: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    job = await ingestion_service.create_ingestion_job(file, user["username"], db)
    return _serialize_job(job)


@router.get("/jobs")
def list_my_jobs(
    user: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    jobs = ingestion_service.list_jobs(user["username"], db)
    return [_serialize_job(j) for j in jobs]


@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: int,
    _: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    job = ingestion_service.get_job(job_id, db)
    return _serialize_job(job)


@router.get("/jobs/{job_id}/preview")
def get_job_preview(
    job_id: int,
    _: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return ingestion_service.get_job_preview(job_id, db)


@router.put("/jobs/{job_id}/markdown")
def update_job_markdown(
    job_id: int,
    body: MarkdownUpdateRequest,
    _: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    job = ingestion_service.update_job_markdown(job_id, body.markdown, db)
    return _serialize_job(job)


@router.put("/jobs/{job_id}/metadata")
def update_job_metadata(
    job_id: int,
    body: RegulationMetadataIn,
    _: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return ingestion_service.update_job_metadata(
        job_id, body.model_dump(), db
    )


@router.put("/jobs/{job_id}/nodes/{node_id}")
def update_job_node(
    job_id: int,
    node_id: str,
    body: NodeUpdateRequest,
    _: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return ingestion_service.update_job_node(
        job_id, node_id, body.title, body.content, db
    )


@router.delete("/jobs/{job_id}/nodes/{node_id}")
def delete_job_node(
    job_id: int,
    node_id: str,
    _: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return ingestion_service.delete_job_node(job_id, node_id, db)


@router.post("/jobs/{job_id}/review")
def review_nodes(
    job_id: int,
    body: NodeReviewRequest,
    user: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return ingestion_service.mark_nodes_reviewed(
        job_id, body.node_ids, body.approved, user["username"], db
    )


@router.post("/jobs/{job_id}/approve")
async def approve_job(
    job_id: int,
    user: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    job = await ingestion_service.approve_and_publish_job(job_id, user["username"], db)
    return _serialize_job(job)


@router.post("/jobs/{job_id}/cancel")
def cancel_job(
    job_id: int,
    _: dict = Depends(_require_officer),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    job = ingestion_service.cancel_job(job_id, db)
    return _serialize_job(job)
