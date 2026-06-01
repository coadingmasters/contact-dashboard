from __future__ import annotations

from collections import Counter
import logging
from threading import Thread
from typing import Any, Optional

import httpx

from core.cache import TTLCache
from core.config import settings
from services.search import build_search_response
from utils.search_token import encode_search_token


logger = logging.getLogger(__name__)
_ai_cache = TTLCache(settings.ai_assist_cache_seconds)


EMPTY_LABELS = {
    "",
    "null",
    "none",
    "unknown",
    "unknown title",
    "unknown company",
    "unknown country",
    "unknown location",
    "independent",
    "not recorded",
    "unavailable",
}


def _clean_label(value: Any, fallback: str = "") -> str:
    label = str(value or "").strip()
    if label.lower() in EMPTY_LABELS:
        return fallback
    return label


def _top_labels(results: list[dict[str, Any]], field: str, fallback: str = "", limit: int = 3) -> list[str]:
    counter: Counter[str] = Counter()
    for row in results:
        label = _clean_label(row.get(field), fallback)
        if label:
            counter[label] += 1
    return [label for label, _count in counter.most_common(limit)]


def _top_locations(results: list[dict[str, Any]], limit: int = 3) -> list[str]:
    counter: Counter[str] = Counter()
    for row in results:
        label = (
            _clean_label(row.get("location"))
            or _clean_label(row.get("city"))
            or _clean_label(row.get("state"))
            or _clean_label(row.get("countries"))
        )
        if label:
            counter[label] += 1
    return [label for label, _count in counter.most_common(limit)]


def _labels_from_breakdown(rows: Any, limit: int = 3) -> list[str]:
    if not isinstance(rows, list):
        return []
    labels: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        label = _clean_label(row.get("label"))
        if label:
            labels.append(label)
        if len(labels) >= limit:
            break
    return labels


def _build_grounding(payload: dict[str, Any]) -> dict[str, Any]:
    results = payload.get("results", [])
    overview = payload.get("overview") if isinstance(payload.get("overview"), dict) else {}
    stats = overview.get("stats") if isinstance(overview.get("stats"), dict) else {}
    total_matches = int(stats.get("total_matches") or len(results))
    top_titles = _labels_from_breakdown(overview.get("top_job_titles")) or _top_labels(results, "job_title")
    top_locations = (
        _labels_from_breakdown(overview.get("top_states"))
        or _labels_from_breakdown(overview.get("top_cities"))
        or _labels_from_breakdown(overview.get("top_countries"))
        or _top_locations(results)
    )
    return {
        "visible_results": len(results),
        "total_matches": total_matches,
        "search_mode": (payload.get("runtime") or {}).get("search_mode", "unknown"),
        "stats_mode": overview.get("stats_mode") or "",
        "contacts_with_email": int(stats.get("contacts_with_email") or 0),
        "contacts_with_phone": int(stats.get("contacts_with_any_phone") or stats.get("contacts_with_phone") or 0),
        "contacts_with_email_and_phone": int(stats.get("contacts_with_email_and_phone") or 0),
        "source_backed_contacts": int(stats.get("source_backed_contacts") or 0),
        "top_titles": top_titles,
        "top_companies": _top_labels(results, "company"),
        "top_locations": top_locations,
        "top_sources": _labels_from_breakdown(overview.get("source_mix")),
    }


def _human_join(items: list[str]) -> str:
    clean = [item for item in items if item]
    if len(clean) <= 1:
        return clean[0] if clean else ""
    if len(clean) == 2:
        return f"{clean[0]} and {clean[1]}"
    return f"{', '.join(clean[:-1])}, and {clean[-1]}"


def _primary_search_label(filters: dict[str, Any], grounding: dict[str, Any]) -> str:
    candidates = [
        filters.get("profession"),
        filters.get("general_term"),
        filters.get("industry"),
        filters.get("company"),
        filters.get("location"),
    ]
    for candidate in candidates:
        label = _clean_label(candidate)
        if label:
            return label
    top_titles = grounding.get("top_titles") or []
    if top_titles:
        return top_titles[0]
    return "contacts"


