from __future__ import annotations

from typing import Any

from core.cache import TTLCache
from core.config import settings
from core.db import fetch_all
from repositories.runtime import load_runtime_schema


_TABLE_MAP = {
    "title": "suggest_titles",
    "company": "suggest_companies",
    "city": "suggest_cities",
    "source": "suggest_sources",
}
_VALID_KINDS = set(_TABLE_MAP)
_suggest_query_cache = TTLCache(settings.suggestions_cache_seconds)
_STATE_ALIASES = {
    "al": "alabama", "ak": "alaska", "az": "arizona", "ar": "arkansas", "ca": "california",
    "co": "colorado", "ct": "connecticut", "de": "delaware", "fl": "florida", "ga": "georgia",
    "hi": "hawaii", "id": "idaho", "il": "illinois", "in": "indiana", "ia": "iowa",
    "ks": "kansas", "ky": "kentucky", "la": "louisiana", "me": "maine", "md": "maryland",
    "ma": "massachusetts", "mi": "michigan", "mn": "minnesota", "ms": "mississippi",
    "mo": "missouri", "mt": "montana", "ne": "nebraska", "nv": "nevada", "nh": "new hampshire",
    "nj": "new jersey", "nm": "new mexico", "ny": "new york", "nc": "north carolina",
    "nd": "north dakota", "oh": "ohio", "ok": "oklahoma", "or": "oregon", "pa": "pennsylvania",
    "ri": "rhode island", "sc": "south carolina", "sd": "south dakota", "tn": "tennessee",
    "tx": "texas", "ut": "utah", "vt": "vermont", "va": "virginia", "wa": "washington",
    "wv": "west virginia", "wi": "wisconsin", "wy": "wyoming", "dc": "district of columbia",
}


def _prefix_hi(prefix: str) -> str | None:
    if not prefix:
        return None
    chars = list(prefix)
    for index in range(len(chars) - 1, -1, -1):
        codepoint = ord(chars[index])
        if codepoint >= 0x10FFFF:
            continue
        chars[index] = chr(codepoint + 1)
        return "".join(chars[: index + 1])
    return None


def _ranked_kind_rows(prefix: str, kind: str, limit: int) -> list[dict[str, Any]]:
    cache_key = f"{kind}:{prefix}:{limit}"
    cached = _suggest_query_cache.get(cache_key)
    if cached is not None:
        return list(cached)

    table_name = _TABLE_MAP[kind]
    schema = load_runtime_schema()
    if not schema.get(f"has_{table_name}"):
        return []
    prefix_hi = _prefix_hi(prefix)
    if prefix_hi is None:
        return []

    sql = f"""
    SELECT
      display_value AS label,
      :kind AS kind,
      doc_count AS total,
      popularity_score,
      CASE WHEN term_norm = :prefix THEN 0 ELSE 1 END AS exact_rank,
      ABS(CHAR_LENGTH(term_norm) - CHAR_LENGTH(:prefix)) AS length_delta
    FROM {table_name}
    WHERE term_norm >= :prefix
      AND term_norm < :prefix_hi
    ORDER BY
      exact_rank ASC,
      popularity_score DESC,
      doc_count DESC,
      length_delta ASC,
      display_value ASC
    LIMIT :limit
    """
    rows = fetch_all(
        sql,
        {
            "kind": kind.title(),
            "prefix": prefix,
            "prefix_hi": prefix_hi,
            "limit": limit,
        },
    )
    _suggest_query_cache.set(cache_key, rows)
    return rows


def fetch_suggestions(prefix: str, kind: str, limit: int) -> list[dict[str, Any]]:
    if not settings.suggest_v2_enabled:
        return []

    normalized_kind = kind.strip().lower()
    if normalized_kind not in _VALID_KINDS and normalized_kind != "all":
        return []
    if len(prefix) < 2:
        return []

    if normalized_kind == "all":
        per_kind_limit = max(5, min(limit, 10))
        rows: list[dict[str, Any]] = []
        for item_kind in ("title", "company", "city", "source"):
            rows.extend(_ranked_kind_rows(prefix, item_kind, per_kind_limit))
        seen_labels: set[str] = set()
        deduped = []
        for row in sorted(
            rows,
            key=lambda item: (
                int(item.get("exact_rank", 1)),
                -int(item.get("popularity_score", 0)),
                -int(item.get("total", 0)),
                int(item.get("length_delta", 9999)),
                str(item.get("label", "")).lower(),
            ),
        ):
            label_key = str(row.get("label")).strip().lower()
            if not label_key or label_key in seen_labels:
                continue
            seen_labels.add(label_key)
            row.pop("popularity_score", None)
            row.pop("exact_rank", None)
            row.pop("length_delta", None)
            deduped.append(row)
            if len(deduped) >= limit:
                break
        return deduped

    rows = _ranked_kind_rows(prefix, normalized_kind, limit)
    for row in rows:
        row.pop("popularity_score", None)
        row.pop("exact_rank", None)
        row.pop("length_delta", None)
    return rows


def fetch_cities_for_state(state: str, limit: int) -> list[dict[str, Any]]:
    normalized_state = state.strip().lower()
    if not normalized_state:
        return []

    cache_key = f"state-cities:{normalized_state}:{limit}"
    cached = _suggest_query_cache.get(cache_key)
    if cached is not None:
        return list(cached)

    schema = load_runtime_schema()
    if not schema.get("has_search_index"):
        return []

    state_full = _STATE_ALIASES.get(normalized_state, normalized_state)
    rows = fetch_all(
        """
        SELECT
          city AS label,
          COUNT(*) AS total
        FROM contact_search_index
        WHERE region_norm IN (:state, :state_full)
          AND city_norm IS NOT NULL
          AND city_norm != ''
          AND city IS NOT NULL
          AND city != ''
        GROUP BY city
        ORDER BY total DESC, city ASC
        LIMIT :limit
        """,
        {"state": normalized_state, "state_full": state_full, "limit": limit},
    )
    suggestions = [{"label": row["label"], "kind": "City", "total": row["total"]} for row in rows]
    _suggest_query_cache.set(cache_key, suggestions)
    return suggestions
