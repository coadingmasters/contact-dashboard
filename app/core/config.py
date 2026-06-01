from __future__ import annotations

import os
from dataclasses import dataclass

from utils.text import sanitize_identifier


def env_flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    db_host: str = os.getenv("DB_HOST", "host.docker.internal")
    db_port: int = int(os.getenv("DB_PORT", "3306"))
    db_user: str = os.getenv("DB_USER", "verifier_app")
    db_password: str = os.getenv("DB_PASSWORD", "Talha123!")
    db_name: str = os.getenv("DB_NAME", "totaldata")
    page_size: int = max(10, min(int(os.getenv("DASHBOARD_PAGE_SIZE", "10")), 100))
    default_limit: int = max(10, min(int(os.getenv("DASHBOARD_DEFAULT_LIMIT", "10")), 100))
    max_limit: int = max(10, min(int(os.getenv("DASHBOARD_MAX_LIMIT", "50")), 200))
    max_export_rows: int = max(100, min(int(os.getenv("DASHBOARD_MAX_EXPORT_ROWS", "250000")), 500000))
    max_emails_id: int = int(os.getenv("DASHBOARD_MAX_ID", "0"))
    overview_cache_seconds: int = max(30, int(os.getenv("DASHBOARD_OVERVIEW_CACHE_SECONDS", "300")))
    facets_cache_seconds: int = max(15, int(os.getenv("DASHBOARD_FACETS_CACHE_SECONDS", "120")))
    suggestions_cache_seconds: int = max(15, int(os.getenv("DASHBOARD_SUGGESTIONS_CACHE_SECONDS", "300")))
    search_cache_seconds: int = max(10, int(os.getenv("DASHBOARD_SEARCH_CACHE_SECONDS", "45")))
    query_schema_cache_seconds: int = max(15, int(os.getenv("DASHBOARD_SCHEMA_CACHE_SECONDS", "60")))
    search_v2_enabled: bool = env_flag("SEARCH_V2_ENABLED", True)
    opensearch_enabled: bool = env_flag("OPENSEARCH_ENABLED", False)
    opensearch_url: str = os.getenv("OPENSEARCH_URL", "http://127.0.0.1:9200").rstrip("/")
    opensearch_index: str = os.getenv("OPENSEARCH_INDEX", "contact_dashboard_contacts").strip()
    opensearch_timeout_ms: int = max(100, int(os.getenv("OPENSEARCH_TIMEOUT_MS", "900")))
    suggest_v2_enabled: bool = env_flag("SUGGEST_V2_ENABLED", True)
    facets_async_enabled: bool = env_flag("FACETS_ASYNC_ENABLED", True)
    ai_assist_enabled: bool = env_flag("AI_ASSIST_ENABLED", True)
    ai_assist_timeout_ms: int = max(200, int(os.getenv("AI_ASSIST_TIMEOUT_MS", "1500")))
    ai_assist_cache_seconds: int = max(15, int(os.getenv("AI_ASSIST_CACHE_SECONDS", "900")))
    ai_assist_num_predict: int = max(16, int(os.getenv("AI_ASSIST_NUM_PREDICT", "80")))
    ai_assist_num_ctx: int = max(512, int(os.getenv("AI_ASSIST_NUM_CTX", "1536")))
    ai_assist_keep_alive: str = os.getenv("AI_ASSIST_KEEP_ALIVE", "30m")
    ai_assist_warmup_enabled: bool = env_flag("AI_ASSIST_WARMUP_ENABLED", True)
    auth_enabled: bool = env_flag("DASHBOARD_AUTH_ENABLED", True)
    session_secret: str = os.getenv("DASHBOARD_SESSION_SECRET", "change-me-contact-dashboard-session-secret")
    session_cookie_name: str = os.getenv("DASHBOARD_SESSION_COOKIE_NAME", "contact_dashboard_session")
    session_https_only: bool = env_flag("DASHBOARD_SESSION_HTTPS_ONLY", False)
    admin_email: str = os.getenv("DASHBOARD_ADMIN_EMAIL", "admin@live.skalemail.com").strip().lower()
    admin_password: str = os.getenv("DASHBOARD_ADMIN_PASSWORD", "SkalemailDash!2026")
    db_pool_size: int = max(2, int(os.getenv("DB_POOL_SIZE", "10")))
    db_max_overflow: int = max(0, int(os.getenv("DB_MAX_OVERFLOW", "10")))
    db_pool_recycle_seconds: int = max(60, int(os.getenv("DB_POOL_RECYCLE_SECONDS", "1800")))
    ollama_url: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "gemma4:e2b")
    source_table: str = sanitize_identifier(
        os.getenv("DASHBOARD_SOURCE_TABLE", "emails_with_jobs_20260411"),
        "emails_with_jobs_20260411",
    )
    search_index_table: str = sanitize_identifier(
        os.getenv("CONTACT_SEARCH_INDEX_TABLE", "contact_search_index"),
        "contact_search_index",
    )


settings = Settings()
