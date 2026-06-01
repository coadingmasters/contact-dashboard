from __future__ import annotations

from sqlalchemy import text

import json

from core.db import begin_transaction, fetch_all
from repositories.runtime import load_runtime_schema


def ensure_runtime_tables() -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS prospect_dashboard_search_logs (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
            query_text VARCHAR(255) NULL,
            profession_filter VARCHAR(191) NULL,
            industry_filter VARCHAR(191) NULL,
            location_filter VARCHAR(191) NULL,
            email_domain_filter VARCHAR(191) NULL,
            company_filter VARCHAR(191) NULL,
            seniority_filter VARCHAR(100) NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            KEY idx_pdsl_created_at (created_at),
            KEY idx_pdsl_query_text (query_text)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS prospect_dashboard_profile_views (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
            emails_id BIGINT UNSIGNED NOT NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            KEY idx_pdpv_created_at (created_at),
            KEY idx_pdpv_emails_id (emails_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS search_facet_cache (
            cache_key CHAR(40) NOT NULL PRIMARY KEY,
            filters_json JSON NOT NULL,
            payload_json JSON NOT NULL,
            hit_count INT UNSIGNED NOT NULL DEFAULT 0,
            refreshed_at DATETIME NOT NULL,
            expires_at DATETIME NOT NULL,
            KEY idx_expires_at (expires_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
        """
        CREATE TABLE IF NOT EXISTS prospect_dashboard_downloads (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT UNSIGNED NULL,
            user_email VARCHAR(191) NULL,
            filename VARCHAR(255) NOT NULL,
            search_name VARCHAR(255) NULL,
            query_text VARCHAR(255) NULL,
            filters_json JSON NULL,
            row_count INT UNSIGNED NOT NULL DEFAULT 0,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            KEY idx_pdd_user_created (user_id, created_at),
            KEY idx_pdd_created_at (created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """,
    ]
    with begin_transaction() as connection:
        for statement in statements:
            connection.execute(text(statement))


def log_search(filters: dict[str, str]) -> None:
    if not any(filters.get(key) for key in ("query", "profession", "industry", "location", "email_domain", "company", "seniority")):
        return
    sql = """
    INSERT INTO prospect_dashboard_search_logs
        (query_text, profession_filter, industry_filter, location_filter, email_domain_filter, company_filter, seniority_filter)
    VALUES (:query_text, :profession_filter, :industry_filter, :location_filter, :email_domain_filter, :company_filter, :seniority_filter)
    """
    params = {
        "query_text": filters.get("query") or None,
        "profession_filter": filters.get("profession") or None,
        "industry_filter": filters.get("industry") or None,
        "location_filter": filters.get("location") or None,
        "email_domain_filter": filters.get("email_domain") or None,
        "company_filter": filters.get("company") or None,
        "seniority_filter": filters.get("seniority") or None,
    }
    with begin_transaction() as connection:
        connection.execute(text(sql), params)


def log_profile_view(contact_id: int) -> None:
    sql = "INSERT INTO prospect_dashboard_profile_views (emails_id) VALUES (:contact_id)"
    with begin_transaction() as connection:
        connection.execute(text(sql), {"contact_id": contact_id})


def log_download(
    user: dict[str, object],
    filename: str,
    search_name: str,
    filters: dict[str, object],
    row_count: int,
) -> None:
    sql = """
    INSERT INTO prospect_dashboard_downloads
        (user_id, user_email, filename, search_name, query_text, filters_json, row_count)
    VALUES
        (:user_id, :user_email, :filename, :search_name, :query_text, :filters_json, :row_count)
    """
    params = {
        "user_id": int(user.get("id") or 0) or None,
        "user_email": str(user.get("email") or "") or None,
        "filename": filename,
        "search_name": search_name or None,
        "query_text": str(filters.get("query") or "")[:255] or None,
        "filters_json": json.dumps(filters, default=str),
        "row_count": max(0, int(row_count)),
    }
    with begin_transaction() as connection:
        connection.execute(text(sql), params)


def fetch_download_history(user: dict[str, object], limit: int = 100) -> list[dict[str, object]]:
    user_id = int(user.get("id") or 0)
    sql = """
    SELECT id, filename, search_name, query_text, row_count, created_at
    FROM prospect_dashboard_downloads
    WHERE user_id = :user_id
    ORDER BY created_at DESC, id DESC
    LIMIT :limit
    """
    return fetch_all(sql, {"user_id": user_id, "limit": max(1, min(int(limit), 250))})


def fetch_search_trends(limit: int = 6) -> list[dict[str, object]]:
    sql = """
    SELECT query_text AS label, COUNT(*) AS total
    FROM prospect_dashboard_search_logs
    WHERE created_at >= (UTC_TIMESTAMP() - INTERVAL 7 DAY)
      AND COALESCE(TRIM(query_text), '') <> ''
    GROUP BY query_text
    ORDER BY total DESC, query_text ASC
    LIMIT :limit
    """
    return fetch_all(sql, {"limit": limit})


def fetch_most_viewed(limit: int = 6) -> list[dict[str, object]]:
    schema = load_runtime_schema()
    if schema.get("has_search_index"):
        sql = f"""
        SELECT
            i.contact_id AS id,
            COALESCE(NULLIF(i.full_name, ''), 'Unnamed contact') AS label,
            COALESCE(NULLIF(i.job_title, ''), 'Unknown title') AS meta,
            COUNT(*) AS total
        FROM prospect_dashboard_profile_views pv
        INNER JOIN {schema["search_index_table"]} i ON i.contact_id = pv.emails_id
        GROUP BY i.contact_id, label, meta
        ORDER BY total DESC, i.contact_id DESC
        LIMIT :limit
        """
    else:
        sql = f"""
        SELECT
            e.id AS id,
            COALESCE(NULLIF(TRIM(e.Full_name), ''), CONCAT_WS(' ', NULLIF(TRIM(e.First_Name), ''), NULLIF(TRIM(e.Last_Name), '')), 'Unnamed contact') AS label,
            COALESCE(NULLIF(TRIM(e.Job_title), ''), 'Unknown title') AS meta,
            COUNT(*) AS total
        FROM prospect_dashboard_profile_views pv
        INNER JOIN {schema["source_table"]} e ON e.id = pv.emails_id
        GROUP BY e.id, label, meta
        ORDER BY total DESC, e.id DESC
        LIMIT :limit
        """
    return fetch_all(sql, {"limit": limit})
