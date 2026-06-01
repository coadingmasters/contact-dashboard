from __future__ import annotations

import csv
import io
import re

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from presentation.renderers import render_dashboard_page, render_data_sources_page, render_download_history_page
from repositories.events import fetch_download_history, log_download
from services.auth import current_dashboard_user
from services.dashboard import build_dashboard_state
from services.facets import get_overview
from services.query_parser import parse_query_filters
from services.search import export_rows
from utils.search_token import decode_search_token


router = APIRouter()


def _search_name_from_filters(filters: dict[str, object]) -> str:
    query = str(filters.get("query") or "").strip()
    if query:
        return query
    parts = []
    for key in ("profession", "industry", "company", "location", "city", "state", "email_domain", "contactability", "source"):
        value = str(filters.get(key) or "").strip()
        if value:
            parts.append(value.replace("_", " "))
    return " ".join(parts) or "leadmatrix export"


def _csv_filename(search_name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._ -]+", " ", search_name or "").strip().lower()
    slug = re.sub(r"\s+", "-", slug)
    slug = slug.strip("-._")[:120] or "leadmatrix-export"
    return f"{slug}.csv"


def _filters_for_export(
    q: str,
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
    source: str,
    contactability: str,
    show_all: str,
    homeowner_status: str,
    last_verified_after: str,
    last_updated_after: str,
    freshness_days: str,
    exclude_terms: str,
    exclude_profession: str,
    exclude_industry: str,
    exclude_company: str,
    exclude_email_domain: str,
    exclude_company_size: str,
    exclude_status: str,
    apply_suppression: str,
    campaign_use_case: str,
    search_token: str,
) -> dict[str, object]:
    if search_token:
        decoded = decode_search_token(search_token)
        if decoded:
            return decoded
    return parse_query_filters(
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
    )


@router.get("/dashboards", response_class=HTMLResponse)
def dashboards(
    request: Request,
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
) -> str:
    user = current_dashboard_user(request)
    if user is None:
        return RedirectResponse(url="/dashboards/login", status_code=303)
    state_filter = state
    dashboard_state = build_dashboard_state(
        query=q,
        profession=profession,
        industry=industry,
        location=location,
        email_domain=email_domain,
        company=company,
        seniority=seniority,
        city=city,
        state=state_filter,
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
    return render_dashboard_page(
        state=dashboard_state,
        q=q,
        profession=profession,
        industry=industry,
        location=location,
        email_domain=email_domain,
        company=company,
        city=city,
        state_filter=state_filter,
        zip_code=zip_code,
        company_size=company_size,
        source=source,
        contactability=contactability,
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
        current_user_email=str(user.get("email") or ""),
    )


@router.get("/dashboards/downloads", response_class=HTMLResponse)
def dashboard_downloads(request: Request) -> str:
    user = current_dashboard_user(request)
    if user is None:
        return RedirectResponse(url="/dashboards/login", status_code=303)
    downloads = fetch_download_history(user)
    return render_download_history_page(downloads, current_user_email=str(user.get("email") or ""))


@router.get("/dashboards/data-sources", response_class=HTMLResponse)
def dashboard_data_sources(request: Request) -> str:
    user = current_dashboard_user(request)
    if user is None:
        return RedirectResponse(url="/dashboards/login", status_code=303)
    overview = get_overview()
    source_rows = (overview or {}).get("source_mix") or []
    return render_data_sources_page(source_rows, current_user_email=str(user.get("email") or ""))


@router.get("/dashboards/export.csv")
def dashboard_export(
    request: Request,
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
    search_token: str = "",
) -> Response:
    user = current_dashboard_user(request)
    if user is None:
        return RedirectResponse(url="/dashboards/login", status_code=303)
    rows = export_rows(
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
        search_token=search_token or None,
    )
    handle = io.StringIO()
    writer = csv.DictWriter(
        handle,
        fieldnames=[
            "id",
            "full_name",
            "email",
            "job_title",
            "company_name",
            "industry",
            "location",
            "countries",
            "source",
            "normalization_confidence",
            "normalization_status",
        ],
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(row)

    filters = _filters_for_export(
        q,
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
        apply_suppression,
        campaign_use_case,
        search_token,
    )
    search_name = _search_name_from_filters(filters)
    filename = _csv_filename(search_name)
    log_download(user, filename, search_name, filters, len(rows))
    return Response(
        content=handle.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
