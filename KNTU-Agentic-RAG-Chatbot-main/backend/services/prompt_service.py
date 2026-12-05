from __future__ import annotations

from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from models import FrequentPrompt
from schemas import (
    FrequentPromptCreate,
    FrequentPromptReorderItem,
    FrequentPromptUpdate,
)


def list_all(db: Session) -> List[FrequentPrompt]:
    """Admin view: return all frequent prompts ordered by display_order ascending."""
    stmt = select(FrequentPrompt).order_by(FrequentPrompt.display_order.asc(), FrequentPrompt.id.asc())
    return list(db.scalars(stmt).all())


def list_active(db: Session) -> List[FrequentPrompt]:
    """Student view: return only active frequent prompts ordered by display_order ascending."""
    stmt = (
        select(FrequentPrompt)
        .where(FrequentPrompt.is_active == True)
        .order_by(FrequentPrompt.display_order.asc(), FrequentPrompt.id.asc())
    )
    return list(db.scalars(stmt).all())


def get_by_id(db: Session, prompt_id: int) -> Optional[FrequentPrompt]:
    """Fetch a single prompt by ID."""
    return db.get(FrequentPrompt, prompt_id)


def create(db: Session, payload: FrequentPromptCreate) -> FrequentPrompt:
    """Create a new frequent prompt."""
    prompt = FrequentPrompt(
        prompt_text=payload.prompt_text.strip(),
        category=payload.category.strip() if payload.category else "عمومی",
        display_order=payload.display_order if payload.display_order is not None else 0,
        is_active=payload.is_active if payload.is_active is not None else True,
    )
    db.add(prompt)
    db.commit()
    db.refresh(prompt)
    return prompt


def update(db: Session, prompt_id: int, payload: FrequentPromptUpdate) -> Optional[FrequentPrompt]:
    """Update an existing frequent prompt."""
    prompt = get_by_id(db, prompt_id)
    if not prompt:
        return None

    if payload.prompt_text is not None:
        prompt.prompt_text = payload.prompt_text.strip()
    if payload.category is not None:
        prompt.category = payload.category.strip()
    if payload.display_order is not None:
        prompt.display_order = payload.display_order
    if payload.is_active is not None:
        prompt.is_active = payload.is_active

    db.commit()
    db.refresh(prompt)
    return prompt


def delete(db: Session, prompt_id: int) -> bool:
    """Delete a frequent prompt by ID."""
    prompt = get_by_id(db, prompt_id)
    if not prompt:
        return False
    db.delete(prompt)
    db.commit()
    return True


def reorder(db: Session, items: List[FrequentPromptReorderItem]) -> bool:
    """Update display order for a batch of prompts."""
    id_map = {item.id: item.display_order for item in items}
    prompts = db.scalars(select(FrequentPrompt).where(FrequentPrompt.id.in_(id_map.keys()))).all()
    for prompt in prompts:
        if prompt.id in id_map:
            prompt.display_order = id_map[prompt.id]
    db.commit()
    return True