def _summary_sentence(payload: dict[str, Any]) -> str:
    filters = payload.get("applied_filters", {})
    grounding = _build_grounding(payload)
    focus = _primary_search_label(filters, grounding)
    count = grounding["total_matches"]
    if not count:
        return "No matching contacts were found for the current search."

    parts = [f"This search has {count:,} matching {focus} lead{'s' if count != 1 else ''}"]
    if grounding["contacts_with_email_and_phone"]:
        parts.append(f"{grounding['contacts_with_email_and_phone']:,} with both email and phone")
    elif grounding["contacts_with_phone"]:
        parts.append(f"{grounding['contacts_with_phone']:,} with phone coverage")
    elif grounding["contacts_with_email"]:
        parts.append(f"{grounding['contacts_with_email']:,} with email coverage")
    top_titles = grounding["top_titles"][:2]
    top_companies = grounding["top_companies"][:2]
    top_locations = grounding["top_locations"][:2]
    if top_titles and focus.lower() not in {item.lower() for item in top_titles}:
        parts.append(f"with titles like {_human_join(top_titles)}")
    if top_companies:
        parts.append(f"at {_human_join(top_companies)}")
    if top_locations and not _clean_label(filters.get("location")):
        parts.append(f"around {_human_join(top_locations)}")
    return ", ".join(parts) + "."


def _deterministic_strategy(payload: dict[str, Any]) -> list[str]:
    filters = payload.get("applied_filters", {})
    grounding = _build_grounding(payload)
    suggestions: list[str] = []

    location = _clean_label(filters.get("location")) or _clean_label(filters.get("city")) or _clean_label(filters.get("state"))
    if location:
        suggestions.append(f"Keep {location} fixed and narrow by company or title variant.")
    else:
        top_locations = grounding["top_locations"][:2]
        if top_locations:
            suggestions.append(f"Narrow by {_human_join(top_locations)} if you want a regional prospect list.")

    if _clean_label(filters.get("email_domain")):
        suggestions.append(f"Keep {filters['email_domain']} if inbox type matters for outreach.")
    else:
        suggestions.append("Use Email + Phone when you want the strongest direct-reach subset.")

    top_companies = grounding["top_companies"][:2]
    if top_companies:
        suggestions.append(f"Use a company filter for {_human_join(top_companies)} to build named-account outreach.")
    elif grounding["top_sources"]:
        suggestions.append(f"Compare {_human_join(grounding['top_sources'][:2])} sources before exporting a campaign list.")

    return suggestions[:3]


def _suggested_queries(payload: dict[str, Any]) -> list[str]:
    filters = payload.get("applied_filters", {})
    grounding = _build_grounding(payload)
    focus = _primary_search_label(filters, grounding)
    location = _clean_label(filters.get("location")) or _clean_label(filters.get("city")) or _clean_label(filters.get("state"))
    top_location = location or (grounding["top_locations"][0] if grounding["top_locations"] else "")
    top_company = _clean_label(filters.get("company")) or (grounding["top_companies"][0] if grounding["top_companies"] else "")
    suggestions = [
        f"{focus} in {top_location}" if top_location else "",
        f"{focus} with phone",
        f"{focus} gmail.com",
        f"{top_company} {focus}" if top_company else "",
    ]
    clean: list[str] = []
    seen: set[str] = set()
    for suggestion in suggestions:
        label = " ".join(suggestion.split()).strip()
        key = label.lower()
        if label and key not in seen:
            clean.append(label)
            seen.add(key)
    return clean[:4]


def _insights(payload: dict[str, Any]) -> list[str]:
    grounding = _build_grounding(payload)
    insights = [
        f"Search mode: {grounding['search_mode']}",
        f"Matched records summarized: {grounding['total_matches']:,}",
    ]
    if grounding["contacts_with_email_and_phone"]:
        insights.append(f"Email + phone records: {grounding['contacts_with_email_and_phone']:,}")
    elif grounding["contacts_with_phone"]:
        insights.append(f"Phone-backed records: {grounding['contacts_with_phone']:,}")
    elif grounding["contacts_with_email"]:
        insights.append(f"Email-backed records: {grounding['contacts_with_email']:,}")
    if grounding["top_titles"]:
        insights.append(f"Common titles: {_human_join(grounding['top_titles'][:3])}")
    if grounding["top_companies"]:
        insights.append(f"Common companies: {_human_join(grounding['top_companies'][:3])}")
    if grounding["top_locations"]:
        insights.append(f"Visible locations: {_human_join(grounding['top_locations'][:3])}")
    return insights[:5]


def _has_search_context(
    query: str,
    profession: str,
    industry: str,
    location: str,
    email_domain: str,
    company: str,
    seniority: str,
    city: str,
    state: str,
    zip_code: str,
    company_size: str,
    homeowner_status: str,
    campaign_use_case: str,
    search_token: Optional[str],
) -> bool:
    values = [
        query,
        profession,
        industry,
        location,
        email_domain,
        company,
        seniority,
        city,
        state,
        zip_code,
        company_size,
        homeowner_status,
        campaign_use_case,
        search_token or "",
    ]
    return any(_clean_label(value) for value in values)


def _is_useful_model_summary(content: str) -> bool:
    words = content.split()
    if len(words) < 8:
        return False
    if "|" in content:
        return False
    if content.lower().startswith(("filters:", "top titles:", "examples:")):
        return False
    return True


