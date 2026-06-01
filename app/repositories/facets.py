from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from core.config import settings
from core.db import begin_transaction, fetch_all, fetch_one, get_connection
from repositories.search import resolve_search_scope, search_contacts
from repositories.runtime import load_runtime_schema

_US_STATES = [
    ("AL", "Alabama"),
    ("AK", "Alaska"),
    ("AZ", "Arizona"),
    ("AR", "Arkansas"),
    ("CA", "California"),
    ("CO", "Colorado"),
    ("CT", "Connecticut"),
    ("DE", "Delaware"),
    ("FL", "Florida"),
    ("GA", "Georgia"),
    ("HI", "Hawaii"),
    ("ID", "Idaho"),
    ("IL", "Illinois"),
    ("IN", "Indiana"),
    ("IA", "Iowa"),
    ("KS", "Kansas"),
    ("KY", "Kentucky"),
    ("LA", "Louisiana"),
    ("ME", "Maine"),
    ("MD", "Maryland"),
    ("MA", "Massachusetts"),
    ("MI", "Michigan"),
    ("MN", "Minnesota"),
    ("MS", "Mississippi"),
    ("MO", "Missouri"),
    ("MT", "Montana"),
    ("NE", "Nebraska"),
    ("NV", "Nevada"),
    ("NH", "New Hampshire"),
    ("NJ", "New Jersey"),
    ("NM", "New Mexico"),
    ("NY", "New York"),
    ("NC", "North Carolina"),
    ("ND", "North Dakota"),
    ("OH", "Ohio"),
    ("OK", "Oklahoma"),
    ("OR", "Oregon"),
    ("PA", "Pennsylvania"),
    ("RI", "Rhode Island"),
    ("SC", "South Carolina"),
    ("SD", "South Dakota"),
    ("TN", "Tennessee"),
    ("TX", "Texas"),
    ("UT", "Utah"),
    ("VT", "Vermont"),
    ("VA", "Virginia"),
    ("WA", "Washington"),
    ("WV", "West Virginia"),
    ("WI", "Wisconsin"),
    ("WY", "Wyoming"),
    ("DC", "District of Columbia"),
]


def fetch_cached_facet(cache_key: str) -> dict[str, Any] | None:
    schema = load_runtime_schema()
    if not schema.get("has_facet_cache"):
        return None
    sql = """
    SELECT payload_json
    FROM search_facet_cache
    WHERE cache_key = :cache_key
      AND expires_at > UTC_TIMESTAMP()
    LIMIT 1
    """
    row = fetch_one(sql, {"cache_key": cache_key})
    if not row:
        return None
    payload = row.get("payload_json")
    if isinstance(payload, str):
        return json.loads(payload)
    return payload


def store_cached_facet(cache_key: str, filters: dict[str, Any], payload: dict[str, Any], ttl_seconds: int) -> None:
    schema = load_runtime_schema()
    if not schema.get("has_facet_cache"):
        return
    sql = """
    INSERT INTO search_facet_cache (cache_key, filters_json, payload_json, refreshed_at, expires_at, hit_count)
    VALUES (:cache_key, :filters_json, :payload_json, UTC_TIMESTAMP(), DATE_ADD(UTC_TIMESTAMP(), INTERVAL :ttl_seconds SECOND), 0)
    ON DUPLICATE KEY UPDATE
      filters_json = VALUES(filters_json),
      payload_json = VALUES(payload_json),
      refreshed_at = VALUES(refreshed_at),
      expires_at = VALUES(expires_at)
    """
    with begin_transaction() as connection:
        connection.execute(
            text(sql),
            {
                "cache_key": cache_key,
                "filters_json": json.dumps(filters, separators=(",", ":"), sort_keys=True),
                "payload_json": json.dumps(payload, separators=(",", ":"), sort_keys=True),
                "ttl_seconds": ttl_seconds,
            },
        )


