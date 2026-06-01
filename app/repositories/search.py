from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import text

from core.config import settings
from core.db import fetch_all, get_connection
from repositories import opensearch_search
from repositories.runtime import load_runtime_schema
from utils.cursor import decode_cursor, encode_cursor
from utils.text import build_fulltext_boolean_query, is_country_location_value


def _list_filter(filters: dict[str, Any], key: str) -> list[str]:
    value = filters.get(key)
    if isinstance(value, list):
        return [str(item).strip().lower() for item in value if str(item).strip()]
    if value:
        return [str(value).strip().lower()]
    return []


def _company_size_condition(column_sql: str, value: str, param_name: str, params: dict[str, Any]) -> str:
    normalized = value.strip().lower()
    ranges = {
        "very small": (0, 10),
        "very_small": (0, 10),
        "small": (1, 50),
        "medium": (51, 250),
        "mid market": (51, 1000),
        "mid_market": (51, 1000),
        "large": (251, 100000000),
        "enterprise": (1001, 100000000),
    }
    if normalized in ranges:
        low, high = ranges[normalized]
        params[f"{param_name}_low"] = low
        params[f"{param_name}_high"] = high
        return f"({column_sql} BETWEEN :{param_name}_low AND :{param_name}_high)"
    params[param_name] = normalized
    return f"LOWER({column_sql}) LIKE :{param_name}"


def _add_suppression_filters(
    clauses: list[str],
    params: dict[str, Any],
    filters: dict[str, Any],
    email_sql: str,
    contact_id_sql: str,
    status_sql: str,
    schema: dict[str, Any],
) -> None:
    statuses = sorted(set(_list_filter(filters, "exclude_status")))
    if statuses:
        status_params = []
        for index, status in enumerate(statuses):
            param_name = f"excluded_status_{index}"
            params[param_name] = status
            status_params.append(f":{param_name}")
        clauses.append(f"LOWER(COALESCE({status_sql}, '')) NOT IN ({', '.join(status_params)})")

    if not filters.get("apply_suppression", True):
        return

    clauses.append(f"COALESCE(TRIM({email_sql}), '') <> ''")
    if schema.get("has_email_suppressions"):
        clauses.append(
            f"NOT EXISTS (SELECT 1 FROM email_suppressions s WHERE LOWER(s.email) = LOWER({email_sql}) LIMIT 1)"
        )
    if schema.get("has_suppressed_emails"):
        clauses.append(
            f"NOT EXISTS (SELECT 1 FROM suppressed_emails s WHERE LOWER(s.email) = LOWER({email_sql}) LIMIT 1)"
        )
    if schema.get("has_contact_suppressions"):
        clauses.append(
            f"NOT EXISTS (SELECT 1 FROM contact_suppressions s WHERE s.contact_id = {contact_id_sql} LIMIT 1)"
        )


def _add_common_exclusions(
    clauses: list[str],
    params: dict[str, Any],
    filters: dict[str, Any],
    field_sql: dict[str, str],
) -> None:
    text_fields = [
        field_sql["profession"],
        field_sql["industry"],
        field_sql["company"],
        field_sql["source"],
    ]
    for index, term in enumerate(_list_filter(filters, "exclude_terms")):
        param_name = f"exclude_term_{index}"
        params[param_name] = f"%{term}%"
        clauses.append("(" + " AND ".join(f"LOWER(COALESCE({field}, '')) NOT LIKE :{param_name}" for field in text_fields) + ")")

    for key, field in (
        ("exclude_profession", field_sql["profession"]),
        ("exclude_industry", field_sql["industry"]),
        ("exclude_company", field_sql["company"]),
    ):
        for index, term in enumerate(_list_filter(filters, key)):
            param_name = f"{key}_{index}"
            params[param_name] = f"%{term}%"
            clauses.append(f"LOWER(COALESCE({field}, '')) NOT LIKE :{param_name}")

    for index, domain in enumerate(_list_filter(filters, "exclude_email_domain")):
        param_name = f"exclude_email_domain_{index}"
        params[param_name] = domain.lstrip("@")
        clauses.append(f"LOWER(COALESCE({field_sql['email_domain']}, '')) <> :{param_name}")