def _ai_cache_key(
    query: str,
    profession: str,
    industry: str,
    location: str,
    email_domain: str,
    company: str,
    seniority: str,
    search_token: Optional[str],
    extra_filters: dict[str, str] | None = None,
) -> str:
    return encode_search_token(
        {
            "query": query,
            "profession": profession,
            "industry": industry,
            "location": location,
            "email_domain": email_domain,
            "company": company,
            "seniority": seniority,
            "extra_filters": extra_filters or {},
            "search_token": search_token or "",
            "model": settings.ollama_model,
        }
    )


def _cache_key_for_snapshot(snapshot: dict[str, Any]) -> str:
    filters = snapshot.get("applied_filters") or {}
    runtime = snapshot.get("runtime") or {}
    overview = snapshot.get("overview") or {}
    results = snapshot.get("results") or []
    return encode_search_token(
        {
            "filters": filters,
            "runtime": runtime,
            "overview_stats": (overview.get("stats") or {}) if isinstance(overview, dict) else {},
            "overview_mode": overview.get("stats_mode") if isinstance(overview, dict) else "",
            "results": [
                {
                    "id": row.get("id"),
                    "job_title": row.get("job_title"),
                    "company": row.get("company"),
                    "location": row.get("location"),
                    "industry": row.get("industry"),
                    "contact_score": row.get("contact_score"),
                }
                for row in results[:5]
            ],
            "model": settings.ollama_model,
        }
    )


def _snapshot_payload(search_snapshot: Optional[dict[str, Any]]) -> dict[str, Any] | None:
    if not search_snapshot:
        return None
    results = search_snapshot.get("results") or []
    applied_filters = search_snapshot.get("applied_filters") or {}
    runtime = search_snapshot.get("runtime") or {}
    overview = search_snapshot.get("overview") or search_snapshot.get("page_insights") or {}
    if not isinstance(results, list) or not isinstance(applied_filters, dict):
        return None
    if not results and not isinstance(overview, dict):
        return None
    return {
        "results": results,
        "applied_filters": applied_filters,
        "runtime": runtime if isinstance(runtime, dict) else {},
        "overview": overview if isinstance(overview, dict) else {},
    }


def build_ai_fallback(payload: dict[str, Any], status: str) -> dict[str, Any]:
    results = payload.get("results", [])
    filters = payload.get("applied_filters", {})
    grounding = _build_grounding(payload)
    return {
        "status": status,
        "summary": _summary_sentence(payload),
        "parsed_filters": filters,
        "suggested_queries": _suggested_queries(payload),
        "insights": _insights(payload),
        "strategy": _deterministic_strategy(payload),
        "grounding": grounding,
        "timings": {"cached": False, "model_total_ms": None, "model_load_ms": None},
        "model": settings.ollama_model,
    }


def _compact_prompt(payload: dict[str, Any]) -> str:
    grounding = _build_grounding(payload)
    filters = payload.get("applied_filters", {})
    filter_parts = [
        f"term={filters.get('general_term') or 'none'}",
        f"profession={filters.get('profession') or 'none'}",
        f"location={filters.get('location') or 'none'}",
        f"company={filters.get('company') or 'none'}",
        f"domain={filters.get('email_domain') or 'none'}",
    ]
    result_parts = []
    for item in (payload.get("results") or [])[:3]:
        result_parts.append(
            " | ".join(
                part
                for part in [
                    str(item.get("job_title") or "").strip(),
                    str(item.get("company") or "").strip(),
                    str(item.get("location") or "").strip(),
                ]
                if part
            )
        )
    return (
        f"Filters: {', '.join(filter_parts)}. "
        f"Matched records: {grounding['total_matches']}. "
        f"Top titles: {', '.join(grounding['top_titles']) or 'none'}. "
        f"Top companies: {', '.join(grounding['top_companies']) or 'none'}. "
        f"Top locations: {', '.join(grounding['top_locations']) or 'none'}. "
        f"Examples: {'; '.join(result_parts) or 'none'}."
    )


def _warm_ai_model_sync() -> None:
    if not settings.ai_assist_enabled or not settings.ai_assist_warmup_enabled:
        return
    try:
        with httpx.Client(timeout=min(10.0, settings.ai_assist_timeout_ms / 1000 + 8)) as client:
            client.post(
                f"{settings.ollama_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "stream": False,
                    "think": False,
                    "keep_alive": settings.ai_assist_keep_alive,
                    "messages": [{"role": "user", "content": "Reply with {\"ok\":true}"}],
                    "options": {"temperature": 0.0, "num_predict": 16, "num_ctx": 512},
                    "format": "json",
                },
            )
    except Exception:
        logger.exception("AI assist warmup failed")


