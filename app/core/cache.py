from __future__ import annotations

from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Any, Optional


class TTLCache:
    def __init__(self, default_ttl_seconds: int) -> None:
        self.default_ttl_seconds = max(1, default_ttl_seconds)
        self._lock = RLock()
        self._items: dict[str, tuple[datetime, Any]] = {}

    def get(self, key: str) -> Optional[Any]:
        now = datetime.now(timezone.utc)
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at <= now:
                self._items.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> Any:
        ttl = max(1, ttl_seconds or self.default_ttl_seconds)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)
        with self._lock:
            self._items[key] = (expires_at, value)
        return value

    def delete(self, key: str) -> None:
        with self._lock:
            self._items.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