def _v2_where(filters: dict[str, str], cursor: Optional[str]) -> tuple[str, dict[str, Any]]:
    schema = load_runtime_schema()
    index_columns = schema.get("search_index_columns") or {}
    clauses = []
    params: dict[str, Any] = {}

    if filters.get("general_term"):
        boolean_query = build_fulltext_boolean_query(filters["general_term"])
        if boolean_query:
            clauses.append("MATCH(i.search_text) AGAINST (:general_query IN BOOLEAN MODE)")
            params["general_query"] = boolean_query

    if filters.get("profession"):
        clauses.append("i.job_title_norm LIKE :profession_prefix")
        params["profession_prefix"] = f"{filters['profession']}%"
    if filters.get("industry"):
        clauses.append("i.industry_norm LIKE :industry_prefix")
        params["industry_prefix"] = f"{filters['industry']}%"
    if filters.get("location"):
        params["location_eq"] = filters["location"]
        if is_country_location_value(filters["location"]):
            clauses.append("i.country_norm = :location_eq")
        else:
            clauses.append(
                "(i.country_norm = :location_eq OR i.city_norm LIKE :location_prefix OR i.region_norm LIKE :location_prefix)"
            )
            params["location_prefix"] = f"{filters['location']}%"
    if filters.get("email_domain"):
        clauses.append("i.email_domain = :email_domain")
        params["email_domain"] = filters["email_domain"]
    if filters.get("company"):
        clauses.append("i.company_name_norm LIKE :company_prefix")
        params["company_prefix"] = f"{filters['company']}%"
    if filters.get("source"):
        clauses.append("i.source_norm = :source")
        params["source"] = filters["source"]
    if filters.get("contactability"):
        contactability = str(filters["contactability"])
        if contactability == "with_email":
            clauses.append("i.has_email = 1")
        elif contactability == "with_phone":
            clauses.append("(i.has_mobile = 1 OR i.has_phone = 1)")
        elif contactability in {"email_phone", "email_and_phone", "email___phone"}:
            clauses.append("i.has_email = 1 AND (i.has_mobile = 1 OR i.has_phone = 1)")
        elif contactability == "no_phone":
            clauses.append("i.has_mobile = 0 AND i.has_phone = 0")
        elif contactability == "with_mobile":
            clauses.append("i.has_mobile = 1")
        elif contactability == "with_phone_number":
            clauses.append("i.has_phone = 1")
        elif contactability == "company_backed":
            clauses.append("COALESCE(NULLIF(i.company_name, ''), '') <> ''")
        elif contactability == "source_backed":
            clauses.append("COALESCE(NULLIF(i.source, ''), '') <> ''")
    if filters.get("city"):
        clauses.append("i.city_norm LIKE :city_prefix")
        params["city_prefix"] = f"{filters['city']}%"
    if filters.get("state"):
        clauses.append("i.region_norm LIKE :state_prefix")
        params["state_prefix"] = f"{filters['state']}%"
    if filters.get("zip_code") and index_columns.get("postal_code_norm"):
        clauses.append("i.postal_code_norm LIKE :zip_code_prefix")
        params["zip_code_prefix"] = f"{filters['zip_code']}%"
    if filters.get("company_size"):
        if index_columns.get("employee_count"):
            clauses.append(_company_size_condition("i.employee_count", str(filters["company_size"]), "company_size", params))
        elif index_columns.get("company_size_norm"):
            clauses.append(_company_size_condition("i.company_size_norm", str(filters["company_size"]), "company_size", params))
    if filters.get("homeowner_status") and index_columns.get("homeowner_status_norm"):
        clauses.append("i.homeowner_status_norm = :homeowner_status")
        params["homeowner_status"] = filters["homeowner_status"]
    if filters.get("last_verified_after") and index_columns.get("last_verified_at"):
        clauses.append("i.last_verified_at >= :last_verified_after")
        params["last_verified_after"] = filters["last_verified_after"]
    if filters.get("last_updated_after"):
        if index_columns.get("last_updated_at"):
            clauses.append("i.last_updated_at >= :last_updated_after")
            params["last_updated_after"] = filters["last_updated_after"]
        elif index_columns.get("updated_at"):
            clauses.append("i.updated_at >= :last_updated_after")
            params["last_updated_after"] = filters["last_updated_after"]
    for index, size in enumerate(_list_filter(filters, "exclude_company_size")):
        if index_columns.get("employee_count"):
            clauses.append(f"NOT {_company_size_condition('i.employee_count', size, f'exclude_company_size_{index}', params)}")
        elif index_columns.get("company_size_norm"):
            clauses.append(f"NOT {_company_size_condition('i.company_size_norm', size, f'exclude_company_size_{index}', params)}")

    _add_common_exclusions(
        clauses,
        params,
        filters,
        {
            "profession": "i.job_title_norm",
            "industry": "i.industry_norm",
            "company": "i.company_name_norm",
            "source": "i.source_norm",
            "email_domain": "i.email_domain",
        },
    )
    _add_suppression_filters(
        clauses,
        params,
        filters,
        "i.email",
        "i.contact_id",
        "i.verification_status",
        schema,
    )
    if settings.max_emails_id > 0:
        clauses.append("i.contact_id <= :max_emails_id")
        params["max_emails_id"] = settings.max_emails_id

    cursor_payload = decode_cursor(cursor)
    if cursor_payload:
        clauses.append(
            "(i.quality_score < :cursor_score OR (i.quality_score = :cursor_score AND i.contact_id < :cursor_contact_id))"
        )
        params["cursor_score"] = cursor_payload["sort_score"]
        params["cursor_contact_id"] = cursor_payload["contact_id"]

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def _legacy_where(filters: dict[str, str], cursor: Optional[str]) -> tuple[str, dict[str, Any]]:
    schema = load_runtime_schema()
    source_columns = schema.get("source_columns") or {}
    clauses = []
    params: dict[str, Any] = {}

    if filters.get("general_term"):
        clauses.append(
            """
            (
                COALESCE(NULLIF(TRIM(e.Full_name), ''), CONCAT_WS(' ', NULLIF(TRIM(e.First_Name), ''), NULLIF(TRIM(e.Last_Name), ''))) LIKE :general_like
                OR e.Emails LIKE :general_like
                OR e.Company_Name LIKE :general_like
                OR e.Job_title LIKE :general_like
                OR e.Industry LIKE :general_like
                OR e.Company_Industry LIKE :general_like
                OR e.Location LIKE :general_like
                OR e.City LIKE :general_like
                OR e.Countries LIKE :general_like
                OR e.source LIKE :general_like
            )
            """
        )
        params["general_like"] = f"%{filters['general_term']}%"

    if filters.get("profession"):
        clauses.append("e.Job_title LIKE :profession_like")
        params["profession_like"] = f"%{filters['profession']}%"
    if filters.get("industry"):
        clauses.append("(e.Industry LIKE :industry_like OR e.Company_Industry LIKE :industry_like)")
        params["industry_like"] = f"%{filters['industry']}%"
    if filters.get("location"):
        clauses.append("(e.Location LIKE :location_like OR e.City LIKE :location_like OR e.Region LIKE :location_like OR e.Locality LIKE :location_like OR e.Countries LIKE :location_like)")
        params["location_like"] = f"%{filters['location']}%"
    if filters.get("email_domain"):
        clauses.append("LOWER(COALESCE(e.Emails, '')) LIKE :email_domain_like")
        params["email_domain_like"] = f"%@{filters['email_domain']}"
    if filters.get("company"):
        clauses.append("e.Company_Name LIKE :company_like")
        params["company_like"] = f"%{filters['company']}%"
    if filters.get("source"):
        clauses.append("LOWER(COALESCE(e.source, '')) = :source")
        params["source"] = filters["source"]
    if filters.get("contactability"):
        contactability = str(filters["contactability"])
        if contactability == "with_email":
            clauses.append("COALESCE(TRIM(e.Emails), '') <> ''")
        elif contactability == "with_phone":
            clauses.append("(COALESCE(TRIM(e.Mobile), '') <> '' OR COALESCE(TRIM(e.Phone_numbers), '') <> '')")
        elif contactability in {"email_phone", "email_and_phone", "email___phone"}:
            clauses.append("COALESCE(TRIM(e.Emails), '') <> '' AND (COALESCE(TRIM(e.Mobile), '') <> '' OR COALESCE(TRIM(e.Phone_numbers), '') <> '')")
        elif contactability == "no_phone":
            clauses.append("COALESCE(TRIM(e.Mobile), '') = '' AND COALESCE(TRIM(e.Phone_numbers), '') = ''")
        elif contactability == "with_mobile":
            clauses.append("COALESCE(TRIM(e.Mobile), '') <> ''")
        elif contactability == "with_phone_number":
            clauses.append("COALESCE(TRIM(e.Phone_numbers), '') <> ''")
        elif contactability == "company_backed":
            clauses.append("COALESCE(TRIM(e.Company_Name), '') <> ''")
        elif contactability == "source_backed":
            clauses.append("COALESCE(TRIM(e.source), '') <> ''")
    if filters.get("city"):
        clauses.append("e.City LIKE :city_like")
        params["city_like"] = f"%{filters['city']}%"
    if filters.get("state"):
        clauses.append("(e.Region LIKE :state_like OR e.Locality LIKE :state_like)")
        params["state_like"] = f"%{filters['state']}%"
    if filters.get("zip_code"):
        for column in ("Zip", "ZIP", "Postal_Code", "postal_code"):
            if source_columns.get(column):
                clauses.append(f"e.{column} LIKE :zip_code_like")
                params["zip_code_like"] = f"{filters['zip_code']}%"
                break
    if filters.get("company_size"):
        if source_columns.get("Employee_Count"):
            clauses.append(_company_size_condition("e.Employee_Count", str(filters["company_size"]), "company_size", params))
        elif source_columns.get("Employees"):
            clauses.append(_company_size_condition("e.Employees", str(filters["company_size"]), "company_size", params))
        elif source_columns.get("Company_Size"):
            clauses.append(_company_size_condition("e.Company_Size", str(filters["company_size"]), "company_size", params))
    if filters.get("homeowner_status") and source_columns.get("Homeowner_Status"):
        clauses.append("LOWER(e.Homeowner_Status) = :homeowner_status")
        params["homeowner_status"] = filters["homeowner_status"]
    if filters.get("last_verified_after") and source_columns.get("last_verified_at"):
        clauses.append("e.last_verified_at >= :last_verified_after")
        params["last_verified_after"] = filters["last_verified_after"]
    if filters.get("last_updated_after"):
        for column in ("last_updated_at", "updated_at"):
            if source_columns.get(column):
                clauses.append(f"e.{column} >= :last_updated_after")
                params["last_updated_after"] = filters["last_updated_after"]
                break
    for index, size in enumerate(_list_filter(filters, "exclude_company_size")):
        if source_columns.get("Employee_Count"):
            clauses.append(f"NOT {_company_size_condition('e.Employee_Count', size, f'exclude_company_size_{index}', params)}")
        elif source_columns.get("Employees"):
            clauses.append(f"NOT {_company_size_condition('e.Employees', size, f'exclude_company_size_{index}', params)}")
        elif source_columns.get("Company_Size"):
            clauses.append(f"NOT {_company_size_condition('e.Company_Size', size, f'exclude_company_size_{index}', params)}")

    _add_common_exclusions(
        clauses,
        params,
        filters,
        {
            "profession": "e.Job_title",
            "industry": "COALESCE(e.Industry, e.Company_Industry)",
            "company": "e.Company_Name",
            "source": "e.source",
            "email_domain": "SUBSTRING_INDEX(e.Emails, '@', -1)",
        },
    )
    legacy_status_sql = (
        """
        (
            SELECT ev.result_status
            FROM email_verification_jobs ev
            WHERE ev.email = e.Emails
              AND ev.api_status = 'finished'
            ORDER BY ev.id DESC
            LIMIT 1
        )
        """
        if schema.get("has_verification_jobs")
        else "NULL"
    )
    _add_suppression_filters(
        clauses,
        params,
        filters,
        "e.Emails",
        "e.id",
        legacy_status_sql,
        schema,
    )
    if settings.max_emails_id > 0:
        clauses.append("e.id <= :max_emails_id")
        params["max_emails_id"] = settings.max_emails_id

    cursor_payload = decode_cursor(cursor)
    if cursor_payload:
        clauses.append("e.id < :cursor_contact_id")
        params["cursor_contact_id"] = cursor_payload["contact_id"]

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def resolve_search_scope(filters: dict[str, str], cursor: Optional[str] = None) -> dict[str, Any]:
    schema = load_runtime_schema()
    if settings.search_v2_enabled and schema.get("has_search_index"):
        where_sql, params = _v2_where(filters, cursor)
        return {
            "schema": schema,
            "mode": "search_index",
            "where_sql": where_sql,
            "params": params,
            "table_name": schema["search_index_table"],
            "alias": "i",
        }
    where_sql, params = _legacy_where(filters, cursor)
    return {
        "schema": schema,
        "mode": "legacy",
        "where_sql": where_sql,
        "params": params,
        "table_name": schema["source_table"],
        "alias": "e",
    }