def warm_ai_model_async() -> None:
    if not settings.ai_assist_enabled or not settings.ai_assist_warmup_enabled:
        return
    Thread(target=_warm_ai_model_sync, daemon=True).start()


async def get_ai_assist(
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
    search_snapshot: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    if not settings.ai_assist_enabled:
        return {
            "status": "unavailable",
            "summary": "AI Assist is disabled.",
            "parsed_filters": {},
            "suggested_queries": [],
            "insights": [],
            "strategy": [],
            "grounding": {},
            "timings": {"cached": False, "model_total_ms": None, "model_load_ms": None},
            "model": settings.ollama_model,
        }

    snapshot_payload = _snapshot_payload(search_snapshot)
    extra_filters = {
        "city": city,
        "state": state,
        "zip_code": zip_code,
        "company_size": company_size,
        "homeowner_status": homeowner_status,
        "last_verified_after": last_verified_after,
        "last_updated_after": last_updated_after,
        "freshness_days": freshness_days,
        "exclude_terms": exclude_terms,
        "exclude_profession": exclude_profession,
        "exclude_industry": exclude_industry,
        "exclude_company": exclude_company,
        "exclude_email_domain": exclude_email_domain,
        "exclude_company_size": exclude_company_size,
        "exclude_status": exclude_status,
        "apply_suppression": apply_suppression,
        "campaign_use_case": campaign_use_case,
    }
    cache_key = _cache_key_for_snapshot(snapshot_payload) if snapshot_payload else _ai_cache_key(
        query,
        profession,
        industry,
        location,
        email_domain,
        company,
        seniority,
        search_token,
        extra_filters,
    )
    cached = _ai_cache.get(cache_key)
    if cached is not None:
        response = dict(cached)
        timings = dict(response.get("timings") or {})
        timings["cached"] = True
        response["timings"] = timings
        return response

    if snapshot_payload is None and not _has_search_context(
        query,
        profession,
        industry,
        location,
        email_domain,
        company,
        seniority,
        city,
        state,
        zip_code,
        company_size,
        homeowner_status,
        campaign_use_case,
        search_token,
    ):
        return {
            "status": "needs_search",
            "summary": "Run a search first so AI Insight can summarize the visible results and filters.",
            "parsed_filters": {},
            "suggested_queries": [],
            "insights": [],
            "strategy": ["Search for a role, company, industry, or location, then run AI Insight."],
            "grounding": {},
            "timings": {"cached": False, "model_total_ms": None, "model_load_ms": None},
            "model": settings.ollama_model,
        }

    payload = snapshot_payload or build_search_response(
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
        limit=min(settings.default_limit, 8),
    )

    if not payload["results"]:
        return {
            "status": "ok",
            "summary": "No matching contacts were found for the current query.",
            "parsed_filters": payload["applied_filters"],
            "suggested_queries": [],
            "insights": [],
            "strategy": [],
            "grounding": _build_grounding(payload),
            "timings": {"cached": False, "model_total_ms": None, "model_load_ms": None},
            "model": settings.ollama_model,
        }

    grounding = _build_grounding(payload)
    prompt = _compact_prompt(payload)

    try:
        async with httpx.AsyncClient(timeout=settings.ai_assist_timeout_ms / 1000) as client:
            response = await client.post(
                f"{settings.ollama_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "stream": False,
                    "think": False,
                    "keep_alive": settings.ai_assist_keep_alive,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Write one grounded sentence for a contact-search operator. "
                                "Summarize the full matched set, not just the visible examples. "
                                "Use only the provided filters, matched-record count, and examples. "
                                "Keep it under 18 words. No markdown."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "options": {
                        "temperature": 0.0,
                        "num_predict": settings.ai_assist_num_predict,
                        "num_ctx": settings.ai_assist_num_ctx,
                    },
                },
            )
            response.raise_for_status()
            data = response.json()

        content = " ".join(((data.get("message") or {}).get("content") or "").split()).strip()
        if not content:
            return build_ai_fallback(payload, "timeout")
        response_payload = build_ai_fallback(payload, "ok")
        if _is_useful_model_summary(content):
            response_payload["summary"] = content[:220]
        response_payload["timings"] = {
            "cached": False,
            "model_total_ms": round((data.get("total_duration") or 0) / 1_000_000, 1) if data.get("total_duration") else None,
            "model_load_ms": round((data.get("load_duration") or 0) / 1_000_000, 1) if data.get("load_duration") else None,
        }
        _ai_cache.set(cache_key, response_payload)
        return response_payload
    except httpx.TimeoutException:
        return build_ai_fallback(payload, "timeout")
    except Exception:
        return build_ai_fallback(payload, "unavailable")
