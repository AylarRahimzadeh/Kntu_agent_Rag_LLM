"""
Memory Service — Manage Session Summaries, Student Facts, and Saved Answers.
"""

from __future__ import annotations

from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select, delete

from models import ChatSession, SavedAnswer, StudentFact
from schemas import SavedAnswerCreate, StudentFactCreate
from services.fact_extractor import MEMORY_KEYS


# ---------- Session Summary & Active Topic ----------


def update_session_summary_and_topic(
    db: Session, session_id: int, summary: Optional[str] = None, active_topic: Optional[str] = None
) -> Optional[ChatSession]:
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        return None
    if summary is not None:
        session.summary = summary
    if active_topic is not None:
        session.active_topic = active_topic
    db.commit()
    db.refresh(session)
    return session


def get_session_memory_context(db: Session, session_id: int) -> dict:
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        return {"summary": None, "active_topic": None}
    return {"summary": session.summary, "active_topic": session.active_topic}


def clear_session_memory(db: Session, session_id: int) -> bool:
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        return False
    session.summary = None
    session.active_topic = None
    db.commit()
    return True


# ---------- Student Facts ----------


def get_student_facts(db: Session, username: str) -> List[StudentFact]:
    return (
        db.query(StudentFact)
        .filter(StudentFact.username == username)
        .order_by(StudentFact.updated_at.desc())
        .all()
    )


def upsert_student_fact(db: Session, username: str, fact_in: StudentFactCreate) -> StudentFact:
    existing = (
        db.query(StudentFact)
        .filter(StudentFact.username == username, StudentFact.key == fact_in.key)
        .first()
    )
    if existing:
        # Respect source hierarchy: "admin" source cannot be overwritten by "declared" or "inferred"
        if existing.source == "admin" and fact_in.source != "admin":
            return existing

        existing.value = fact_in.value
        existing.source = fact_in.source or existing.source
        if fact_in.expires_term:
            existing.expires_term = fact_in.expires_term
        db.commit()
        db.refresh(existing)
        return existing
    else:
        new_fact = StudentFact(
            username=username,
            key=fact_in.key,
            value=fact_in.value,
            source=fact_in.source or "declared",
            expires_term=fact_in.expires_term,
        )
        db.add(new_fact)
        db.commit()
        db.refresh(new_fact)
        return new_fact


def save_inferred_facts(
    db: Session, username: str, facts: Optional[dict]
) -> List[StudentFact]:
    """Persist auto-extracted ("inferred") facts without clobbering better data.

    Precedence (per the memory spec): ``admin`` > ``declared`` > ``inferred``.
    Therefore an inferred value never overwrites an admin or user-declared
    fact; it only fills a missing key or refreshes a previous *inferred* value
    when the student's statement changed.  Returns the created/updated rows.

    Transaction ownership: this function only ``add``/``flush``es. The caller
    owns commit/rollback (Phase 1 contract) so a memory write can share — or be
    isolated from — the chat transaction deliberately, never implicitly.
    """
    if not facts:
        return []

    saved: List[StudentFact] = []
    for key, raw_value in facts.items():
        fact_key = (key or "").strip()
        fact_value = (raw_value or "").strip()
        if not fact_key or not fact_value:
            continue
        if fact_key not in MEMORY_KEYS:
            continue  # auto-capture is restricted to the known fact keys

        existing = (
            db.query(StudentFact)
            .filter(StudentFact.username == username, StudentFact.key == fact_key)
            .first()
        )
        if existing:
            if existing.source in ("admin", "declared"):
                continue  # manual / institutional data wins
            if (existing.value or "").strip() == fact_value:
                continue  # nothing new to store
            existing.value = fact_value
            existing.source = "inferred"
            saved.append(existing)
        else:
            row = StudentFact(
                username=username,
                key=fact_key,
                value=fact_value,
                source="inferred",
            )
            db.add(row)
            saved.append(row)

    if saved:
        db.flush()
    return saved


def delete_student_fact(db: Session, username: str, fact_id: int) -> bool:
    fact = (
        db.query(StudentFact)
        .filter(StudentFact.id == fact_id, StudentFact.username == username)
        .first()
    )
    if not fact:
        return False
    # Admin-owned facts cannot be deleted by student UI call
    if fact.source == "admin":
        return False
    db.delete(fact)
    db.commit()
    return True


def clear_all_student_facts(db: Session, username: str) -> int:
    """Clear all non-admin facts for a given student."""
    stmt = (
        delete(StudentFact)
        .where(StudentFact.username == username)
        .where(StudentFact.source != "admin")
    )
    res = db.execute(stmt)
    db.commit()
    return res.rowcount


# ---------- Saved Answers (Bookmarks) ----------


def get_saved_answers(db: Session, username: str) -> List[SavedAnswer]:
    return (
        db.query(SavedAnswer)
        .filter(SavedAnswer.username == username)
        .order_by(SavedAnswer.created_at.desc())
        .all()
    )


def save_answer(db: Session, username: str, answer_in: SavedAnswerCreate) -> SavedAnswer:
    saved = SavedAnswer(
        username=username,
        question=answer_in.question,
        answer=answer_in.answer,
        sources=answer_in.sources,
        doc_version=answer_in.doc_version,
    )
    db.add(saved)
    db.commit()
    db.refresh(saved)
    return saved


def delete_saved_answer(db: Session, username: str, answer_id: int) -> bool:
    item = (
        db.query(SavedAnswer)
        .filter(SavedAnswer.id == answer_id, SavedAnswer.username == username)
        .first()
    )
    if not item:
        return False
    db.delete(item)
    db.commit()
    return True
