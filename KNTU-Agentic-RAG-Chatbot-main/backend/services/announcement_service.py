from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_, select

from models import Announcement
from schemas import AnnouncementCreate, AnnouncementUpdate


def list_active(db: Session, now: Optional[datetime] = None) -> List[Announcement]:
    """Public view: announcements that are active *now*.

    Phase 2.5 adds a publication window and an archive flag. A row is public
    when it is active, not archived, and the current time is inside
    [starts_at, ends_at] (both bounds optional). Legacy rows have NULL bounds
    and are therefore always inside the window.
    """
    moment = now or datetime.now(timezone.utc)
    stmt = (
        select(Announcement)
        .where(
            Announcement.is_active == True,
            Announcement.is_archived == False,
            or_(Announcement.starts_at.is_(None), Announcement.starts_at <= moment),
            or_(Announcement.ends_at.is_(None), Announcement.ends_at >= moment),
        )
        .order_by(Announcement.display_order.asc(), Announcement.updated_at.desc())
    )
    return list(db.scalars(stmt).all())


def list_all(db: Session) -> List[Announcement]:
    """Admin view: return all announcements ordered by display_order asc and id desc."""
    stmt = select(Announcement).order_by(Announcement.display_order.asc(), Announcement.id.desc())
    return list(db.scalars(stmt).all())


def get_by_id(db: Session, announcement_id: int) -> Optional[Announcement]:
    """Fetch a single announcement by ID."""
    return db.get(Announcement, announcement_id)


def create(db: Session, payload: AnnouncementCreate) -> Announcement:
    """Create a new announcement."""
    announcement = Announcement(
        title=payload.title.strip(),
        content=payload.content.strip(),
        badge_text=payload.badge_text.strip() if payload.badge_text else "اطلاعیه",
        priority=payload.priority or "medium",
        display_order=payload.display_order if payload.display_order is not None else 0,
        is_active=payload.is_active if payload.is_active is not None else True,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        audience=payload.audience or "all",
        is_archived=payload.is_archived or False,
    )
    db.add(announcement)
    db.commit()
    db.refresh(announcement)
    return announcement


def update(db: Session, announcement_id: int, payload: AnnouncementUpdate) -> Optional[Announcement]:
    """Update an existing announcement."""
    announcement = get_by_id(db, announcement_id)
    if not announcement:
        return None

    fields_set = payload.model_fields_set

    if payload.title is not None:
        announcement.title = payload.title.strip()
    if payload.content is not None:
        announcement.content = payload.content.strip()
    if payload.badge_text is not None:
        announcement.badge_text = payload.badge_text.strip()
    if payload.priority is not None:
        announcement.priority = payload.priority
    if payload.display_order is not None:
        announcement.display_order = payload.display_order
    if payload.is_active is not None:
        announcement.is_active = payload.is_active
    if payload.audience is not None:
        announcement.audience = payload.audience
    if payload.is_archived is not None:
        announcement.is_archived = payload.is_archived

    # Nullable window fields must be clearable: an explicit `null` in the PATCH
    # body removes the bound, while an absent key leaves it untouched.
    if "starts_at" in fields_set:
        announcement.starts_at = payload.starts_at
    if "ends_at" in fields_set:
        announcement.ends_at = payload.ends_at

    db.commit()
    db.refresh(announcement)
    return announcement


def delete(db: Session, announcement_id: int) -> bool:
    """Delete an announcement by ID."""
    announcement = get_by_id(db, announcement_id)
    if not announcement:
        return False
    db.delete(announcement)
    db.commit()
    return True
