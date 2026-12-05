"""
Users Service — persistent (JSON-backed) user store.

Seeded from `config.DEMO_USERS` on first run. After that, every mutation
(password change, profile edit, new account, deactivate) is written back to
`users_state.json`, so the demo can survive a server restart.

In Phase 2 this is the seam to replace with a real users table + hashed
passwords. The function signatures here intentionally mirror what a real
implementation would expose.
"""

from __future__ import annotations

import copy
import json
import threading
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from config import DEMO_USERS, USERS_FILE

_lock = threading.Lock()


def _load_disk() -> Dict[str, dict]:
    if USERS_FILE.exists():
        try:
            with USERS_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    # First run — seed from the defaults declared in config.py.
    return copy.deepcopy(DEMO_USERS)


def _save_disk(data: Dict[str, dict]) -> None:
    USERS_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


# In-memory cache (single source of truth at runtime).
_STATE: Dict[str, dict] = _load_disk()


def _persist() -> None:
    _save_disk(_STATE)


def all_users() -> Dict[str, dict]:
    return _STATE


def get(username: str) -> Optional[dict]:
    return _STATE.get(username)


def public_profile(username: str) -> Optional[dict]:
    u = _STATE.get(username)
    if not u:
        return None
    return {
        "username": username,
        "role": u["role"],
        "name": u["name"],
        "email": u.get("email"),
        "id_code": u.get("id_code"),
        "faculty": u.get("faculty"),
        "active": u.get("active", True),
        "joined": u.get("joined"),
        "admin_level": u.get("admin_level") if u["role"] == "admin" else None,
        "last_login_at": u.get("last_login_at"),
        "terms_accepted_at": u.get("terms_accepted_at"),
        "remember_until": u.get("remember_until"),
    }


def list_profiles() -> List[dict]:
    return [public_profile(u) for u in _STATE.keys()]


def authenticate(username: str, password: str) -> Optional[dict]:
    u = _STATE.get(username)
    if u and u["password"] == password and u.get("active", True):
        return public_profile(username)
    return None


def record_login(
    username: str,
    *,
    accept_terms: bool = False,
    remember_me: bool = False,
) -> Optional[dict]:
    """Persist the terms acceptance and the remember-me window for a login.

    This is intentionally small: the demo auth uses a client-side header, so a
    full token/session table is not part of this phase. Recording the accepted
    timestamp and the 30-day reminder window here gives the UI a backend source
    of truth that can be replaced by real sessions later.
    """
    with _lock:
        u = _STATE.get(username)
        if not u:
            return None
        now = datetime.now(timezone.utc).replace(microsecond=0)
        u["last_login_at"] = now.isoformat()
        if accept_terms:
            u["terms_accepted_at"] = now.isoformat()
        u["remember_me"] = bool(remember_me)
        u["remember_until"] = (
            (now + timedelta(days=30)).isoformat() if remember_me else None
        )
        _persist()
        return public_profile(username)


# ---------------------------------------------------------------------------
# Mutations — all take the lock so concurrent FastAPI requests don't tear the
# in-memory dict.
# ---------------------------------------------------------------------------

def update_profile(username: str, *, name: Optional[str] = None,
                   email: Optional[str] = None, id_code: Optional[str] = None,
                   faculty: Optional[str] = None, active: Optional[bool] = None,
                   admin_level: Optional[str] = None) -> Optional[dict]:
    with _lock:
        u = _STATE.get(username)
        if not u:
            return None
        if name is not None:
            u["name"] = name
        if email is not None:
            u["email"] = email
        if id_code is not None:
            u["id_code"] = id_code
        if faculty is not None:
            u["faculty"] = faculty
        if active is not None:
            u["active"] = bool(active)
        if admin_level is not None and u["role"] == "admin":
            u["admin_level"] = admin_level
        _persist()
        return public_profile(username)


def change_password(username: str, current: str, new: str) -> Optional[str]:
    """Returns None on success, or an error message string."""
    if len(new) < 4:
        return "گذرواژه جدید باید حداقل ۴ کاراکتر باشد"
    with _lock:
        u = _STATE.get(username)
        if not u:
            return "کاربر یافت نشد"
        if u["password"] != current:
            return "گذرواژه فعلی نادرست است"
        u["password"] = new
        _persist()
        return None


def reset_password(username: str, new: str) -> Optional[str]:
    """Admin-side password reset (no current-password check)."""
    if len(new) < 4:
        return "گذرواژه جدید باید حداقل ۴ کاراکتر باشد"
    with _lock:
        u = _STATE.get(username)
        if not u:
            return "کاربر یافت نشد"
        u["password"] = new
        _persist()
        return None


def create_user(username: str, payload: dict) -> Optional[str]:
    with _lock:
        if username in _STATE:
            return "نام کاربری از قبل وجود دارد"
        if not payload.get("password") or len(payload["password"]) < 4:
            return "گذرواژه باید حداقل ۴ کاراکتر باشد"
        role = payload.get("role")
        if role not in ("student", "admin"):
            return "نقش نامعتبر است"
        rec = {
            "password": payload["password"],
            "role": role,
            "name": payload.get("name") or username,
            "email": payload.get("email"),
            "id_code": payload.get("id_code"),
            "faculty": payload.get("faculty"),
            "active": payload.get("active", True),
            "joined": payload.get("joined"),
        }
        if role == "admin":
            rec["admin_level"] = payload.get("admin_level", "faculty")
        _STATE[username] = rec
        _persist()
        return None


def delete_user(username: str) -> Optional[str]:
    with _lock:
        if username not in _STATE:
            return "کاربر یافت نشد"
        del _STATE[username]
        _persist()
        return None
