# -*- coding: utf-8 -*-
"""Authenticated download endpoint for university forms sent/offered in chat.

Access is limited to forms present in the sidecar registry (not every dataset
document) and to authenticated users (students and admins alike).  The file
resolution itself reuses ``dataset_service.file_path`` so the path-traversal
and Windows-lock guards stay in one place.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse

from services import auth_service, dataset_service, forms_service

router = APIRouter(prefix="/forms", tags=["forms"])


def _require_auth(x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User")):
    user = auth_service.get_user_from_header(x_demo_user)
    if not user or user.get("active") is False:
        raise HTTPException(status_code=401, detail="احراز هویت نشده")
    return user


@router.get("/{doc_id}/file")
def download_form_file(doc_id: str, _: dict = Depends(_require_auth)):
    """Stream the original form file (DOC/DOCX/PDF) with its Persian title."""
    form = forms_service.get_form(doc_id)
    if not form:
        raise HTTPException(status_code=404, detail="فرم یافت نشد")
    try:
        path, media_type = dataset_service.file_path(doc_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="سند یافت نشد") from None
    except FileNotFoundError:
        raise HTTPException(
            status_code=404, detail="فایل فرم در دسترس نیست"
        ) from None
    except PermissionError as exc:
        raise HTTPException(
            status_code=403, detail="مسیر فایل خارج از پایگاه داده است"
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=409, detail=f"فایل فرم موقتاً قفل است: {exc}"
        ) from exc
    return FileResponse(
        path,
        media_type=form.get("mime_type") or media_type,
        filename=forms_service.download_filename(form),
        headers={"Cache-Control": "private, max-age=300"},
    )
