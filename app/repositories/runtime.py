from __future__ import annotations

from sqlalchemy import text

from core.cache import TTLCache
from core.config import settings
from core.db import get_connection


_schema_cache = TTLCache(settings.query_schema_cache_seconds)


def table_exists(table_name: str) -> bool:
    cache_key = f"table:{table_name}"
    cached = _schema_cache.get(cache_key)
    if cached is not None:
        return bool(cached)

    sql = """
    SELECT 1
    FROM information_schema.tables
    WHERE table_schema = :schema_name
      AND table_name = :table_name
    LIMIT 1
    """
    with get_connection() as connection:
        row = connection.execute(
            text(sql),
            {"schema_name": settings.db_name, "table_name": table_name},
        ).first()
    return bool(_schema_cache.set(cache_key, row is not None))


def column_exists(table_name: str, column_name: str) -> bool:
    cache_key = f"column:{table_name}:{column_name}"
    cached = _schema_cache.get(cache_key)
    if cached is not None:
        return bool(cached)

    sql = """
    SELECT 1
    FROM information_schema.columns
    WHERE table_schema = :schema_name
      AND table_name = :table_name
      AND column_name = :column_name
    LIMIT 1
    """
    with get_connection() as connection:
        row = connection.execute(
            text(sql),
            {
                "schema_name": settings.db_name,
                "table_name": table_name,
                "column_name": column_name,
            },
        ).first()
    return bool(_schema_cache.set(cache_key, row is not None))


def load_runtime_schema() -> dict[str, object]:
    cached = _schema_cache.get("runtime")
    if cached is not None:
        return cached

    source_table = settings.source_table if table_exists(settings.source_table) else "emails"
    search_index_table = settings.search_index_table
    schema = {
        "source_table": source_table,
        "search_index_table": search_index_table,
        "has_search_index": table_exists(search_index_table),
        "has_verification_jobs": table_exists("email_verification_jobs"),
        "has_email_suppressions": table_exists("email_suppressions"),
        "has_suppressed_emails": table_exists("suppressed_emails"),
        "has_contact_suppressions": table_exists("contact_suppressions"),
        "has_materialized_overview": table_exists("prospect_dashboard_dataset_stats")
        and table_exists("prospect_dashboard_dataset_breakdowns"),
        "has_search_logs": table_exists("prospect_dashboard_search_logs"),
        "has_profile_views": table_exists("prospect_dashboard_profile_views"),
        "has_facet_cache": table_exists("search_facet_cache"),
        "has_suggest_titles": table_exists("suggest_titles"),
        "has_suggest_companies": table_exists("suggest_companies"),
        "has_suggest_cities": table_exists("suggest_cities"),
        "has_suggest_sources": table_exists("suggest_sources"),
        "search_index_columns": {
            column: column_exists(search_index_table, column)
            for column in (
                "postal_code_norm",
                "company_size_norm",
                "employee_count",
                "homeowner_status_norm",
                "last_verified_at",
                "last_updated_at",
                "updated_at",
            )
        },
        "source_columns": {
            column: column_exists(source_table, column)
            for column in (
                "Zip",
                "ZIP",
                "Postal_Code",
                "postal_code",
                "Company_Size",
                "Employee_Count",
                "Employees",
                "Homeowner_Status",
                "last_verified_at",
                "last_updated_at",
                "updated_at",
            )
        },
    }
    return _schema_cache.set("runtime", schema)


def reset_runtime_cache() -> None:
    _schema_cache.clear()
