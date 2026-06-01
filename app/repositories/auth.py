from __future__ import annotations

from sqlalchemy import text

from core.auth import hash_password, verify_password
from core.config import settings
from core.db import begin_transaction, fetch_one


def ensure_auth_tables() -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS dashboard_users (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
            email VARCHAR(191) NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            is_active TINYINT(1) NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_login_at DATETIME NULL,
            UNIQUE KEY uniq_dashboard_users_email (email)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    ]
    with begin_transaction() as connection:
        for statement in statements:
            connection.execute(text(statement))


def ensure_initial_admin() -> None:
    if not settings.auth_enabled or not settings.admin_email or not settings.admin_password:
        return
    existing = fetch_user_by_email(settings.admin_email)
    if existing:
        return
    sql = """
    INSERT INTO dashboard_users (email, password_hash, is_active)
    VALUES (:email, :password_hash, 1)
    """
    with begin_transaction() as connection:
        connection.execute(
            text(sql),
            {
                "email": settings.admin_email,
                "password_hash": hash_password(settings.admin_password),
            },
        )


def fetch_user_by_email(email: str) -> dict[str, object] | None:
    normalized = str(email or "").strip().lower()
    if not normalized:
        return None
    sql = """
    SELECT id, email, password_hash, is_active, created_at, last_login_at
    FROM dashboard_users
    WHERE email = :email
    LIMIT 1
    """
    return fetch_one(sql, {"email": normalized})


def fetch_user_by_id(user_id: int) -> dict[str, object] | None:
    sql = """
    SELECT id, email, password_hash, is_active, created_at, last_login_at
    FROM dashboard_users
    WHERE id = :user_id
    LIMIT 1
    """
    return fetch_one(sql, {"user_id": int(user_id)})


def create_user(email: str, password: str) -> dict[str, object]:
    normalized = str(email or "").strip().lower()
    sql = """
    INSERT INTO dashboard_users (email, password_hash, is_active)
    VALUES (:email, :password_hash, 1)
    """
    with begin_transaction() as connection:
        result = connection.execute(
            text(sql),
            {
                "email": normalized,
                "password_hash": hash_password(password),
            },
        )
        user_id = int(result.lastrowid)
    user = fetch_user_by_id(user_id)
    if not user:
        raise RuntimeError("Created user could not be loaded.")
    return user


def authenticate_user(email: str, password: str) -> dict[str, object] | None:
    user = fetch_user_by_email(email)
    if not user or not bool(user.get("is_active")):
        return None
    if not verify_password(password, str(user.get("password_hash") or "")):
        return None
    return user


def update_last_login(user_id: int) -> None:
    sql = """
    UPDATE dashboard_users
    SET last_login_at = UTC_TIMESTAMP()
    WHERE id = :user_id
    """
    with begin_transaction() as connection:
        connection.execute(text(sql), {"user_id": int(user_id)})
