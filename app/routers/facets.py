from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from services.auth import require_dashboard_user
from services.facets import get_section


router = APIRouter()


@router.get("/dashboards/api/facets")
def dashboard_facets(
    _user: dict[str, object] = Depends(require_dashboard_user),
    section: str = Query("overview"),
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
) -> dict[str, object]:
    return get_section(
        section,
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
