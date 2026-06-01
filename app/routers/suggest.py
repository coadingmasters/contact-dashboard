from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from core.cache import TTLCache
from core.config import settings
from repositories.suggest import fetch_cities_for_state, fetch_suggestions
from services.auth import require_dashboard_user
from utils.text import normalize_space


router = APIRouter()
_suggest_cache = TTLCache(settings.suggestions_cache_seconds)


@router.get("/dashboards/api/suggestions")
def dashboard_suggestions(
    _user: dict[str, object] = Depends(require_dashboard_user),
    q: str = Query("", min_length=1),
    kind: str = Query("all"),
    limit: int = Query(10, ge=1, le=20),
) -> dict[str, object]:
    prefix = normalize_space(q).lower()
    cache_key = f"{kind}:{limit}:{prefix}"
    cached = _suggest_cache.get(cache_key)
    if cached is not None:
        return {"suggestions": cached, "meta": {"query": prefix, "kind": kind, "cache": "hit"}}
    suggestions = fetch_suggestions(prefix, kind, limit)
    _suggest_cache.set(cache_key, suggestions)
    return {"suggestions": suggestions, "meta": {"query": prefix, "kind": kind, "cache": "miss"}}


@router.get("/dashboards/api/state-cities")
def dashboard_state_cities(
    _user: dict[str, object] = Depends(require_dashboard_user),
    state: str = Query("", min_length=1),
    limit: int = Query(250, ge=1, le=500),
) -> dict[str, object]:
    state_key = normalize_space(state).lower()
    cache_key = f"state-cities:{limit}:{state_key}"
    cached = _suggest_cache.get(cache_key)
    if cached is not None:
        return {"cities": cached, "meta": {"state": state_key, "cache": "hit"}}
    cities = fetch_cities_for_state(state_key, limit)
    _suggest_cache.set(cache_key, cities)
    return {"cities": cities, "meta": {"state": state_key, "cache": "miss"}}
