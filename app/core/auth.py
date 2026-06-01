from __future__ import annotations

import base64
import hashlib
import hmac
import os
from typing import Any

from core.config import settings


def hash_password(password: str, salt: bytes | None = None) -> str:
    effective_salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), effective_salt, 200_000)
    return f"pbkdf2_sha256${base64.b64encode(effective_salt).decode('utf-8')}${base64.b64encode(digest).decode('utf-8')}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, salt_b64, digest_b64 = stored_hash.split("$", 2)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64.encode("utf-8"))
        expected = hash_password(password, salt=salt)
        return hmac.compare_digest(expected, stored_hash)
    except Exception:
        return False


def session_payload(user_id: int, email: str) -> dict[str, Any]:
    return {"user_id": int(user_id), "email": str(email).strip().lower()}


def is_auth_enabled() -> bool:
    return settings.auth_enabled
