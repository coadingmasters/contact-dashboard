from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from core.cache import TTLCache
from core.config import settings
from repositories import search as search_repository
from services.query_parser import parse_query_filters
from utils.search_token import decode_search_token, encode_search_token


_search_cache = TTLCache(settings.search_cache_seconds)

ROLE_CORE_TERMS = {
    "agent",
    "assistant",
    "attorney",
    "broker",
    "caregiver",
    "consultant",
    "developer",
    "director",
    "doctor",
    "driver",
    "educator",
    "engineer",
    "executive",
    "lawyer",
    "manager",
    "marketer",
    "nurse",
    "operator",
    "owner",
    "paralegal",
    "professor",
    "realtor",
    "sales",
    "student",
    "teacher",
    "technician",
    "therapist",
}


def _rank_results(results: list[dict[str, Any]], field: str, fallback: str, limit: int = 8) -> list[dict[str, int | str]]:
    buckets: dict[str, int] = {}
    for row in results:
        label = str(row.get(field) or "").strip() or fallback
        if label.lower() == "null":
            label = fallback
        buckets[label] = buckets.get(label, 0) + 1
    return [
        {"label": label, "total": total}
        for label, total in sorted(buckets.items(), key=lambda item: (-item[1], item[0]))[:limit]
    ]


