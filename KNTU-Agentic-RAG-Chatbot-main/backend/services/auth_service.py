"""
Auth Service — thin facade over users_service.

Kept as a separate module to preserve the import path used by existing
routers. All persistence and mutation logic lives in users_service.
"""

from typing import List, Optional

from services import users_service


def authenticate(username: str, password: str) -> Optional[dict]:
    return users_service.authenticate(username, password)


def record_login(
    username: str,
    *,
    accept_terms: bool = False,
    remember_me: bool = False,
) -> Optional[dict]:
    return users_service.record_login(
        username, accept_terms=accept_terms, remember_me=remember_me
    )


def get_user_from_header(x_demo_user: Optional[str]) -> Optional[dict]:
    if not x_demo_user:
        return None
    return users_service.public_profile(x_demo_user)


def list_users() -> List[dict]:
    return users_service.list_profiles()