def search_contacts(filters: dict[str, str], cursor: Optional[str], limit: int) -> dict[str, Any]:
    opensearch_payload = opensearch_search.search_contacts(filters, cursor, limit)
    if opensearch_payload is not None:
        return opensearch_payload

    scope = resolve_search_scope(filters, cursor)
    schema = scope["schema"]
    limit_plus_one = limit + 1

    if scope["mode"] == "search_index":
        where_sql, params = scope["where_sql"], dict(scope["params"])
        sql = f"""
        SELECT
            i.contact_id AS id,
            i.full_name AS name,
            i.email,
            COALESCE(i.job_title, '') AS job_title,
            COALESCE(i.company_name, '') AS company,
            COALESCE(i.industry, '') AS industry,
            COALESCE(NULLIF(i.city, ''), NULLIF(i.country, ''), 'Unknown location') AS location,
            COALESCE(i.city, '') AS city,
            COALESCE(i.country, '') AS countries,
            COALESCE(i.source, '') AS source,
            '' AS skills,
            '' AS summary,
            '' AS phone,
            COALESCE(i.verification_status, 'unverified') AS email_verification_status,
            COALESCE(i.quality_score, 0) AS contact_score,
            0.0 AS confidence_score,
            '' AS job_category,
            '' AS job_function,
            '' AS job_seniority
        FROM {schema["search_index_table"]} i
        {where_sql}
        ORDER BY i.quality_score DESC, i.contact_id DESC
        LIMIT :limit_plus_one
        """
        params["limit_plus_one"] = limit_plus_one
        rows = fetch_all(sql, params)
        mode = "search_index"
        sort_field = "contact_score"
    else:
        where_sql, params = scope["where_sql"], dict(scope["params"])
        verification_sql = (
            """
            (
                SELECT ev.result_status
                FROM email_verification_jobs ev
                WHERE ev.email = e.Emails
                  AND ev.api_status = 'finished'
                ORDER BY ev.id DESC
                LIMIT 1
            ) AS email_verification_status
            """
            if schema.get("has_verification_jobs")
            else "'unverified' AS email_verification_status"
        )
        sql = f"""
        SELECT
            e.id AS id,
            COALESCE(NULLIF(TRIM(e.Full_name), ''), CONCAT_WS(' ', NULLIF(TRIM(e.First_Name), ''), NULLIF(TRIM(e.Last_Name), '')), 'Unnamed contact') AS name,
            COALESCE(TRIM(e.Emails), '') AS email,
            COALESCE(TRIM(e.Job_title), '') AS job_title,
            COALESCE(TRIM(e.Company_Name), '') AS company,
            COALESCE(TRIM(e.Industry), TRIM(e.Company_Industry), '') AS industry,
            COALESCE(NULLIF(TRIM(e.Location), ''), NULLIF(TRIM(e.City), ''), NULLIF(TRIM(e.Countries), ''), 'Unknown location') AS location,
            COALESCE(TRIM(e.City), '') AS city,
            COALESCE(TRIM(e.Countries), '') AS countries,
            COALESCE(TRIM(e.source), '') AS source,
            COALESCE(TRIM(e.Skills), '') AS skills,
            COALESCE(TRIM(e.Summary), '') AS summary,
            COALESCE(NULLIF(TRIM(e.Mobile), ''), NULLIF(TRIM(e.Phone_numbers), ''), '') AS phone,
            {verification_sql},
            50 AS contact_score,
            0.0 AS confidence_score,
            '' AS job_category,
            '' AS job_function,
            '' AS job_seniority
        FROM {schema["source_table"]} e
        {where_sql}
        ORDER BY e.id DESC
        LIMIT :limit_plus_one
        """
        params["limit_plus_one"] = limit_plus_one
        rows = fetch_all(sql, params)
        mode = "legacy"
        sort_field = "id"

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = None
    if has_more and page_rows:
        last_row = page_rows[-1]
        next_cursor = encode_cursor(int(last_row.get(sort_field) or 0), int(last_row["id"]))

    return {
        "mode": mode,
        "runtime": {
            "source_table": schema["source_table"],
            "search_mode": mode,
            "has_search_index": bool(schema.get("has_search_index")),
        },
        "results": page_rows,
        "next_cursor": next_cursor,
        "has_more": has_more,
    }