def build_page_insights(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    with_email = sum(1 for row in results if str(row.get("email") or "").strip() not in {"", "Unavailable"})
    with_phone = sum(1 for row in results if str(row.get("phone") or "").strip() not in {"", "Unavailable"})
    with_company = sum(1 for row in results if str(row.get("company") or "").strip() not in {"", "Independent"})
    with_source = sum(1 for row in results if str(row.get("source") or "").strip() not in {"", "Not recorded"})
    email_and_phone = sum(
        1
        for row in results
        if str(row.get("email") or "").strip() not in {"", "Unavailable"}
        and str(row.get("phone") or "").strip() not in {"", "Unavailable"}
    )
    email_only = max(with_email - email_and_phone, 0)
    phone_only = max(with_phone - email_and_phone, 0)
    no_direct = max(total - email_only - phone_only - email_and_phone, 0)

    return {
        "stats": {
            "total_matches": total,
            "contacts_with_email": with_email,
            "contacts_with_mobile": 0,
            "contacts_with_phone": with_phone,
            "contacts_with_any_phone": with_phone,
            "contacts_with_email_and_phone": email_and_phone,
            "company_backed_contacts": with_company,
            "source_backed_contacts": with_source,
            "verified_contacts": 0,
        },
        "channel_coverage": [
            {"label": "Email + Phone", "total": email_and_phone},
            {"label": "Email Only", "total": email_only},
            {"label": "Phone Only", "total": phone_only},
            {"label": "No Direct Contact", "total": no_direct},
        ],
        "top_job_titles": _rank_results(results, "job_title", "Unknown title"),
        "top_industries": _rank_results(results, "industry", "Unknown industry"),
        "top_countries": _rank_results(results, "countries", "Unknown country"),
        "source_mix": _rank_results(results, "source", "Unknown source"),
        "stats_mode": "visible_results",
        "stats_note": f"Stats below reflect the {total} records currently visible in the result list.",
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
    }


def _filter_value(filters: dict[str, Any], key: str) -> str:
    return str(filters.get(key) or "").strip()


def _without_filters(filters: dict[str, Any], keys: set[str]) -> dict[str, Any]:
    relaxed = dict(filters)
    for key in keys:
        if isinstance(relaxed.get(key), list):
            relaxed[key] = []
        elif isinstance(relaxed.get(key), bool):
            continue
        else:
            relaxed[key] = ""
    return relaxed


def _core_profession_term(profession: str) -> str:
    tokens = [token for token in profession.lower().replace("-", " ").split() if token]
    for token in reversed(tokens):
        if token in ROLE_CORE_TERMS:
            return token
    return tokens[-1] if len(tokens) > 1 else ""


def _relaxation_message(original: dict[str, Any], relaxed: dict[str, Any]) -> str:
    changes: list[str] = []
    if _filter_value(original, "profession") != _filter_value(relaxed, "profession"):
        changes.append(f"role to {_filter_value(relaxed, 'profession')}")
    location_keys = {"location", "city", "state", "zip_code"}
    if any(_filter_value(original, key) and not _filter_value(relaxed, key) for key in location_keys):
        changes.append("location")
    for key, label in (
        ("email_domain", "email domain"),
        ("contactability", "contactability"),
        ("company", "company"),
        ("industry", "industry"),
    ):
        if _filter_value(original, key) and not _filter_value(relaxed, key):
            changes.append(label)
    if not changes:
        return "Search was broadened."
    return f"No exact matches; broadened {' and '.join(changes)}."


def _relaxed_filter_candidates(filters: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(candidate: dict[str, Any]) -> None:
        key = encode_search_token(candidate)
        if key not in seen and candidate != filters:
            candidates.append(candidate)
            seen.add(key)

    profession = _filter_value(filters, "profession")
    core_profession = _core_profession_term(profession)
    has_location = any(_filter_value(filters, key) for key in ("location", "city", "state", "zip_code"))
    has_delivery_filter = any(_filter_value(filters, key) for key in ("email_domain", "contactability"))

    if core_profession and core_profession != profession:
        narrowed_role = dict(filters)
        narrowed_role["profession"] = core_profession
        add(narrowed_role)

    if has_location:
        add(_without_filters(filters, {"location", "city", "state", "zip_code"}))

    if core_profession and core_profession != profession and has_location:
        core_without_location = _without_filters(filters, {"location", "city", "state", "zip_code"})
        core_without_location["profession"] = core_profession
        add(core_without_location)

    if has_delivery_filter:
        add(_without_filters(filters, {"email_domain", "contactability"}))

    if _filter_value(filters, "company"):
        add(_without_filters(filters, {"company"}))

    if _filter_value(filters, "industry") and _filter_value(filters, "profession"):
        add(_without_filters(filters, {"industry"}))

    return candidates[:5]


def build_search_response(
    query: str,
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
    source: str = "",
    contactability: str = "",
    show_all: str = "",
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
    cursor: Optional[str] = None,
    limit: Optional[int] = None,
    search_token: Optional[str] = None,
) -> dict[str, Any]:
    applied_filters = decode_search_token(search_token) if search_token else parse_query_filters(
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
        source=source,
        contactability=contactability,
        show_all=show_all,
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

    effective_limit = max(1, min(limit or settings.default_limit, settings.max_limit))
    cache_key = encode_search_token(
        {
            "filters": applied_filters,
            "cursor": cursor or "",
            "limit": effective_limit,
        }
    )
    cached = _search_cache.get(cache_key)
    if cached is not None:
        return cached

    payload = search_repository.search_contacts(applied_filters, cursor, effective_limit)
    active_filters = applied_filters
    original_filters = None
    relaxation_message = ""
    relaxation_attempts: list[dict[str, str]] = []
    if not payload["results"] and not cursor and not search_token:
        for candidate_filters in _relaxed_filter_candidates(applied_filters):
            candidate_payload = search_repository.search_contacts(candidate_filters, cursor, effective_limit)
            relaxation_attempts.append(
                {
                    "profession": _filter_value(candidate_filters, "profession"),
                    "location": _filter_value(candidate_filters, "location")
                    or _filter_value(candidate_filters, "city")
                    or _filter_value(candidate_filters, "state"),
                    "email_domain": _filter_value(candidate_filters, "email_domain"),
                    "contactability": _filter_value(candidate_filters, "contactability"),
                    "results": str(len(candidate_payload["results"])),
                }
            )
            if candidate_payload["results"]:
                payload = candidate_payload
                active_filters = candidate_filters
                original_filters = applied_filters
                relaxation_message = _relaxation_message(applied_filters, candidate_filters)
                break

    runtime = dict(payload["runtime"])
    if original_filters:
        runtime.update(
            {
                "search_relaxed": True,
                "relaxation_message": relaxation_message,
                "original_filters": original_filters,
                "relaxed_filters": active_filters,
                "relaxation_attempts": relaxation_attempts,
            }
        )
    elif relaxation_attempts:
        runtime.update(
            {
                "search_relaxed": False,
                "relaxation_attempts": relaxation_attempts,
            }
        )

    response = {
        "applied_filters": active_filters,
        "results": payload["results"],
        "page_insights": build_page_insights(payload["results"]),
        "next_cursor": payload["next_cursor"],
        "has_more": payload["has_more"],
        "search_token": encode_search_token(active_filters),
        "runtime": runtime,
        "summary": {
            "current_page_results": len(payload["results"]),
            "search_relaxed": bool(original_filters),
            "relaxation_message": relaxation_message,
        },
        "meta": {
            "limit": effective_limit,
            "cursor": cursor or "",
            "refreshed_at": datetime.now(timezone.utc).isoformat(),
        },
    }
    return _search_cache.set(cache_key, response)


def export_rows(
    query: str,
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
    source: str = "",
    contactability: str = "",
    show_all: str = "",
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
    search_token: Optional[str] = None,
) -> list[dict[str, Any]]:
    applied_filters = decode_search_token(search_token) if search_token else parse_query_filters(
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
        source=source,
        contactability=contactability,
        show_all=show_all,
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
    return search_repository.export_contacts(applied_filters, settings.max_export_rows)
