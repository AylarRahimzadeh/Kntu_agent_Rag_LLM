"""
Automated tests for Memory Architecture (Session Summaries, Student Facts, Saved Answers, Policy Injection).
"""

import sys
from pathlib import Path

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from main import app
from database import Base, engine, ensure_schema, SessionLocal
from services import memory_service, fact_extractor
from schemas import StudentFactCreate, SavedAnswerCreate

client = TestClient(app)
STUDENT_HEADER = {"X-Demo-User": "student"}


def setup_db():
    Base.metadata.create_all(bind=engine)
    ensure_schema()


def test_fact_extractor_regex():
    res1 = fact_extractor.extract_facts_regex("من ترم 5 ورودی ۱۴۰۲ هستم و ۲۴ واحد پاس کردم")
    assert res1.get("term") == "ترم 5"
    assert res1.get("entry_year") == "1402"
    assert res1.get("units_passed") == "24"

    res2 = fact_extractor.extract_facts_regex("متاسفانه این ترم مشروط شدم")
    assert res2.get("status") == "سابقه مشروطی دارد"
    print("✓ test_fact_extractor_regex PASSED")


def test_student_facts_crud():
    db = SessionLocal()
    # Insert fact
    fact_in = StudentFactCreate(key="term", value="ترم 3", source="declared")
    saved = memory_service.upsert_student_fact(db, "student_test_user", fact_in)
    assert saved.key == "term"
    assert saved.value == "ترم 3"

    # Admin fact protection
    admin_fact = StudentFactCreate(key="faculty", value="مهندسی برق", source="admin")
    saved_admin = memory_service.upsert_student_fact(db, "student_test_user", admin_fact)

    # Attempt overwrite by declared source -> should NOT overwrite
    declared_overwrite = StudentFactCreate(key="faculty", value="کامپیوتر", source="declared")
    res_overwrite = memory_service.upsert_student_fact(db, "student_test_user", declared_overwrite)
    assert res_overwrite.value == "مهندسی برق"

    # Delete non-admin fact
    deleted = memory_service.delete_student_fact(db, "student_test_user", saved.id)
    assert deleted is True

    # Delete admin fact -> should fail
    deleted_admin = memory_service.delete_student_fact(db, "student_test_user", saved_admin.id)
    assert deleted_admin is False

    db.close()
    print("✓ test_student_facts_crud PASSED")


def test_memory_api_endpoints():
    # Test GET /auth/facts
    res_get = client.get("/api/auth/facts", headers=STUDENT_HEADER)
    assert res_get.status_code == 200

    # Test POST /auth/facts
    res_post = client.post(
        "/api/auth/facts",
        json={"key": "major", "value": "مهندسی کامپیوتر", "source": "declared"},
        headers=STUDENT_HEADER,
    )
    assert res_post.status_code == 200
    fact_id = res_post.json()["id"]

    # Test DELETE /auth/facts/{id}
    res_del = client.delete(f"/api/auth/facts/{fact_id}", headers=STUDENT_HEADER)
    assert res_del.status_code == 200

    print("✓ test_memory_api_endpoints PASSED")


def test_saved_answers_crud():
    # Save answer via API
    res_save = client.post(
        "/api/auth/saved-answers",
        json={"question": "حداقل واحد؟", "answer": "۱۲ واحد در هر ترم"},
        headers=STUDENT_HEADER,
    )
    assert res_save.status_code == 200
    answer_id = res_save.json()["id"]

    # Get saved answers
    res_list = client.get("/api/auth/saved-answers", headers=STUDENT_HEADER)
    assert res_list.status_code == 200
    assert any(a["id"] == answer_id for a in res_list.json())

    # Delete saved answer
    res_del = client.delete(f"/api/auth/saved-answers/{answer_id}", headers=STUDENT_HEADER)
    assert res_del.status_code == 200

    print("✓ test_saved_answers_crud PASSED")


if __name__ == "__main__":
    setup_db()
    test_fact_extractor_regex()
    test_student_facts_crud()
    test_memory_api_endpoints()
    test_saved_answers_crud()
    print("\nALL MEMORY ARCHITECTURE TESTS PASSED SUCCESSFULLY!")
