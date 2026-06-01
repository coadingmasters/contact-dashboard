from __future__ import annotations

import base64
import json
from typing import Optional


def encode_cursor(sort_score: int, contact_id: int) -> str:
    payload = {"sort_score": int(sort_score), "contact_id": int(contact_id)}
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")


def decode_cursor(token: Optional[str]) -> Optional[dict[str, int]]:
    if not token:
        return None
    try:
        padded = token + "=" * (-len(token) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8")
        payload = json.loads(raw)
        return {
            "sort_score": int(payload["sort_score"]),
            "contact_id": int(payload["contact_id"]),
        }
    except Exception:
        return None

