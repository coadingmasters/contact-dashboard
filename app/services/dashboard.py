from __future__ import annotations

from typing import Any

from services.facets import get_overview
from services.facets import get_search_overview
from services.profile import get_profile
from services.search import build_search_response


def build_dashboard_state(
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
) -> dict[str, Any]:
    filters_present = any(
        [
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
            source,
            contactability,
            show_all,
            homeowner_status,
            last_verified_after,
            last_updated_after,
            freshness_days,
            exclude_terms,
            exclude_profession,
            exclude_industry,
            exclude_company,
            exclude_email_domain,
            exclude_company_size,
            exclude_status,
            campaign_use_case,
        ]
    )
    search_payload = None
    search_overview = None
    profile_payload = None
    overview_payload = None

    if filters_present:
        search_payload = build_search_response(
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
        search_overview = get_search_overview(
            query=query,
            profession=profession,
            industry=industry,
            location=location,
            email_domain=email_domain,
            company=company,
            seniority=seniority,
            search_token=search_payload.get("search_token") or "",
        )
        if search_payload["results"]:
            profile_payload = get_profile(int(search_payload["results"][0]["id"]))
    else:
        overview_payload = get_overview()

    return {
        "initial_overview": overview_payload,
        "initial_search": search_payload,
        "initial_search_overview": search_overview,
        "initial_profile": profile_payload,
    }