def make_facet_cache_key(section: str, filters: dict[str, Any] | None = None) -> str:
    payload = {"section": section, "filters": filters or {}, "version": 6}
    return hashlib.sha1(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()


def fetch_us_geo_breakdowns(schema: dict[str, Any], limit: int = 10) -> dict[str, list[dict[str, Any]]]:
    if schema.get("has_search_index"):
        source_table = schema["source_table"]
        state_selects = []
        params: dict[str, Any] = {"limit": limit}
        for index, (abbr, state_name) in enumerate(_US_STATES):
            params[f"abbr_{index}"] = abbr.lower()
            params[f"abbr_raw_{index}"] = abbr
            params[f"name_{index}"] = state_name.lower()
            params[f"name_raw_{index}"] = state_name
            state_selects.append(
                f"""
                SELECT :name_raw_{index} AS label, COUNT(*) AS total
                FROM {source_table}
                WHERE Locality IN (:abbr_raw_{index}, :name_raw_{index}, :abbr_{index}, :name_{index})
                """
            )
        state_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT label, total
        FROM (
            {" UNION ALL ".join(state_selects)}
        ) state_counts
        WHERE total > 0
        ORDER BY total DESC, label ASC
        LIMIT :limit
        """
        city_sql = """
        SELECT display_value AS label, doc_count AS total
        FROM suggest_cities
        WHERE COALESCE(display_value, '') <> ''
          AND COALESCE(doc_count, 0) > 0
        ORDER BY popularity_score DESC, doc_count DESC, display_value ASC
        LIMIT :limit
        """
    else:
        source_table = schema["source_table"]
        state_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT COALESCE(NULLIF(TRIM(Region), ''), NULLIF(TRIM(Locality), ''), 'Unknown state') AS label, COUNT(*) AS total
        FROM {source_table}
        WHERE LOWER(COALESCE(Countries, Location, '')) LIKE '%united states%'
          AND COALESCE(NULLIF(TRIM(Region), ''), NULLIF(TRIM(Locality), ''), '') <> ''
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT :limit
        """
        city_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT COALESCE(NULLIF(TRIM(City), ''), 'Unknown city') AS label, COUNT(*) AS total
        FROM {source_table}
        WHERE LOWER(COALESCE(Countries, Location, '')) LIKE '%united states%'
          AND COALESCE(NULLIF(TRIM(City), ''), '') <> ''
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT :limit
        """
        params = {"limit": limit}
    top_states: list[dict[str, Any]] = []
    top_cities: list[dict[str, Any]] = []
    try:
        top_states = [{"label": row["label"], "total": int(row["total"])} for row in fetch_all(state_sql, params)]
    except Exception:
        top_states = []

    try:
        if schema.get("has_suggest_cities"):
            top_cities = [{"label": row["label"], "total": int(row["total"])} for row in fetch_all(city_sql, {"limit": limit})]
        else:
            top_cities = []
        if not top_cities and not schema.get("has_search_index"):
            top_cities = [{"label": row["label"], "total": int(row["total"])} for row in fetch_all(city_sql, params)]
    except Exception:
        top_cities = []
    return {"top_states": top_states, "top_cities": top_cities}


def fetch_materialized_overview() -> dict[str, Any] | None:
    schema = load_runtime_schema()
    if not schema.get("has_materialized_overview"):
        return None

    stats_sql = """
    SELECT
        dataset_contacts,
        contacts_with_email,
        contacts_with_mobile,
        contacts_with_phone,
        contacts_with_any_phone,
        contacts_with_email_and_phone,
        source_backed_contacts,
        company_backed_contacts,
        contacts_with_summary,
        contacts_with_skills,
        verified_contacts
    FROM prospect_dashboard_dataset_stats
    WHERE source_table = :source_table
    LIMIT 1
    """
    stats_row = fetch_one(stats_sql, {"source_table": schema["source_table"]})
    if not stats_row:
        return None

    rows = fetch_all(
        """
        SELECT section_name, label, total
        FROM prospect_dashboard_dataset_breakdowns
        WHERE source_table = :source_table
        ORDER BY section_name ASC, sort_order ASC, label ASC
        """,
        {"source_table": schema["source_table"]},
    )
    buckets: dict[str, list[dict[str, Any]]] = {
        "channel_coverage": [],
        "top_job_titles": [],
        "top_industries": [],
        "top_countries": [],
        "top_states": [],
        "top_cities": [],
        "source_mix": [],
        "verification_status": [],
    }
    for row in rows:
        section_name = str(row.get("section_name") or "").strip()
        if section_name in buckets:
            buckets[section_name].append({"label": row.get("label") or "", "total": int(row.get("total") or 0)})

    geo_breakdowns = fetch_us_geo_breakdowns(schema)

    return {
        "stats": {
            "dataset_contacts": int(stats_row.get("dataset_contacts") or 0),
            "contacts_with_email": int(stats_row.get("contacts_with_email") or 0),
            "contacts_with_mobile": int(stats_row.get("contacts_with_mobile") or 0),
            "contacts_with_phone": int(stats_row.get("contacts_with_phone") or 0),
            "contacts_with_any_phone": int(stats_row.get("contacts_with_any_phone") or 0),
            "contacts_with_email_and_phone": int(stats_row.get("contacts_with_email_and_phone") or 0),
            "source_backed_contacts": int(stats_row.get("source_backed_contacts") or 0),
            "company_backed_contacts": int(stats_row.get("company_backed_contacts") or 0),
            "contacts_with_summary": int(stats_row.get("contacts_with_summary") or 0),
            "contacts_with_skills": int(stats_row.get("contacts_with_skills") or 0),
            "verified_contacts": int(stats_row.get("verified_contacts") or 0),
        },
        **buckets,
        "top_states": buckets["top_states"] or geo_breakdowns["top_states"],
        "top_cities": buckets["top_cities"] or geo_breakdowns["top_cities"],
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
    }


def compute_overview_fallback() -> dict[str, Any]:
    schema = load_runtime_schema()
    source_table = schema["search_index_table"] if schema.get("has_search_index") else schema["source_table"]
    if schema.get("has_search_index"):
        stats_sql = f"""
        SELECT
            COUNT(*) AS dataset_contacts,
            SUM(CASE WHEN has_email = 1 THEN 1 ELSE 0 END) AS contacts_with_email,
            SUM(CASE WHEN has_mobile = 1 THEN 1 ELSE 0 END) AS contacts_with_mobile,
            SUM(CASE WHEN has_phone = 1 THEN 1 ELSE 0 END) AS contacts_with_phone,
            SUM(CASE WHEN has_mobile = 1 OR has_phone = 1 THEN 1 ELSE 0 END) AS contacts_with_any_phone,
            SUM(CASE WHEN has_email = 1 AND (has_mobile = 1 OR has_phone = 1) THEN 1 ELSE 0 END) AS contacts_with_email_and_phone,
            SUM(CASE WHEN COALESCE(NULLIF(source, ''), '') <> '' THEN 1 ELSE 0 END) AS source_backed_contacts,
            SUM(CASE WHEN COALESCE(NULLIF(company_name, ''), '') <> '' THEN 1 ELSE 0 END) AS company_backed_contacts,
            0 AS contacts_with_summary,
            0 AS contacts_with_skills,
            SUM(CASE WHEN verification_status = 'valid' THEN 1 ELSE 0 END) AS verified_contacts
        FROM {source_table}
        """
        channel_sql = f"""
        SELECT label, total
        FROM (
            SELECT 'With Email' AS label, COUNT(*) AS total FROM {source_table} WHERE has_email = 1
            UNION ALL
            SELECT 'With Mobile' AS label, COUNT(*) AS total FROM {source_table} WHERE has_mobile = 1
            UNION ALL
            SELECT 'With Phone Number' AS label, COUNT(*) AS total FROM {source_table} WHERE has_phone = 1
            UNION ALL
            SELECT 'Email + Phone' AS label, COUNT(*) AS total FROM {source_table} WHERE has_email = 1 AND (has_mobile = 1 OR has_phone = 1)
            UNION ALL
            SELECT 'No Phone' AS label, COUNT(*) AS total FROM {source_table} WHERE has_mobile = 0 AND has_phone = 0
        ) coverage
        ORDER BY total DESC, label ASC
        """
        top_title_sql = f"SELECT COALESCE(NULLIF(job_title, ''), 'Unknown title') AS label, COUNT(*) AS total FROM {source_table} GROUP BY label ORDER BY total DESC, label ASC LIMIT 10"
        top_industry_sql = f"SELECT COALESCE(NULLIF(industry, ''), 'Unknown industry') AS label, COUNT(*) AS total FROM {source_table} GROUP BY label ORDER BY total DESC, label ASC LIMIT 10"
        top_country_sql = f"SELECT COALESCE(NULLIF(country, ''), 'Unknown country') AS label, COUNT(*) AS total FROM {source_table} GROUP BY label ORDER BY total DESC, label ASC LIMIT 10"
        source_mix_sql = f"SELECT COALESCE(NULLIF(source, ''), 'Unknown source') AS label, COUNT(*) AS total FROM {source_table} GROUP BY label ORDER BY total DESC, label ASC LIMIT 10"
        verification_sql = f"SELECT COALESCE(NULLIF(verification_status, ''), 'unverified') AS label, COUNT(*) AS total FROM {source_table} GROUP BY label ORDER BY total DESC, label ASC LIMIT 10"
    else:
        stats_sql = f"""
        SELECT
            COUNT(*) AS dataset_contacts,
            SUM(CASE WHEN COALESCE(TRIM(Emails), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_email,
            SUM(CASE WHEN COALESCE(TRIM(Mobile), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_mobile,
            SUM(CASE WHEN COALESCE(TRIM(Phone_numbers), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_phone,
            SUM(CASE WHEN COALESCE(TRIM(Mobile), '') <> '' OR COALESCE(TRIM(Phone_numbers), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_any_phone,
            SUM(CASE WHEN COALESCE(TRIM(Emails), '') <> '' AND (COALESCE(TRIM(Mobile), '') <> '' OR COALESCE(TRIM(Phone_numbers), '') <> '') THEN 1 ELSE 0 END) AS contacts_with_email_and_phone,
            SUM(CASE WHEN COALESCE(TRIM(source), '') <> '' THEN 1 ELSE 0 END) AS source_backed_contacts,
            SUM(CASE WHEN COALESCE(TRIM(Company_Name), '') <> '' THEN 1 ELSE 0 END) AS company_backed_contacts,
            SUM(CASE WHEN COALESCE(TRIM(Summary), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_summary,
            SUM(CASE WHEN COALESCE(TRIM(Skills), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_skills,
            0 AS verified_contacts
        FROM {source_table}
        """
        channel_sql = f"""
        SELECT label, total
        FROM (
            SELECT 'With Email' AS label, COUNT(*) AS total FROM {source_table} WHERE COALESCE(TRIM(Emails), '') <> ''
            UNION ALL
            SELECT 'With Mobile' AS label, COUNT(*) AS total FROM {source_table} WHERE COALESCE(TRIM(Mobile), '') <> ''
            UNION ALL
            SELECT 'With Phone Number' AS label, COUNT(*) AS total FROM {source_table} WHERE COALESCE(TRIM(Phone_numbers), '') <> ''
            UNION ALL
            SELECT 'Email + Phone' AS label, COUNT(*) AS total FROM {source_table} WHERE COALESCE(TRIM(Emails), '') <> '' AND (COALESCE(TRIM(Mobile), '') <> '' OR COALESCE(TRIM(Phone_numbers), '') <> '')
            UNION ALL
            SELECT 'No Phone' AS label, COUNT(*) AS total FROM {source_table} WHERE COALESCE(TRIM(Mobile), '') = '' AND COALESCE(TRIM(Phone_numbers), '') = ''
        ) coverage
        ORDER BY total DESC, label ASC
        """
        top_title_sql = f"SELECT COALESCE(NULLIF(TRIM(Job_title), ''), 'Unknown title') AS label, COUNT(*) AS total FROM {source_table} GROUP BY label ORDER BY total DESC, label ASC LIMIT 10"
        top_industry_sql = f"SELECT COALESCE(NULLIF(TRIM(Industry), ''), NULLIF(TRIM(Company_Industry), ''), 'Unknown industry') AS label, COUNT(*) AS total FROM {source_table} GROUP BY label ORDER BY total DESC, label ASC LIMIT 10"
        top_country_sql = f"SELECT COALESCE(NULLIF(TRIM(Countries), ''), 'Unknown country') AS label, COUNT(*) AS total FROM {source_table} GROUP BY label ORDER BY total DESC, label ASC LIMIT 10"
        source_mix_sql = f"SELECT COALESCE(NULLIF(TRIM(source), ''), 'Unknown source') AS label, COUNT(*) AS total FROM {source_table} GROUP BY label ORDER BY total DESC, label ASC LIMIT 10"
        verification_sql = "SELECT 'unverified' AS label, 0 AS total LIMIT 0"

    with get_connection() as connection:
        stats = dict(connection.execute(text(stats_sql)).mappings().first() or {})
        channel = [dict(row) for row in connection.execute(text(channel_sql)).mappings().all()]
        top_titles = [dict(row) for row in connection.execute(text(top_title_sql)).mappings().all()]
        top_industries = [dict(row) for row in connection.execute(text(top_industry_sql)).mappings().all()]
        top_countries = [dict(row) for row in connection.execute(text(top_country_sql)).mappings().all()]
        source_mix = [dict(row) for row in connection.execute(text(source_mix_sql)).mappings().all()]
        verification = [dict(row) for row in connection.execute(text(verification_sql)).mappings().all()]
    geo_breakdowns = fetch_us_geo_breakdowns(schema)

    return {
        "stats": {key: int(value or 0) for key, value in stats.items()},
        "channel_coverage": [{"label": row["label"], "total": int(row["total"])} for row in channel],
        "top_job_titles": [{"label": row["label"], "total": int(row["total"])} for row in top_titles],
        "top_industries": [{"label": row["label"], "total": int(row["total"])} for row in top_industries],
        "top_countries": [{"label": row["label"], "total": int(row["total"])} for row in top_countries],
        "top_states": geo_breakdowns["top_states"],
        "top_cities": geo_breakdowns["top_cities"],
        "source_mix": [{"label": row["label"], "total": int(row["total"])} for row in source_mix],
        "verification_status": [{"label": row["label"], "total": int(row["total"])} for row in verification],
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
    }


def compute_search_overview(filters: dict[str, Any]) -> dict[str, Any]:
    scope = resolve_search_scope({key: str(value or "") for key, value in filters.items() if value is not None})
    where_sql = scope["where_sql"]
    params = dict(scope["params"])
    mode = scope["mode"]

    sample_limit = max(settings.default_limit, min(settings.max_limit, 25))
    sample_payload = search_contacts(filters, None, sample_limit)
    sample_rows = sample_payload.get("results", [])

    def count_if(predicate: Any) -> int:
        return sum(1 for row in sample_rows if predicate(row))

    def ranked(rows: list[dict[str, Any]], field: str, fallback: str) -> list[dict[str, Any]]:
        buckets: dict[str, int] = {}
        for row in rows:
            label = str(row.get(field) or fallback).strip() or fallback
            buckets[label] = buckets.get(label, 0) + 1
        return [
            {"label": label, "total": total}
            for label, total in sorted(buckets.items(), key=lambda item: (-item[1], item[0]))[:8]
        ]

    sample_email_and_phone = count_if(
        lambda row: str(row.get("email") or "").strip() != "" and str(row.get("phone") or "").strip() != ""
    )
    sample_contacts_with_email = count_if(lambda row: str(row.get("email") or "").strip() != "")
    sample_contacts_with_phone = count_if(lambda row: str(row.get("phone") or "").strip() != "")
    sample_total = max(len(sample_rows), 1)

    def estimate_total_count(sample_count: int, total_matches: int) -> int:
        if total_matches <= 0:
            return sample_count
        return max(int(round((sample_count / sample_total) * total_matches)), sample_count)

    def estimated_ranked(total_matches: int, field: str, fallback: str) -> list[dict[str, Any]]:
        output = []
        for row in ranked(sample_rows, field, fallback):
            output.append({"label": row["label"], "total": estimate_total_count(int(row["total"]), total_matches)})
        return output

    def sampled_channel_coverage(total_matches: int) -> list[dict[str, Any]]:
        channel_coverage = [
            {"label": "Email + Phone", "total": sample_email_and_phone},
            {"label": "Email Only", "total": max(sample_contacts_with_email - sample_email_and_phone, 0)},
            {"label": "Phone Only", "total": max(sample_contacts_with_phone - sample_email_and_phone, 0)},
            {
                "label": "No Direct Contact",
                "total": max(
                    len(sample_rows) - sample_contacts_with_email - sample_contacts_with_phone + sample_email_and_phone,
                    0,
                ),
            },
        ]
        return [
            {"label": row["label"], "total": estimate_total_count(int(row["total"]), total_matches)}
            for row in channel_coverage
        ]

    def sampled_overview(total_matches: int, note: str, stats_mode: str) -> dict[str, Any]:
        return {
            "stats": {
                "total_matches": total_matches,
                "contacts_with_email": estimate_total_count(sample_contacts_with_email, total_matches),
                "contacts_with_mobile": 0,
                "contacts_with_phone": estimate_total_count(sample_contacts_with_phone, total_matches),
                "contacts_with_any_phone": estimate_total_count(sample_contacts_with_phone, total_matches),
                "contacts_with_email_and_phone": estimate_total_count(sample_email_and_phone, total_matches),
                "company_backed_contacts": estimate_total_count(
                    count_if(lambda row: str(row.get("company") or "").strip() not in {"", "Independent"}),
                    total_matches,
                ),
                "source_backed_contacts": estimate_total_count(
                    count_if(lambda row: str(row.get("source") or "").strip() != ""),
                    total_matches,
                ),
                "verified_contacts": 0,
            },
            "top_job_titles": estimated_ranked(total_matches, "job_title", "Unknown title"),
            "top_countries": estimated_ranked(total_matches, "countries", "Unknown country"),
            "top_states": [],
            "top_cities": estimated_ranked(total_matches, "city", "Unknown city"),
            "top_industries": estimated_ranked(total_matches, "industry", "Unknown industry"),
            "source_mix": estimated_ranked(total_matches, "source", "Unknown source"),
            "filters": filters,
            "search_mode": mode,
            "stats_mode": stats_mode,
            "channel_coverage": sampled_channel_coverage(total_matches),
            "stats_note": note,
            "refreshed_at": datetime.now(timezone.utc).isoformat(),
        }

    if mode == "search_index":
        source_table = scope["table_name"]
        count_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT COUNT(*) AS total_matches
        FROM {source_table} i
        {where_sql}
        """
        stats_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT
            COUNT(*) AS total_matches,
            SUM(CASE WHEN has_email = 1 THEN 1 ELSE 0 END) AS contacts_with_email,
            SUM(CASE WHEN has_mobile = 1 THEN 1 ELSE 0 END) AS contacts_with_mobile,
            SUM(CASE WHEN has_phone = 1 THEN 1 ELSE 0 END) AS contacts_with_phone,
            SUM(CASE WHEN has_mobile = 1 OR has_phone = 1 THEN 1 ELSE 0 END) AS contacts_with_any_phone,
            SUM(CASE WHEN has_email = 1 AND (has_mobile = 1 OR has_phone = 1) THEN 1 ELSE 0 END) AS contacts_with_email_and_phone,
            SUM(CASE WHEN COALESCE(NULLIF(company_name, ''), '') <> '' THEN 1 ELSE 0 END) AS company_backed_contacts,
            SUM(CASE WHEN COALESCE(NULLIF(source, ''), '') <> '' THEN 1 ELSE 0 END) AS source_backed_contacts,
            SUM(CASE WHEN COALESCE(NULLIF(verification_status, ''), 'unverified') = 'valid' THEN 1 ELSE 0 END) AS verified_contacts
        FROM {source_table} i
        {where_sql}
        """
        top_titles_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT COALESCE(NULLIF(job_title, ''), 'Unknown title') AS label, COUNT(*) AS total
        FROM {source_table} i
        {where_sql}
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 8
        """
        top_countries_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT COALESCE(NULLIF(country, ''), 'Unknown country') AS label, COUNT(*) AS total
        FROM {source_table} i
        {where_sql}
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 8
        """
        us_where_sql = f"{where_sql} AND i.country_norm = 'united states'" if where_sql else "WHERE i.country_norm = 'united states'"
        top_states_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT COALESCE(NULLIF(region, ''), NULLIF(region_norm, ''), 'Unknown state') AS label, COUNT(*) AS total
        FROM {source_table} i
        {us_where_sql}
          AND COALESCE(NULLIF(region_norm, ''), '') <> ''
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 8
        """
        top_cities_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT COALESCE(NULLIF(city, ''), NULLIF(city_norm, ''), 'Unknown city') AS label, COUNT(*) AS total
        FROM {source_table} i
        {us_where_sql}
          AND COALESCE(NULLIF(city_norm, ''), '') <> ''
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 8
        """
        top_industries_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT COALESCE(NULLIF(industry, ''), 'Unknown industry') AS label, COUNT(*) AS total
        FROM {source_table} i
        {where_sql}
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 8
        """
        source_mix_sql = f"""
        SET STATEMENT max_statement_time=8 FOR
        SELECT COALESCE(NULLIF(source, ''), 'Unknown source') AS label, COUNT(*) AS total
        FROM {source_table} i
        {where_sql}
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 8
        """
        exact_total = 0
        try:
            count_row = fetch_one(count_sql, params) or {}
            exact_total = int(count_row.get("total_matches") or 0)
        except Exception:
            exact_total = 0

        if exact_total <= 0:
            return sampled_overview(
                len(sample_rows),
                f"Stats below reflect the {len(sample_rows)} matched records currently loaded.",
                "visible_results",
            )

        try:
            stats = fetch_one(stats_sql, params) or {}
            top_titles = fetch_all(top_titles_sql, params)
            top_countries = fetch_all(top_countries_sql, params)
            top_states = fetch_all(top_states_sql, params)
            top_cities = fetch_all(top_cities_sql, params)
            top_industries = fetch_all(top_industries_sql, params)
            source_mix = fetch_all(source_mix_sql, params)
            return {
                "stats": {key: int(value or 0) for key, value in stats.items()},
                "top_job_titles": [{"label": row["label"], "total": int(row["total"])} for row in top_titles],
                "top_countries": [{"label": row["label"], "total": int(row["total"])} for row in top_countries],
                "top_states": [{"label": row["label"], "total": int(row["total"])} for row in top_states],
                "top_cities": [{"label": row["label"], "total": int(row["total"])} for row in top_cities],
                "top_industries": [{"label": row["label"], "total": int(row["total"])} for row in top_industries],
                "source_mix": [{"label": row["label"], "total": int(row["total"])} for row in source_mix],
                "filters": filters,
                "search_mode": mode,
                "stats_mode": "matched_total_exact",
                "stats_note": f"Summary totals and breakdowns are counted from the indexed matched set of {exact_total:,} records.",
                "refreshed_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception:
            return sampled_overview(
                exact_total,
                f"Total matching rows are counted exactly at {exact_total:,}; breakdowns below are sampled from indexed results for a faster response.",
                "matched_total_exact_sampled_breakdowns",
            )
    else:
        has_more_matches = bool(sample_payload.get("has_more"))

        explain_sql = f"EXPLAIN SELECT e.id FROM {scope['table_name']} e {where_sql}"
        estimated_total = 0
        with get_connection() as connection:
            explain_rows = [dict(row) for row in connection.execute(text(explain_sql), params).mappings().all()]
        for row in explain_rows:
            try:
                estimated_total += int(float(row.get("rows") or 0) * float(row.get("filtered") or 100) / 100)
            except Exception:
                continue

        counted_total = 0
        if estimated_total <= 0 and sample_rows and has_more_matches:
            count_sql = f"""
            SET STATEMENT max_statement_time=8 FOR
            SELECT COUNT(*) AS total_matches
            FROM {scope['table_name']} e
            {where_sql}
            """
            try:
                counted_row = fetch_one(count_sql, params) or {}
                counted_total = int(counted_row.get("total_matches") or 0)
            except Exception:
                counted_total = 0

        if counted_total > 0:
            estimated_total = counted_total
            return sampled_overview(
                counted_total,
                f"Showing 10 records in the table. Total matching rows are counted exactly at {counted_total:,}; composition below is sampled while legacy search remains active.",
                "matched_total_counted",
            )

        if estimated_total > 0:
            return sampled_overview(
                estimated_total,
                f"Showing 10 records in the table. Summary totals are estimated for the full matched set of {estimated_total:,} records while legacy search remains active.",
                "matched_total_estimated",
            )

        return sampled_overview(
            len(sample_rows),
            f"Stats below reflect the {len(sample_rows)} matched records currently loaded.",
            "visible_results",
        )
