from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query

from repositories.events import log_search
from services.auth import require_dashboard_user
from services.search import build_search_response


router = APIRouter()


@router.get("/dashboards/api/search")
def dashboard_search(
    background_tasks: BackgroundTasks,
    _user: dict[str, object] = Depends(require_dashboard_user),
    q: str = Query("", alias="q"),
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
    cursor: str = "",
    limit: int = 10,
    search_token: str = "",
) -> dict[str, object]:
    payload = build_search_response(
        query=q,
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
        cursor=cursor or None,
        limit=limit,
        search_token=search_token or None,
    )
    background_tasks.add_task(log_search, payload["applied_filters"])
    return payload
