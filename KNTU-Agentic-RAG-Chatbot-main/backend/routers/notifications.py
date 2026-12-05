"""Role-aware notification feed (roadmap 4.3).

Read-only and derived from existing data — no notification table, no migration.
Read/unread state is intentionally kept in the browser.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from schemas import NotificationListOut
from services import auth_service, notification_service

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _require_user(
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
) -> dict:
    user = auth_service.get_user_from_header(x_demo_user)
    if not user:
        raise HTTPException(status_code=401, detail="برای مشاهدهٔ اعلان‌ها وارد شوید")
    return user


@router.get("", response_model=NotificationListOut)
def list_notifications(
    limit: int = Query(default=12, ge=1, le=20),
    days: int = Query(default=7, ge=1, le=30),
    user: dict = Depends(_require_user),
    db: Session = Depends(get_db),
):
    """Newest-first real notifications for the current role."""
    return notification_service.get_notifications(db, user, limit=limit, days=days)
