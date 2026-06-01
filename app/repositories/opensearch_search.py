from __future__ import annotations

import logging
import time
from typing import Any, Optional

import httpx

from core.config import settings
from utils.cursor import decode_cursor, encode_cursor
from utils.text import build_fulltext_boolean_query, is_country_location_value


logger = logging.getLogger(__name__)
_health_cache: dict[str, Any] = {"checked_at": 0.0, "ready": False}


def _client() -> httpx.Client:
    return httpx.Client(timeout=settings.opensearch_timeout_ms / 1000)


def is_ready() -> bool:
    now = time.monotonic()
    if now - float(_health_cache["checked_at"]) < 10:
        return bool(_health_cache["ready"])

    ready = False
    try:
        with _client() as client:
            response = client.head(f"{settings.opensearch_url}/{settings.opensearch_index}")
            ready = response.status_code == 200
    except Exception as exc:
        logger.info("OpenSearch is not ready: %s", exc)

    _health_cache.update({"checked_at": now, "ready": ready})
    return ready


def _prefix(field: str, value: str) -> dict[str, Any]:
    return {"prefix": {field: value}}


def _terms_from_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip().lower() for item in value if str(item).strip()]
    if value:
        return [str(value).strip().lower()]
    return []


def _search_query(filters: dict[str, Any]) -> dict[str, Any]:
    must: list[dict[str, Any]] = []
    filter_clauses: list[dict[str, Any]] = [{"term": {"has_email": True}}]
    must_not: list[dict[str, Any]] = []

    if filters.get("general_term"):
        query_text = build_fulltext_boolean_query(str(filters["general_term"])) or str(filters["general_term"])
        must.append(
            {
                "simple_query_string": {
                    "query": query_text.replace("*", ""),
                    "fields": ["search_text^2", "full_name", "job_title^3", "company_name^2", "industry", "city", "country", "source"],
                    "default_operator": "and",
                }
            }
        )

    if filters.get("profession"):
        must.append(_prefix("job_title_norm", str(filters["profession"])))
    if filters.get("industry"):
        must.append(_prefix("industry_norm", str(filters["industry"])))
    if filters.get("company"):
        must.append(_prefix("company_name_norm", str(filters["company"])))
    if filters.get("source"):
        filter_clauses.append({"term": {"source_norm": str(filters["source"])}})
    if filters.get("email_domain"):
        filter_clauses.append({"term": {"email_domain": str(filters["email_domain"])}})

    if filters.get("location"):
        location = str(filters["location"])
        if is_country_location_value(location):
            filter_clauses.append({"term": {"country_norm": location}})
        else:
            filter_clauses.append(
                {
                    "bool": {
                        "should": [
                            {"term": {"country_norm": location}},
                            _prefix("city_norm", location),
                            _prefix("region_norm", location),
                        ],
                        "minimum_should_match": 1,
                    }
                }
            )
    if filters.get("city"):
        filter_clauses.append(_prefix("city_norm", str(filters["city"])))
    if filters.get("state"):
        filter_clauses.append(_prefix("region_norm", str(filters["state"])))
    if filters.get("zip_code"):
        filter_clauses.append(_prefix("postal_code_norm", str(filters["zip_code"])))

    contactability = str(filters.get("contactability") or "")
    if contactability == "with_email":
        filter_clauses.append({"term": {"has_email": True}})
    elif contactability == "with_phone":
        filter_clauses.append({"bool": {"should": [{"term": {"has_mobile": True}}, {"term": {"has_phone": True}}], "minimum_should_match": 1}})
    elif contactability in {"email_phone", "email_and_phone", "email___phone"}:
        filter_clauses.append({"term": {"has_email": True}})
        filter_clauses.append({"bool": {"should": [{"term": {"has_mobile": True}}, {"term": {"has_phone": True}}], "minimum_should_match": 1}})
    elif contactability == "no_phone":
        filter_clauses.extend([{"term": {"has_mobile": False}}, {"term": {"has_phone": False}}])
    elif contactability == "with_mobile":
        filter_clauses.append({"term": {"has_mobile": True}})
    elif contactability == "with_phone_number":
        filter_clauses.append({"term": {"has_phone": True}})
    elif contactability == "company_backed":
        must.append({"exists": {"field": "company_name"}})
    elif contactability == "source_backed":
        must.append({"exists": {"field": "source"}})

    for term in _terms_from_list(filters.get("exclude_terms")):
        must_not.append(
            {
                "multi_match": {
                    "query": term,
                    "fields": ["job_title_norm", "industry_norm", "company_name_norm", "source_norm"],
                }
            }
        )
    for field_name, key in (
        ("job_title_norm", "exclude_profession"),
        ("industry_norm", "exclude_industry"),
        ("company_name_norm", "exclude_company"),
        ("email_domain", "exclude_email_domain"),
    ):
        for value in _terms_from_list(filters.get(key)):
            must_not.append(_prefix(field_name, value))

    return {"bool": {"must": must or [{"match_all": {}}], "filter": filter_clauses, "must_not": must_not}}


def _row_from_hit(hit: dict[str, Any]) -> dict[str, Any]:
    source = hit.get("_source") or {}
    return {
        "id": source.get("contact_id"),
        "name": source.get("full_name") or "Unnamed contact",
        "email": source.get("email") or "",
        "job_title": source.get("job_title") or "",
        "company": source.get("company_name") or "",
        "industry": source.get("industry") or "",
        "location": source.get("city") or source.get("country") or "Unknown location",
        "city": source.get("city") or "",
        "countries": source.get("country") or "",
        "source": source.get("source") or "",
        "skills": "",
        "summary": "",
        "phone": "",
        "email_verification_status": source.get("verification_status") or "unverified",
        "contact_score": source.get("quality_score") or 0,
        "confidence_score": 0.0,
        "job_category": "",
        "job_function": "",
        "job_seniority": "",
    }


def search_contacts(filters: dict[str, Any], cursor: Optional[str], limit: int) -> dict[str, Any] | None:
    if not settings.opensearch_enabled or not is_ready():
        return None

    cursor_payload = decode_cursor(cursor)
    body: dict[str, Any] = {
        "size": limit + 1,
        "track_total_hits": False,
        "query": _search_query(filters),
        "sort": [
            {"quality_score": {"order": "desc", "missing": 0}},
            {"contact_id": {"order": "desc"}},
        ],
    }
    if cursor_payload:
        body["search_after"] = [cursor_payload["sort_score"], cursor_payload["contact_id"]]

    try:
        with _client() as client:
            response = client.post(f"{settings.opensearch_url}/{settings.opensearch_index}/_search", json=body)
            response.raise_for_status()
            data = response.json()
    except Exception:
        logger.exception("OpenSearch search failed; falling back to MySQL")
        _health_cache.update({"checked_at": time.monotonic(), "ready": False})
        return None

    hits = ((data.get("hits") or {}).get("hits") or [])
    page_hits = hits[:limit]
    rows = [_row_from_hit(hit) for hit in page_hits]
    has_more = len(hits) > limit
    next_cursor = None
    if has_more and page_hits:
        source = page_hits[-1].get("_source") or {}
        next_cursor = encode_cursor(int(source.get("quality_score") or 0), int(source.get("contact_id") or 0))

    return {
        "mode": "opensearch",
        "runtime": {
            "source_table": settings.search_index_table,
            "search_mode": "opensearch",
            "has_search_index": True,
            "opensearch_enabled": True,
            "opensearch_index": settings.opensearch_index,
        },
        "results": rows,
        "next_cursor": next_cursor,
        "has_more": has_more,
    }
