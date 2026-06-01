from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from services.auth import require_dashboard_user
from services.ai_assist import get_ai_assist


router = APIRouter()


class AiAssistRequest(BaseModel):
    q: str = ""
    profession: str = ""
    industry: str = ""
    location: str = ""
    email_domain: str = ""
    company: str = ""
    seniority: str = ""
    city: str = ""
    state: str = ""
    zip_code: str = ""
    company_size: str = ""
    homeowner_status: str = ""
    last_verified_after: str = ""
    last_updated_after: str = ""
    freshness_days: str = ""
    exclude_terms: str = ""
    exclude_profession: str = ""
    exclude_industry: str = ""
    exclude_company: str = ""
    exclude_email_domain: str = ""
    exclude_company_size: str = ""
    exclude_status: str = ""
    apply_suppression: str = "1"
    campaign_use_case: str = ""
    search_token: str = ""
    search_snapshot: dict[str, Any] | None = None


@router.get("/dashboards/api/ai/search-assist")
async def dashboard_ai_assist(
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
    return await get_ai_assist(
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
        search_token=search_token or None,
    )


@router.post("/dashboards/api/ai/search-assist")
async def dashboard_ai_assist_post(
    payload: AiAssistRequest,
    _user: dict[str, object] = Depends(require_dashboard_user),
) -> dict[str, object]:
    return await get_ai_assist(
        query=payload.q,
        profession=payload.profession,
        industry=payload.industry,
        location=payload.location,
        email_domain=payload.email_domain,
        company=payload.company,
        seniority=payload.seniority,
        city=payload.city,
        state=payload.state,
        zip_code=payload.zip_code,
        company_size=payload.company_size,
        homeowner_status=payload.homeowner_status,
        last_verified_after=payload.last_verified_after,
        last_updated_after=payload.last_updated_after,
        freshness_days=payload.freshness_days,
        exclude_terms=payload.exclude_terms,
        exclude_profession=payload.exclude_profession,
        exclude_industry=payload.exclude_industry,
        exclude_company=payload.exclude_company,
        exclude_email_domain=payload.exclude_email_domain,
        exclude_company_size=payload.exclude_company_size,
        exclude_status=payload.exclude_status,
        apply_suppression=payload.apply_suppression,
        campaign_use_case=payload.campaign_use_case,
        search_token=payload.search_token or None,
        search_snapshot=payload.search_snapshot,
    )
