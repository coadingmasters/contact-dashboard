from __future__ import annotations

from typing import Any

from core.cache import TTLCache
from core.config import settings
from repositories.events import fetch_most_viewed, fetch_search_trends
from repositories.facets import (
    compute_search_overview,
    compute_overview_fallback,
    fetch_cached_facet,
    fetch_materialized_overview,
    make_facet_cache_key,
    store_cached_facet,
)
from services.query_parser import parse_query_filters
from utils.search_token import decode_search_token


_facets_cache = TTLCache(settings.facets_cache_seconds)


def get_overview() -> dict[str, Any]:
    cache_key = "overview"
    cached = _facets_cache.get(cache_key)
    if cached is not None:
        return cached

    persistent = fetch_cached_facet(make_facet_cache_key("overview"))
    if persistent is not None:
        return _facets_cache.set(cache_key, persistent)

    payload = fetch_materialized_overview() or compute_overview_fallback()
    store_cached_facet(make_facet_cache_key("overview"), {}, payload, settings.overview_cache_seconds)
    return _facets_cache.set(cache_key, payload, settings.overview_cache_seconds)


def get_search_overview(
    query: str = "",
    profession: str = "",
    industry: str = "",
    location: str = "",
    email_domain: str = "",
    company: str = "",
    seniority: str = "",
    city: str = "",
    state: str = "",
    zip_code: str = "",
    company_size: str = "",
    homeowner_status: str = "",
    last_verified_after: str = "",
    last_updated_after: str = "",
    freshness_days: str = "",
    exclude_terms: str = "",
    exclude_profession: str = "",
    exclude_industry: str = "",
    exclude_company: str = "",
    exclude_email_domain: str = "",
    exclude_company_size: str = "",
    exclude_status: str = "",
    apply_suppression: str = "1",
    campaign_use_case: str = "",
    search_token: str = "",
) -> dict[str, Any]:
    filters = decode_search_token(search_token) if search_token else parse_query_filters(
        query=query,
        profession=profession,
        industry=industry,
        location=location,
        email_domain=email_domain,
        company=company,
        seniority=seniority,
        city=city,
        state=state,
        zip_code=zip_code,
        company_size=company_size,
        homeowner_status=homeowner_status,
        last_verified_after=last_verified_after,
        last_updated_after=last_updated_after,
        freshness_days=freshness_days,
        exclude_terms=exclude_terms,
        exclude_profession=exclude_profession,
        exclude_industry=exclude_industry,
        exclude_company=exclude_company,
        exclude_email_domain=exclude_email_domain,
        exclude_company_size=exclude_company_size,
        exclude_status=exclude_status,
        apply_suppression=apply_suppression,
        campaign_use_case=campaign_use_case,
    )
    cache_key = make_facet_cache_key("search_overview", filters)
    in_memory_key = f"section:search_overview:{cache_key}"
    cached = _facets_cache.get(in_memory_key)
    if cached is not None:
        return cached

    persistent = fetch_cached_facet(cache_key)
    if persistent is not None:
        payload = {"section": "search_overview", "payload": persistent}
        return _facets_cache.set(in_memory_key, payload)

    payload_data = compute_search_overview(filters)
    store_cached_facet(cache_key, filters, payload_data, settings.facets_cache_seconds)
    payload = {"section": "search_overview", "payload": payload_data}
    return _facets_cache.set(in_memory_key, payload)


def get_section(
    section: str,
    query: str = "",
    profession: str = "",
    industry: str = "",
    location: str = "",
    email_domain: str = "",
    company: str = "",
    seniority: str = "",
    city: str = "",
    state: str = "",
    zip_code: str = "",
    company_size: str = "",
    homeowner_status: str = "",
    last_verified_after: str = "",
    last_updated_after: str = "",
    freshness_days: str = "",
    exclude_terms: str = "",
    exclude_profession: str = "",
    exclude_industry: str = "",
    exclude_company: str = "",
    exclude_email_domain: str = "",
    exclude_company_size: str = "",
    exclude_status: str = "",
    apply_suppression: str = "1",
    campaign_use_case: str = "",
    search_token: str = "",
) -> dict[str, Any]:
    section = section.strip().lower()
    if section == "search_overview":
        return get_search_overview(
            query=query,
            profession=profession,
            industry=industry,
            location=location,
            email_domain=email_domain,
            company=company,
            seniority=seniority,
            city=city,
            state=state,
            zip_code=zip_code,
            company_size=company_size,
            homeowner_status=homeowner_status,
            last_verified_after=last_verified_after,
            last_updated_after=last_updated_after,
            freshness_days=freshness_days,
            exclude_terms=exclude_terms,
            exclude_profession=exclude_profession,
            exclude_industry=exclude_industry,
            exclude_company=exclude_company,
            exclude_email_domain=exclude_email_domain,
            exclude_company_size=exclude_company_size,
            exclude_status=exclude_status,
            apply_suppression=apply_suppression,
            campaign_use_case=campaign_use_case,
            search_token=search_token,
        )
    cache_key = f"section:{section}"
    cached = _facets_cache.get(cache_key)
    if cached is not None:
        return cached

    if section == "overview":
        payload = {"section": "overview", "payload": get_overview()}
    elif section == "trends":
        payload = {
            "section": "trends",
            "payload": [{"label": row["label"], "total": int(row["total"])} for row in fetch_search_trends()],
        }
    elif section == "most_viewed":
        payload = {
            "section": "most_viewed",
            "payload": [
                {
                    "id": row["id"],
                    "label": row["label"],
                    "meta": row["meta"],
                    "total": int(row["total"]),
                }
                for row in fetch_most_viewed()
            ],
        }
    else:
        payload = {"section": section, "payload": []}

    return _facets_cache.set(cache_key, payload)
