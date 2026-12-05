"""Auto-capture of student facts from chat messages (post-turn memory).

Covers the conservative extractor and the write-policy:

  * a question about the regulations is NOT a self-description → not stored;
  * a first-person statement ("من ترم ۵ هستم") IS stored;
  * values are cleaned ("رشته من مهندسی برق است" → "مهندسی برق");
  * precedence admin > declared > inferred is enforced;
  * repeating the same statement is idempotent;
  * a changed inferred value refreshes the stored one.

Run standalone (no pytest needed):

    python tests/test_memory_autocapture.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import SessionLocal, ensure_schema  # noqa: E402
from models import StudentFact  # noqa: E402
from routers.chat import _capture_inferred_memory  # noqa: E402
from schemas import StudentFactCreate  # noqa: E402
from services import fact_extractor, memory_service  # noqa: E402

_TEST_USER = "__test_autocapture__"


def _cleanup(db):
    db.query(StudentFact).filter(StudentFact.username == _TEST_USER).delete()
    db.commit()


def _facts(db):
    return {
        f.key: (f.value, f.source)
        for f in memory_service.get_student_facts(db, _TEST_USER)
    }


# ---------------------------------------------------------------------------
# Extractor gate
# ---------------------------------------------------------------------------

def test_question_about_rules_is_not_captured():
    assert fact_extractor.extract_facts_for_memory(
        "شرایط ثبت‌نام در ترم ۵ چیست؟"
    ) == {}
    assert fact_extractor.extract_facts_for_memory("آیا با ۲۴ واحد پاس‌شده مشروط می‌شوم؟") == {}


def test_first_person_statement_is_captured():
    facts = fact_extractor.extract_facts_for_memory(
        "من ترم ۵ ورودی ۱۴۰۱ هستم و ۲۴ واحد پاس کردم"
    )
    assert facts.get("term") == "ترم 5"
    assert facts.get("entry_year") == "1401"
    assert facts.get("units_passed") == "24"


def test_major_is_cleaned_of_conversational_scaffolding():
    facts = fact_extractor.extract_facts_for_memory("رشته من مهندسی برق است")
    assert facts.get("major") == "مهندسی برق"
    facts2 = fact_extractor.extract_facts_for_memory("من دانشجوی رشته مهندسی کامپیوتر هستم")
    assert facts2.get("major") == "مهندسی کامپیوتر"


# ---------------------------------------------------------------------------
# Write policy
# ---------------------------------------------------------------------------

def test_inferred_fill_and_precedence():
    db = SessionLocal()
    ensure_schema()
    _cleanup(db)
    try:
        saved = memory_service.save_inferred_facts(db, _TEST_USER, {"term": "ترم 5"})
        assert [s.source for s in saved] == ["inferred"]
        assert _facts(db)["term"] == ("ترم 5", "inferred")

        # declared wins over inferred
        memory_service.upsert_student_fact(
            db, _TEST_USER, StudentFactCreate(key="term", value="ترم 6", source="declared")
        )
        memory_service.save_inferred_facts(db, _TEST_USER, {"term": "ترم 7"})
        assert _facts(db)["term"] == ("ترم 6", "declared")

        # admin wins over everything
        memory_service.upsert_student_fact(
            db, _TEST_USER, StudentFactCreate(key="entry_year", value="1400", source="admin")
        )
        memory_service.save_inferred_facts(db, _TEST_USER, {"entry_year": "1402"})
        assert _facts(db)["entry_year"] == ("1400", "admin")
    finally:
        _cleanup(db)
        db.close()


def test_inferred_updates_its_own_value():
    db = SessionLocal()
    _cleanup(db)
    try:
        memory_service.save_inferred_facts(db, _TEST_USER, {"term": "ترم 3"})
        memory_service.save_inferred_facts(db, _TEST_USER, {"term": "ترم 4"})
        assert _facts(db)["term"] == ("ترم 4", "inferred")
    finally:
        _cleanup(db)
        db.close()


def test_unknown_keys_and_empty_values_are_ignored():
    db = SessionLocal()
    _cleanup(db)
    try:
        memory_service.save_inferred_facts(
            db, _TEST_USER, {"favorite_color": "آبی", "term": "", "entry_year": "1401"}
        )
        facts = _facts(db)
        assert "favorite_color" not in facts
        assert facts["entry_year"] == ("1401", "inferred")
    finally:
        _cleanup(db)
        db.close()


# ---------------------------------------------------------------------------
# Router hook
# ---------------------------------------------------------------------------

def test_router_hook_captures_and_is_idempotent():
    db = SessionLocal()
    _cleanup(db)
    try:
        _capture_inferred_memory(db, _TEST_USER, "من ترم ۵ هستم")
        _capture_inferred_memory(db, _TEST_USER, "من ترم ۵ هستم")
        rows = memory_service.get_student_facts(db, _TEST_USER)
        assert len(rows) == 1
        assert rows[0].key == "term"
        assert rows[0].value == "ترم 5"
        assert rows[0].source == "inferred"

        # a rule question never writes anything
        _capture_inferred_memory(db, _TEST_USER, "ترم ۵ چند واحد دارد؟")
        assert len(memory_service.get_student_facts(db, _TEST_USER)) == 1
    finally:
        _cleanup(db)
        db.close()


def main() -> int:
    import traceback

    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in tests:
        try:
            fn()
            passed += 1
        except Exception:
            failed += 1
            print(f"FAIL {fn.__name__}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {len(tests)} total")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
