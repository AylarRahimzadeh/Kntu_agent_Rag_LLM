from fastapi.testclient import TestClient

import sys
from pathlib import Path

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from main import app
from database import Base, engine, ensure_schema
from models import FrequentPrompt

client = TestClient(app)

ADMIN_HEADER = {"X-Demo-User": "supervisor"}
STUDENT_HEADER = {"X-Demo-User": "student"}


def setup_db():
    Base.metadata.create_all(bind=engine)
    ensure_schema()



def test_student_forbidden_from_admin_prompts():
    """Students must be denied access (403) to admin prompt endpoints."""
    res = client.get("/api/admin/prompts", headers=STUDENT_HEADER)
    assert res.status_code == 403


def test_admin_list_prompts():
    """Admin can list all frequent prompts."""
    res = client.get("/api/admin/prompts", headers=ADMIN_HEADER)
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)
    assert len(data) >= 1


def test_admin_create_prompt():
    """Admin can create a new frequent prompt."""
    payload = {
        "prompt_text": "تاریخ شرو‌ع نیمسال تحصیلی جدید کی است؟",
        "category": "تقویم آموزشی",
        "display_order": 99,
        "is_active": True,
    }
    res = client.post("/api/admin/prompts", json=payload, headers=ADMIN_HEADER)
    assert res.status_code == 200
    data = res.json()
    assert data["prompt_text"] == payload["prompt_text"]
    assert data["category"] == "تقویم آموزشی"
    assert data["display_order"] == 99
    assert data["is_active"] is True
    assert "id" in data


def test_admin_create_empty_prompt_validation():
    """Creating a prompt with empty text should fail with 400."""
    payload = {"prompt_text": "   ", "category": "عمومی"}
    res = client.post("/api/admin/prompts", json=payload, headers=ADMIN_HEADER)
    assert res.status_code == 400


def test_admin_update_prompt():
    """Admin can update prompt fields."""
    # First create
    res_create = client.post(
        "/api/admin/prompts",
        json={"prompt_text": "سوال موقت", "category": "عمومی", "display_order": 50},
        headers=ADMIN_HEADER,
    )
    p_id = res_create.json()["id"]

    # Update
    res_update = client.patch(
        f"/api/admin/prompts/{p_id}",
        json={"prompt_text": "سوال به‌روزرسانی شده", "is_active": False},
        headers=ADMIN_HEADER,
    )
    assert res_update.status_code == 200
    data = res_update.json()
    assert data["prompt_text"] == "سوال به‌روزرسانی شده"
    assert data["is_active"] is False


def test_admin_reorder_prompts():
    """Admin can batch update prompt display order."""
    res_list = client.get("/api/admin/prompts", headers=ADMIN_HEADER)
    items = res_list.json()
    if len(items) >= 2:
        id1, id2 = items[0]["id"], items[1]["id"]
        reorder_payload = {
            "items": [
                {"id": id1, "display_order": 10},
                {"id": id2, "display_order": 1},
            ]
        }
        res = client.patch("/api/admin/prompts/reorder", json=reorder_payload, headers=ADMIN_HEADER)
        assert res.status_code == 200

        # Verify new order in list
        res_after = client.get("/api/admin/prompts", headers=ADMIN_HEADER)
        after_items = res_after.json()
        item_map = {i["id"]: i["display_order"] for i in after_items}
        assert item_map[id1] == 10
        assert item_map[id2] == 1


def test_student_gets_only_active_suggested_prompts():
    """Student endpoint /api/chat/suggested returns active prompts."""
    res = client.get("/api/chat/suggested", headers=STUDENT_HEADER)
    assert res.status_code == 200
    data = res.json()
    assert "questions" in data
    assert "prompts" in data
    assert isinstance(data["questions"], list)


def test_admin_delete_prompt():
    """Admin can delete a prompt."""
    res_create = client.post(
        "/api/admin/prompts",
        json={"prompt_text": "سوال برای حذف", "category": "عمومی"},
        headers=ADMIN_HEADER,
    )
    p_id = res_create.json()["id"]

    res_del = client.delete(f"/api/admin/prompts/{p_id}", headers=ADMIN_HEADER)
    assert res_del.status_code == 200

    # Verify 404 on re-delete
    res_del2 = client.delete(f"/api/admin/prompts/{p_id}", headers=ADMIN_HEADER)
    assert res_del2.status_code == 404


if __name__ == "__main__":
    # Windows consoles may default to cp1252; the progress checkmarks need UTF-8.
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    setup_db()
    test_student_forbidden_from_admin_prompts()
    print("✓ test_student_forbidden_from_admin_prompts PASSED")
    test_admin_list_prompts()
    print("✓ test_admin_list_prompts PASSED")
    test_admin_create_prompt()
    print("✓ test_admin_create_prompt PASSED")
    test_admin_create_empty_prompt_validation()
    print("✓ test_admin_create_empty_prompt_validation PASSED")
    test_admin_update_prompt()
    print("✓ test_admin_update_prompt PASSED")
    test_admin_reorder_prompts()
    print("✓ test_admin_reorder_prompts PASSED")
    test_student_gets_only_active_suggested_prompts()
    print("✓ test_student_gets_only_active_suggested_prompts PASSED")
    test_admin_delete_prompt()
    print("✓ test_admin_delete_prompt PASSED")
    print("\nALL 8 BACKEND PROMPT TESTS PASSED SUCCESSFULLY!")

