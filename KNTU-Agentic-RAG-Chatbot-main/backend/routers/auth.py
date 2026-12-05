from fastapi import APIRouter, Depends, Header, HTTPException
from typing import List, Optional
from sqlalchemy.orm import Session

from database import get_db
from schemas import (
    LoginRequest,
    PasswordChange,
    SavedAnswerCreate,
    SavedAnswerOut,
    SelfProfileUpdate,
    StudentFactCreate,
    StudentFactOut,
    UserOut,
)
from services import auth_service, memory_service, users_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _require_user(x_demo_user: Optional[str]) -> dict:
    user = auth_service.get_user_from_header(x_demo_user)
    if not user:
        raise HTTPException(status_code=401, detail="احراز هویت نشده")
    return user


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest):
    # Server-side enforcement: a client that skips the UI checkbox cannot log
    # in by calling the endpoint directly.
    if not body.accept_terms:
        raise HTTPException(
            status_code=400,
            detail="برای ورود، پذیرش شرایط استفاده الزامی است",
        )
    user = auth_service.authenticate(body.username, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور اشتباه است")
    user = auth_service.record_login(
        body.username,
        accept_terms=body.accept_terms,
        remember_me=body.remember_me,
    ) or user
    return UserOut(token="demo-token", **user)


@router.post("/logout")
def logout():
    return {"message": "خروج موفق"}


@router.get("/me", response_model=UserOut)
def me(x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User")):
    user = _require_user(x_demo_user)
    return UserOut(token="demo-token", **user)


@router.patch("/me", response_model=UserOut)
def update_me(
    body: SelfProfileUpdate,
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
):
    """Self-service profile update.

    - Students & faculty admins: can only change `name`. Academic / administrative
      fields are owned by the admin team so they stay consistent with the
      university's records.
    - Super admins: can also edit their own email, id_code, faculty — they're
      the top of the org chart, so nobody else "owns" their record.
    """
    user = _require_user(x_demo_user)
    is_super = user["role"] == "admin" and user.get("admin_level") == "super"

    patch: dict = {}
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="نام نمی‌تواند خالی باشد")
        patch["name"] = name

    if is_super:
        if body.email is not None:
            patch["email"] = body.email.strip() or None
        if body.id_code is not None:
            patch["id_code"] = body.id_code.strip() or None
        if body.faculty is not None:
            patch["faculty"] = body.faculty.strip() or None

    if not patch:
        return UserOut(token="demo-token", **user)

    updated = users_service.update_profile(user["username"], **patch)
    if not updated:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    return UserOut(token="demo-token", **updated)


@router.post("/change-password")
def change_password(
    body: PasswordChange,
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
):
    user = _require_user(x_demo_user)
    err = users_service.change_password(
        user["username"], body.current_password, body.new_password
    )
    if err:
        raise HTTPException(status_code=400, detail=err)
    return {"message": "گذرواژه با موفقیت تغییر کرد"}


# ---------- Memory Endpoints ----------


@router.get("/facts", response_model=List[StudentFactOut])
def list_student_facts(
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
    db: Session = Depends(get_db),
):
    user = _require_user(x_demo_user)
    return memory_service.get_student_facts(db, user["username"])


@router.post("/facts", response_model=StudentFactOut)
def add_student_fact(
    body: StudentFactCreate,
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
    db: Session = Depends(get_db),
):
    user = _require_user(x_demo_user)
    return memory_service.upsert_student_fact(db, user["username"], body)


@router.delete("/facts/{fact_id}")
def delete_student_fact(
    fact_id: int,
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
    db: Session = Depends(get_db),
):
    user = _require_user(x_demo_user)
    success = memory_service.delete_student_fact(db, user["username"], fact_id)
    if not success:
        raise HTTPException(status_code=400, detail="امکان حذف این مورد وجود ندارد")
    return {"message": "مورد با موفقیت حذف شد"}


@router.delete("/facts")
def clear_all_facts(
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
    db: Session = Depends(get_db),
):
    user = _require_user(x_demo_user)
    count = memory_service.clear_all_student_facts(db, user["username"])
    return {"message": f"{count} مورد از حافظه پاک شد"}


@router.get("/saved-answers", response_model=List[SavedAnswerOut])
def list_saved_answers(
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
    db: Session = Depends(get_db),
):
    user = _require_user(x_demo_user)
    return memory_service.get_saved_answers(db, user["username"])


@router.post("/saved-answers", response_model=SavedAnswerOut)
def save_answer(
    body: SavedAnswerCreate,
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
    db: Session = Depends(get_db),
):
    user = _require_user(x_demo_user)
    return memory_service.save_answer(db, user["username"], body)


@router.delete("/saved-answers/{answer_id}")
def delete_saved_answer(
    answer_id: int,
    x_demo_user: Optional[str] = Header(default=None, alias="X-Demo-User"),
    db: Session = Depends(get_db),
):
    user = _require_user(x_demo_user)
    success = memory_service.delete_saved_answer(db, user["username"], answer_id)
    if not success:
        raise HTTPException(status_code=404, detail="مورد یافت نشد")
    return {"message": "پاسخ از لیست نشان‌شده‌ها حذف شد"}