def export_contacts(filters: dict[str, str], limit: int) -> list[dict[str, Any]]:
    scope = resolve_search_scope(filters, None)
    schema = scope["schema"]
    if scope["mode"] == "search_index":
        where_sql, params = scope["where_sql"], dict(scope["params"])
        sql = f"""
        SELECT
            i.contact_id AS id,
            i.full_name AS full_name,
            i.email,
            i.job_title,
            i.company_name,
            i.industry,
            COALESCE(i.city, '') AS location,
            COALESCE(i.country, '') AS countries,
            COALESCE(i.source, '') AS source,
            i.quality_score AS normalization_confidence,
            '' AS normalization_status
        FROM {schema["search_index_table"]} i
        {where_sql}
        ORDER BY i.quality_score DESC, i.contact_id DESC
        LIMIT :limit
        """
        params["limit"] = limit
        return fetch_all(sql, params)

    where_sql, params = scope["where_sql"], dict(scope["params"])
    sql = f"""
    SELECT
        e.id AS id,
        COALESCE(NULLIF(TRIM(e.Full_name), ''), CONCAT_WS(' ', NULLIF(TRIM(e.First_Name), ''), NULLIF(TRIM(e.Last_Name), ''))) AS full_name,
        e.Emails AS email,
        e.Job_title AS job_title,
        e.Company_Name AS company_name,
        COALESCE(e.Industry, e.Company_Industry) AS industry,
        e.Location AS location,
        e.Countries AS countries,
        e.source AS source,
        NULL AS normalization_confidence,
        NULL AS normalization_status
    FROM {schema["source_table"]} e
    {where_sql}
    ORDER BY e.id DESC
    LIMIT :limit
    """
    params["limit"] = limit
    return fetch_all(sql, params)
