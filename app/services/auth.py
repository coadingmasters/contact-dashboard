from __future__ import annotations

from fastapi import HTTPException, Request, status
from sqlalchemy.exc import IntegrityError

from core.auth import is_auth_enabled, session_payload
from repositories.auth import authenticate_user, create_user, fetch_user_by_email, fetch_user_by_id, update_last_login


def current_dashboard_user(request: Request) -> dict[str, object] | None:
    if not is_auth_enabled():
        return {"id": 0, "email": "public"}
    session_user = request.session.get("dashboard_user")
    if not isinstance(session_user, dict):
        return None
    user_id = session_user.get("user_id")
    if not user_id:
        return None
    user = fetch_user_by_id(int(user_id))
    if not user or not bool(user.get("is_active")):
        request.session.pop("dashboard_user", None)
        return None
    return user


def require_dashboard_user(request: Request) -> dict[str, object]:
    user = current_dashboard_user(request)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user


def sign_in(request: Request, email: str, password: str) -> dict[str, object] | None:
    user = authenticate_user(email, password)
    if not user:
        return None
    request.session["dashboard_user"] = session_payload(int(user["id"]), str(user["email"]))
    update_last_login(int(user["id"]))
    return user


def sign_up(request: Request, email: str, password: str) -> tuple[dict[str, object] | None, str]:
    normalized_email = str(email or "").strip().lower()
    if "@" not in normalized_email or "." not in normalized_email.rsplit("@", 1)[-1]:
        return None, "Enter a valid email address."
    if len(password or "") < 8:
        return None, "Password must be at least 8 characters."
    if fetch_user_by_email(normalized_email):
        return None, "An account with that email already exists."
    try:
        user = create_user(normalized_email, password)
    except IntegrityError:
        return None, "An account with that email already exists."
    request.session["dashboard_user"] = session_payload(int(user["id"]), str(user["email"]))
    update_last_login(int(user["id"]))
    return user, ""


def sign_out(request: Request) -> None:
    request.session.pop("dashboard_user", None)
