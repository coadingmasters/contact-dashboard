import csv
import io
import os
import re
import json
import html
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from urllib import error, request

import httpx
import mysql.connector
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, Response

app = FastAPI(title="Prospect Contact Dashboard", version="1.0")

DB_HOST = os.getenv("DB_HOST", "host.docker.internal")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "verifier_app")
DB_PASSWORD = os.getenv("DB_PASSWORD", "Talha123!")
DB_NAME = os.getenv("DB_NAME", "totaldata")
PAGE_SIZE = max(10, min(int(os.getenv("DASHBOARD_PAGE_SIZE", "10")), 100))
MAX_EMAILS_ID = int(os.getenv("DASHBOARD_MAX_ID", "0"))
OVERVIEW_CACHE_SECONDS = max(30, int(os.getenv("DASHBOARD_OVERVIEW_CACHE_SECONDS", "300")))
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma4:e4b")
QUERY_PARSE_CACHE: Dict[str, Dict[str, str]] = {}
OVERVIEW_CACHE: Dict[str, Any] = {"table": "", "expires_at": None, "payload": None}

COMMON_EMAIL_DOMAINS = {
    "gmail": "gmail.com",
    "googlemail": "gmail.com",
    "yahoo": "yahoo.com",
    "hotmail": "hotmail.com",
    "outlook": "outlook.com",
    "icloud": "icloud.com",
    "aol": "aol.com",
}
LOCATION_ALIASES = {
    "usa": "united states",
    "us": "united states",
    "u.s.": "united states",
    "u.s.a": "united states",
    "america": "united states",
    "uk": "united kingdom",
    "u.k.": "united kingdom",
    "uae": "united arab emirates",
}


def sanitize_identifier(value: Optional[str], fallback: str) -> str:
    candidate = str(value or fallback).strip()
    if not re.fullmatch(r"[A-Za-z0-9_]+", candidate):
        return fallback
    return candidate


DASHBOARD_SOURCE_TABLE = sanitize_identifier(
    os.getenv("DASHBOARD_SOURCE_TABLE", "emails_with_jobs_20260411"),
    "emails_with_jobs_20260411",
)


def ensure_dashboard_schema() -> None:
    with closing(get_db()) as conn:
        cur = conn.cursor()
        cur.execute(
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
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS prospect_dashboard_profile_views (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                emails_id BIGINT UNSIGNED NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                KEY idx_pdpv_created_at (created_at),
                KEY idx_pdpv_emails_id (emails_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """
        )
        conn.commit()
        cur.close()

def get_db():
    return mysql.connector.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        charset="utf8mb4",
        use_unicode=True,
    )


def fetch_one(cur, sql: str, params: Tuple[Any, ...] = ()) -> Dict[str, Any]:
    cur.execute(sql, params)
    return cur.fetchone() or {}


def table_exists(cur, table_name: str) -> bool:
    cur.execute(
        """
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = %s AND table_name = %s
        LIMIT 1
        """,
        (DB_NAME, table_name),
    )
    return cur.fetchone() is not None


def load_runtime_schema(cur) -> Dict[str, Any]:
    source_table = DASHBOARD_SOURCE_TABLE
    if not table_exists(cur, source_table):
        source_table = "emails"

    return {
        "source_table": source_table,
        "has_enrichment": table_exists(cur, "prospect_enrichments"),
        "has_verification_jobs": table_exists(cur, "email_verification_jobs"),
        "has_search_logs": table_exists(cur, "prospect_dashboard_search_logs"),
        "has_profile_views": table_exists(cur, "prospect_dashboard_profile_views"),
    }


def source_table_sql(schema: Dict[str, Any]) -> str:
    return sanitize_identifier(schema["source_table"], "emails")


def fetch_materialized_overview(cur, schema: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not table_exists(cur, "prospect_dashboard_dataset_stats"):
        return None
    if not table_exists(cur, "prospect_dashboard_dataset_breakdowns"):
        return None

    source_table = source_table_sql(schema)
    cur.execute(
        """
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
        WHERE source_table = %s
        LIMIT 1
        """,
        (source_table,),
    )
    stats_row = cur.fetchone()
    if not stats_row:
        return None

    cur.execute(
        """
        SELECT section_name, label, total
        FROM prospect_dashboard_dataset_breakdowns
        WHERE source_table = %s
        ORDER BY section_name ASC, sort_order ASC, label ASC
        """,
        (source_table,),
    )
    section_rows = cur.fetchall()
    buckets: Dict[str, List[Dict[str, Any]]] = {
        "channel_coverage": [],
        "top_job_titles": [],
        "top_industries": [],
        "top_countries": [],
        "source_mix": [],
        "verification_status": [],
    }
    for row in section_rows:
        section_name = str(row.get("section_name") or "").strip()
        if section_name not in buckets:
            continue
        buckets[section_name].append(
            {
                "label": row.get("label") or "",
                "total": int(row.get("total") or 0),
            }
        )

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
        "channel_coverage": buckets["channel_coverage"],
        "top_job_titles": buckets["top_job_titles"],
        "top_industries": buckets["top_industries"],
        "top_countries": buckets["top_countries"],
        "source_mix": buckets["source_mix"],
        "verification_status": buckets["verification_status"],
    }


def build_enrichment_sql(schema: Dict[str, Any]) -> Tuple[str, str]:
    if schema.get("has_enrichment"):
        return (
            """
            p.canonical_job_title,
            p.job_category,
            p.job_function,
            p.job_seniority,
            p.canonical_industry,
            p.normalization_confidence,
            p.normalization_status,
            p.review_code_primary,
            """,
            "LEFT JOIN prospect_enrichments p ON p.emails_id = e.id",
        )

    return (
        """
        NULL AS canonical_job_title,
        NULL AS job_category,
        NULL AS job_function,
        NULL AS job_seniority,
        NULL AS canonical_industry,
        NULL AS normalization_confidence,
        NULL AS normalization_status,
        NULL AS review_code_primary,
        """,
        "",
    )


def verification_status_sql(schema: Dict[str, Any]) -> str:
    if not schema.get("has_verification_jobs"):
        return "NULL AS email_verification_status"

    return """
        (
            SELECT ev.result_status
            FROM email_verification_jobs ev
            WHERE ev.email = e.Emails
              AND ev.api_status = 'finished'
            ORDER BY ev.id DESC
            LIMIT 1
        ) AS email_verification_status
    """


def overview_cache_fresh(schema: Dict[str, Any]) -> bool:
    expires_at = OVERVIEW_CACHE.get("expires_at")
    return (
        OVERVIEW_CACHE.get("table") == schema["source_table"]
        and OVERVIEW_CACHE.get("payload") is not None
        and isinstance(expires_at, datetime)
        and expires_at > datetime.now(timezone.utc)
    )

def to_float(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def h(value: Any) -> str:
    return html.escape(str(value or ""))


def normalize_space(value: Optional[str]) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def normalize_location_value(value: Optional[str]) -> str:
    cleaned = normalize_space(value).lower().strip(" ,.")
    return LOCATION_ALIASES.get(cleaned, cleaned)


def needs_ai_query_parser(query: str) -> bool:
    lowered = normalize_space(query).lower()
    if not lowered:
        return False
    natural_tokens = (
        " in ",
        " near ",
        " from ",
        " at ",
        " with ",
        " for ",
        " find ",
        " show ",
        " looking ",
        " search ",
        " people ",
        " contacts ",
        " based ",
    )
    return len(lowered.split()) >= 3 or any(token in f" {lowered} " for token in natural_tokens)


def ai_parse_query_intent(query: str) -> Dict[str, str]:
    normalized_query = normalize_space(query)
    if not normalized_query:
        return {}
    cached = QUERY_PARSE_CACHE.get(normalized_query.lower())
    if cached is not None:
        return cached

    payload = {
        "model": OLLAMA_MODEL,
        "format": "json",
        "messages": [
            {
                "role": "system",
                "content": (
                    "Extract dashboard search filters from the user query. "
                    "Return strict JSON only with keys: general, profession, industry, location, email_domain, company, seniority. "
                    "Use short normalized values. Convert country aliases like usa/us/u.s.a to 'united states'. "
                    "If a field is unknown, return an empty string."
                ),
            },
            {"role": "user", "content": normalized_query},
        ],
        "stream": False,
        "options": {
            "temperature": 0.0,
            "top_p": 0.9,
            "top_k": 20,
            "num_predict": 90,
            "num_ctx": 1024,
        },
    }
    req = request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = ((data.get("message") or {}).get("content") or "").strip()
        start = content.find("{")
        end = content.rfind("}")
        if start == -1 or end == -1 or end < start:
            parsed: Dict[str, str] = {}
        else:
            parsed = json.loads(content[start : end + 1])
    except Exception:
        parsed = {}

    cleaned = {
        "general": normalize_space(parsed.get("general")),
        "profession": normalize_space(parsed.get("profession")),
        "industry": normalize_space(parsed.get("industry")),
        "location": normalize_location_value(parsed.get("location")),
        "email_domain": normalize_space(parsed.get("email_domain")).lstrip("@").lower(),
        "company": normalize_space(parsed.get("company")),
        "seniority": normalize_space(parsed.get("seniority")).lower(),
    }
    if len(QUERY_PARSE_CACHE) > 128:
        QUERY_PARSE_CACHE.pop(next(iter(QUERY_PARSE_CACHE)))
    QUERY_PARSE_CACHE[normalized_query.lower()] = cleaned
    return cleaned


def parse_query_intent(query: str) -> Dict[str, str]:
    original = normalize_space(query)
    cleaned = original
    lowered = original.lower()

    location = ""
    company = ""
    email_domain = ""

    location_match = re.search(r"\b(?:in|near|from)\s+([a-z0-9 .,'-]+?)(?=\s+(?:with|at)\b|$)", lowered)
    if location_match:
        location = location_match.group(1).strip(" ,.")
        cleaned = re.sub(re.escape(location_match.group(0)), " ", cleaned, flags=re.IGNORECASE)

    company_match = re.search(r"\bat\s+([a-z0-9 .,&'-]+?)(?=\s+(?:in|with)\b|$)", lowered)
    if company_match:
        company = company_match.group(1).strip(" ,.")
        cleaned = re.sub(re.escape(company_match.group(0)), " ", cleaned, flags=re.IGNORECASE)

    explicit_domain = re.search(r"@([a-z0-9.-]+\.[a-z]{2,})", lowered)
    if explicit_domain:
        email_domain = explicit_domain.group(1)
    else:
        for token, mapped in COMMON_EMAIL_DOMAINS.items():
            if re.search(rf"\b{re.escape(token)}\b", lowered):
                email_domain = mapped
                cleaned = re.sub(rf"\b{re.escape(token)}\b", " ", cleaned, flags=re.IGNORECASE)
                cleaned = re.sub(r"\bwith\b", " ", cleaned, flags=re.IGNORECASE)
                break

    general = normalize_space(cleaned)
    parsed = {
        "general": general,
        "location": normalize_location_value(location),
        "company": company,
        "email_domain": email_domain,
        "profession": "",
        "industry": "",
        "seniority": "",
    }
    if needs_ai_query_parser(query):
        ai_parsed = ai_parse_query_intent(query)
        if ai_parsed:
            parsed["general"] = ai_parsed.get("general") or parsed["general"]
            parsed["location"] = ai_parsed.get("location") or parsed["location"]
            parsed["company"] = ai_parsed.get("company") or parsed["company"]
            parsed["email_domain"] = ai_parsed.get("email_domain") or parsed["email_domain"]
            parsed["profession"] = ai_parsed.get("profession") or ""
            parsed["industry"] = ai_parsed.get("industry") or ""
            parsed["seniority"] = ai_parsed.get("seniority") or ""
    return parsed


def build_search_filters(
    schema: Dict[str, Any],
    query: str,
    profession: str,
    industry: str,
    location: str,
    email_domain: str,
    company: str,
    seniority: str,
) -> Tuple[str, List[Any], Dict[str, str]]:
    parsed = parse_query_intent(query)

    general_term = parsed["general"]
    effective_location = normalize_location_value(location or parsed["location"])
    effective_company = normalize_space(company or parsed["company"])
    effective_email_domain = normalize_space(email_domain or parsed["email_domain"]).lstrip("@").lower()
    effective_profession = normalize_space(profession or parsed.get("profession"))
    effective_industry = normalize_space(industry or parsed.get("industry"))
    effective_seniority = normalize_space(seniority or parsed.get("seniority")).lower()
    has_enrichment = bool(schema.get("has_enrichment"))

    clauses: List[str] = []
    params: List[Any] = []

    if MAX_EMAILS_ID > 0:
        clauses.append("e.id <= %s")
        params.append(MAX_EMAILS_ID)

    if general_term:
        like = f"%{general_term}%"
        if has_enrichment:
            clauses.append(
                """
                (
                    COALESCE(NULLIF(TRIM(e.Full_name), ''), CONCAT_WS(' ', NULLIF(TRIM(e.First_Name), ''), NULLIF(TRIM(e.Last_Name), ''))) LIKE %s
                    OR e.Emails LIKE %s
                    OR e.Company_Name LIKE %s
                    OR e.Job_title LIKE %s
                    OR e.Industry LIKE %s
                    OR e.Company_Industry LIKE %s
                    OR e.Location LIKE %s
                    OR e.City LIKE %s
                    OR e.Countries LIKE %s
                    OR e.source LIKE %s
                    OR COALESCE(p.canonical_job_title, '') LIKE %s
                    OR COALESCE(p.job_category, '') LIKE %s
                    OR COALESCE(p.canonical_industry, '') LIKE %s
                )
                """
            )
            params.extend([like] * 13)
        else:
            clauses.append(
                """
                (
                    COALESCE(NULLIF(TRIM(e.Full_name), ''), CONCAT_WS(' ', NULLIF(TRIM(e.First_Name), ''), NULLIF(TRIM(e.Last_Name), ''))) LIKE %s
                    OR e.Emails LIKE %s
                    OR e.Company_Name LIKE %s
                    OR e.Job_title LIKE %s
                    OR e.Industry LIKE %s
                    OR e.Company_Industry LIKE %s
                    OR e.Location LIKE %s
                    OR e.City LIKE %s
                    OR e.Countries LIKE %s
                    OR e.source LIKE %s
                )
                """
            )
            params.extend([like] * 10)

    if effective_profession:
        like = f"%{effective_profession}%"
        if has_enrichment:
            clauses.append("(e.Job_title LIKE %s OR COALESCE(p.canonical_job_title, '') LIKE %s OR COALESCE(p.job_category, '') LIKE %s OR COALESCE(p.job_function, '') LIKE %s)")
            params.extend([like, like, like, like])
        else:
            clauses.append("e.Job_title LIKE %s")
            params.append(like)

    if effective_industry:
        like = f"%{effective_industry}%"
        if has_enrichment:
            clauses.append("(e.Industry LIKE %s OR e.Company_Industry LIKE %s OR COALESCE(p.canonical_industry, '') LIKE %s)")
            params.extend([like, like, like])
        else:
            clauses.append("(e.Industry LIKE %s OR e.Company_Industry LIKE %s)")
            params.extend([like, like])

    if effective_location:
        like = f"%{effective_location}%"
        clauses.append("(e.Location LIKE %s OR e.City LIKE %s OR e.Region LIKE %s OR e.Locality LIKE %s OR e.Countries LIKE %s)")
        params.extend([like, like, like, like, like])

    if effective_email_domain:
        clauses.append("LOWER(COALESCE(e.Emails, '')) LIKE %s")
        params.append(f"%@{effective_email_domain}")

    if effective_company:
        like = f"%{effective_company}%"
        clauses.append("e.Company_Name LIKE %s")
        params.append(like)

    if effective_seniority:
        if has_enrichment:
            clauses.append("LOWER(COALESCE(p.job_seniority, '')) = %s")
            params.append(effective_seniority)

    where_sql = "WHERE " + " AND ".join(clauses) if clauses else ""
    effective = {
        "query": normalize_space(query),
        "general_term": general_term,
        "profession": effective_profession,
        "industry": effective_industry,
        "location": effective_location,
        "email_domain": effective_email_domain,
        "company": effective_company,
        "seniority": effective_seniority,
    }
    return where_sql, params, effective


def compute_contact_score(row: Dict[str, Any]) -> int:
    score = 20
    confidence = min(max(to_float(row.get("normalization_confidence")) * 100, 0), 100)
    score += int(confidence * 0.45)
    if row.get("email"):
        score += 15
    if row.get("phone"):
        score += 10
    if row.get("email_verification_status"):
        score += 15
    if row.get("source"):
        score += 8
    if row.get("job_title"):
        score += 8
    return min(score, 99)


def verification_label(raw: Optional[str]) -> str:
    value = normalize_space(raw)
    return value if value else "unverified"


def serialize_contact(row: Dict[str, Any]) -> Dict[str, Any]:
    full_name = normalize_space(
        row.get("full_name")
        or " ".join(part for part in [row.get("first_name"), row.get("last_name")] if part)
    )
    if not full_name:
        full_name = "Unnamed contact"

    phone = normalize_space(row.get("mobile") or row.get("phone_numbers"))
    city = normalize_space(row.get("city") or row.get("locality"))
    display_location = normalize_space(row.get("location") or city or row.get("countries"))
    verification = verification_label(row.get("email_verification_status"))
    return {
        "id": row.get("id"),
        "name": full_name,
        "email": normalize_space(row.get("email")),
        "phone": phone,
        "company": normalize_space(row.get("company_name")),
        "job_title": normalize_space(row.get("canonical_job_title") or row.get("job_title")),
        "industry": normalize_space(row.get("canonical_industry") or row.get("industry") or row.get("company_industry")),
        "job_category": normalize_space(row.get("job_category")),
        "job_function": normalize_space(row.get("job_function")),
        "job_seniority": normalize_space(row.get("job_seniority")),
        "location": display_location,
        "city": city,
        "countries": normalize_space(row.get("countries")),
        "source": normalize_space(row.get("source")),
        "skills": normalize_space(row.get("skills")),
        "years_experience": normalize_space(str(row.get("years_experience") or "")),
        "summary": normalize_space(row.get("summary")),
        "confidence_score": round(to_float(row.get("normalization_confidence")) * 100, 1),
        "normalization_status": normalize_space(row.get("normalization_status")),
        "review_code_primary": normalize_space(row.get("review_code_primary")),
        "email_verification_status": verification,
        "contact_score": compute_contact_score(
            {
                "email": row.get("email"),
                "phone": phone,
                "job_title": row.get("canonical_job_title") or row.get("job_title"),
                "source": row.get("source"),
                "normalization_confidence": row.get("normalization_confidence"),
                "email_verification_status": verification if verification != "unverified" else "",
            }
        ),
    }


def log_search(effective: Dict[str, str]) -> None:
    if not any(effective.get(key) for key in ("query", "profession", "industry", "location", "email_domain", "company", "seniority")):
        return
    with closing(get_db()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO prospect_dashboard_search_logs
                (query_text, profession_filter, industry_filter, location_filter, email_domain_filter, company_filter, seniority_filter)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                effective["query"] or None,
                effective["profession"] or None,
                effective["industry"] or None,
                effective["location"] or None,
                effective["email_domain"] or None,
                effective["company"] or None,
                effective["seniority"] or None,
            ),
        )
        conn.commit()
        cur.close()


def log_profile_view(contact_id: int) -> None:
    with closing(get_db()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO prospect_dashboard_profile_views (emails_id)
            VALUES (%s)
            """,
            (contact_id,),
        )
        conn.commit()
        cur.close()


def fetch_overview_payload(cur, schema: Dict[str, Any]) -> Dict[str, Any]:
    if overview_cache_fresh(schema):
        return OVERVIEW_CACHE["payload"]

    materialized = fetch_materialized_overview(cur, schema)
    if materialized:
        OVERVIEW_CACHE["table"] = schema["source_table"]
        OVERVIEW_CACHE["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=OVERVIEW_CACHE_SECONDS)
        OVERVIEW_CACHE["payload"] = materialized
        return materialized

    source_table = source_table_sql(schema)
    stats_row = fetch_one(
        cur,
        f"""
        SELECT
            COUNT(*) AS dataset_contacts,
            SUM(CASE WHEN COALESCE(TRIM(e.Emails), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_email,
            SUM(CASE WHEN COALESCE(TRIM(e.Mobile), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_mobile,
            SUM(CASE WHEN COALESCE(TRIM(e.Phone_numbers), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_phone,
            SUM(CASE WHEN COALESCE(TRIM(e.Mobile), '') <> '' OR COALESCE(TRIM(e.Phone_numbers), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_any_phone,
            SUM(CASE WHEN COALESCE(TRIM(e.Emails), '') <> '' AND (COALESCE(TRIM(e.Mobile), '') <> '' OR COALESCE(TRIM(e.Phone_numbers), '') <> '') THEN 1 ELSE 0 END) AS contacts_with_email_and_phone,
            SUM(CASE WHEN COALESCE(TRIM(e.source), '') <> '' THEN 1 ELSE 0 END) AS source_backed_contacts,
            SUM(CASE WHEN COALESCE(TRIM(e.Company_Name), '') <> '' THEN 1 ELSE 0 END) AS company_backed_contacts,
            SUM(CASE WHEN COALESCE(TRIM(e.Summary), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_summary,
            SUM(CASE WHEN COALESCE(TRIM(e.Skills), '') <> '' THEN 1 ELSE 0 END) AS contacts_with_skills
        FROM {source_table} e
        """
    )

    cur.execute(
        f"""
        SELECT label, total
        FROM (
            SELECT 'With Email' AS label, COUNT(*) AS total
            FROM {source_table} e
            WHERE COALESCE(TRIM(e.Emails), '') <> ''
            UNION ALL
            SELECT 'With Mobile' AS label, COUNT(*) AS total
            FROM {source_table} e
            WHERE COALESCE(TRIM(e.Mobile), '') <> ''
            UNION ALL
            SELECT 'With Phone Number' AS label, COUNT(*) AS total
            FROM {source_table} e
            WHERE COALESCE(TRIM(e.Phone_numbers), '') <> ''
            UNION ALL
            SELECT 'Email + Phone' AS label, COUNT(*) AS total
            FROM {source_table} e
            WHERE COALESCE(TRIM(e.Emails), '') <> ''
              AND (COALESCE(TRIM(e.Mobile), '') <> '' OR COALESCE(TRIM(e.Phone_numbers), '') <> '')
            UNION ALL
            SELECT 'No Phone' AS label, COUNT(*) AS total
            FROM {source_table} e
            WHERE COALESCE(TRIM(e.Mobile), '') = ''
              AND COALESCE(TRIM(e.Phone_numbers), '') = ''
        ) coverage
        ORDER BY total DESC, label ASC
        """
    )
    channel_rows = cur.fetchall()

    cur.execute(
        f"""
        SELECT
            COALESCE(NULLIF(TRIM(e.Job_title), ''), 'Unknown title') AS label,
            COUNT(*) AS total
        FROM {source_table} e
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 10
        """
    )
    top_job_rows = cur.fetchall()

    cur.execute(
        f"""
        SELECT
            COALESCE(NULLIF(TRIM(e.Industry), ''), NULLIF(TRIM(e.Company_Industry), ''), 'Unknown industry') AS label,
            COUNT(*) AS total
        FROM {source_table} e
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 10
        """
    )
    top_industry_rows = cur.fetchall()

    cur.execute(
        f"""
        SELECT
            COALESCE(NULLIF(TRIM(e.Countries), ''), 'Unknown country') AS label,
            COUNT(*) AS total
        FROM {source_table} e
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 10
        """
    )
    top_country_rows = cur.fetchall()

    cur.execute(
        f"""
        SELECT
            COALESCE(NULLIF(TRIM(e.source), ''), 'Unknown source') AS label,
            COUNT(*) AS total
        FROM {source_table} e
        GROUP BY label
        ORDER BY total DESC, label ASC
        LIMIT 10
        """
    )
    source_rows = cur.fetchall()

    verification_rows: List[Dict[str, Any]] = []
    verified_contacts = 0
    if schema.get("has_verification_jobs"):
        cur.execute(
            """
            SELECT
                COALESCE(NULLIF(TRIM(result_status), ''), 'Unknown') AS label,
                COUNT(*) AS total
            FROM email_verification_jobs
            WHERE api_status = 'finished'
            GROUP BY label
            ORDER BY total DESC, label ASC
            LIMIT 10
            """
        )
        verification_rows = cur.fetchall()
        verified_contacts = sum(
            int(row.get("total") or 0)
            for row in verification_rows
            if normalize_space(row.get("label")).lower() == "valid"
        )

    payload = {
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
            "verified_contacts": verified_contacts,
        },
        "channel_coverage": [{"label": row["label"], "total": int(row["total"])} for row in channel_rows],
        "top_job_titles": [{"label": row["label"], "total": int(row["total"])} for row in top_job_rows],
        "top_industries": [{"label": row["label"], "total": int(row["total"])} for row in top_industry_rows],
        "top_countries": [{"label": row["label"], "total": int(row["total"])} for row in top_country_rows],
        "source_mix": [{"label": row["label"], "total": int(row["total"])} for row in source_rows],
        "verification_status": [{"label": row["label"], "total": int(row["total"])} for row in verification_rows],
    }
    OVERVIEW_CACHE["table"] = schema["source_table"]
    OVERVIEW_CACHE["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=OVERVIEW_CACHE_SECONDS)
    OVERVIEW_CACHE["payload"] = payload
    return payload


def build_ai_prompt(query: str, filters: Dict[str, str], top_results: List[Dict[str, Any]]) -> str:
    compact = [
        {
            "name": item["name"],
            "job_title": item["job_title"],
            "company": item["company"],
            "location": item["location"],
            "industry": item["industry"],
            "verification": item["email_verification_status"],
            "score": item["contact_score"],
        }
        for item in top_results[:8]
    ]
    return (
        "You are helping inside a contact intelligence dashboard. "
        "Return compact JSON only with keys summary, parsed_filters, suggested_queries, and insights. "
        "Keep summary under 70 words. "
        f"User query: {query!r}. "
        f"Resolved filters: {json.dumps(filters)}. "
        f"Top results: {json.dumps(compact)}."
    )


def build_ai_fallback(payload: Dict[str, Any]) -> Dict[str, Any]:
    filters = payload["filters"]
    results = payload["results"]
    categories = payload.get("categories", [])
    geography = payload.get("geography", [])
    total_matches = payload["pagination"]["total_matches"]
    top_category = categories[0]["label"] if categories else "mixed roles"
    top_geography = geography[0]["label"] if geography else "mixed locations"
    top_result = results[0] if results else {}
    top_name = top_result.get("name") or "Top result"
    top_title = top_result.get("job_title") or "Unknown role"

    suggested_queries: List[str] = []
    if filters.get("location"):
        suggested_queries.append(f"{filters['general_term'] or top_category} gmail {filters['location']}")
    else:
        suggested_queries.append(f"{filters['general_term'] or top_category} gmail")
    if filters.get("company"):
        suggested_queries.append(f"{filters['company']} executives")
    else:
        suggested_queries.append(f"{top_category} leaders in {top_geography}")

    return {
        "summary": (
            f"Found {total_matches} matching contacts. Results skew toward {top_category} in {top_geography}. "
            f"Highest-ranked contact is {top_name}, listed as {top_title}."
        ),
        "parsed_filters": filters,
        "suggested_queries": suggested_queries[:3],
        "insights": [
            f"Top category: {top_category}",
            f"Top geography: {top_geography}",
            f"Highest-ranked profile: {top_name}",
        ],
    }


async def call_gemma_json(prompt: str) -> Dict[str, Any]:
    payload = {
        "model": OLLAMA_MODEL,
        "format": "json",
        "messages": [
            {
                "role": "system",
                "content": (
                    "Return strict JSON only. No markdown. "
                    "Use concise business language for dashboard assistance."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "options": {
            "temperature": 0.1,
            "top_p": 0.9,
            "top_k": 40,
            "num_predict": 120,
            "num_ctx": 2048,
        },
    }
    async with httpx.AsyncClient(timeout=180.0) as client:
        response = await client.post(f"{OLLAMA_URL}/api/chat", json=payload)
        response.raise_for_status()
        data = response.json()
    content = ((data.get("message") or {}).get("content") or "").strip()
    start = content.find("{")
    end = content.rfind("}")
    if start == -1 or end == -1 or end < start:
        return {
            "summary": content[:400] or "Gemma returned an empty response.",
            "parsed_filters": {},
            "suggested_queries": [],
            "insights": [],
        }
    try:
        return json.loads(content[start : end + 1])
    except json.JSONDecodeError:
        return {
            "summary": content[:400],
            "parsed_filters": {},
            "suggested_queries": [],
            "insights": [],
        }


def fetch_search_payload(
    query: str,
    profession: str,
    industry: str,
    location: str,
    email_domain: str,
    company: str,
    seniority: str,
    page: int,
) -> Dict[str, Any]:
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    schema = load_runtime_schema(cur)
    source_table = source_table_sql(schema)
    enrichment_select_sql, enrichment_join_sql = build_enrichment_sql(schema)
    email_verification_sql = verification_status_sql(schema)
    order_sql = (
        "CASE WHEN COALESCE(p.normalization_status, '') = 'normalized' THEN 0 ELSE 1 END, COALESCE(p.normalization_confidence, 0) DESC, e.id DESC"
        if schema.get("has_enrichment")
        else "e.id DESC"
    )
    where_sql, params, effective = build_search_filters(schema, query, profession, industry, location, email_domain, company, seniority)
    offset = max(page - 1, 0) * PAGE_SIZE
    if page == 1:
        log_search(effective)

    try:
        overview = fetch_overview_payload(cur, schema)
        cur.execute(
            f"""
            SELECT
                e.id,
                e.Full_name AS full_name,
                e.First_Name AS first_name,
                e.Last_Name AS last_name,
                e.Emails AS email,
                e.Mobile AS mobile,
                e.Phone_numbers AS phone_numbers,
                e.Company_Name AS company_name,
                e.Job_title AS job_title,
                e.Industry AS industry,
                e.Company_Industry AS company_industry,
                e.Location AS location,
                e.Locality AS locality,
                e.City AS city,
                e.Region AS region,
                e.Countries AS countries,
                e.Skills AS skills,
                e.Years_Experience AS years_experience,
                e.Summary AS summary,
                e.source AS source,
                {enrichment_select_sql}
                {email_verification_sql}
            FROM {source_table} e
            {enrichment_join_sql}
            {where_sql}
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
            """,
            [*params, PAGE_SIZE + 1, offset],
        )
        rows = cur.fetchall()

        sample_row: Dict[str, Any] = {}
        if schema.get("has_enrichment"):
            filter_sql = ""
            filter_params: List[Any] = []
            if MAX_EMAILS_ID > 0:
                filter_sql = "WHERE emails_id <= %s"
                filter_params.append(MAX_EMAILS_ID)
            cur.execute(
                f"""
                SELECT
                    COUNT(*) AS sample_contacts,
                    SUM(CASE WHEN normalization_status = 'normalized' THEN 1 ELSE 0 END) AS normalized_contacts,
                    SUM(CASE WHEN review_code_primary = 'missing_source_title' THEN 1 ELSE 0 END) AS missing_title_contacts
                FROM prospect_enrichments
                {filter_sql}
                """,
                filter_params,
            )
            sample_row = cur.fetchone() or {}

        trend_rows: List[Dict[str, Any]] = []
        if schema.get("has_search_logs"):
            cur.execute(
                """
                SELECT query_text AS label, COUNT(*) AS total
                FROM prospect_dashboard_search_logs
                WHERE created_at >= (UTC_TIMESTAMP() - INTERVAL 7 DAY)
                  AND COALESCE(TRIM(query_text), '') <> ''
                GROUP BY query_text
                ORDER BY total DESC, query_text ASC
                LIMIT 6
                """
            )
            trend_rows = cur.fetchall()

        viewed_rows: List[Dict[str, Any]] = []
        if schema.get("has_profile_views"):
            viewed_title_sql = (
                "COALESCE(NULLIF(COALESCE(p.canonical_job_title, ''), ''), NULLIF(e.Job_title, ''), 'Unknown title')"
                if schema.get("has_enrichment")
                else "COALESCE(NULLIF(e.Job_title, ''), 'Unknown title')"
            )
            cur.execute(
                f"""
                SELECT
                    e.id,
                    COALESCE(NULLIF(TRIM(e.Full_name), ''), CONCAT_WS(' ', NULLIF(TRIM(e.First_Name), ''), NULLIF(TRIM(e.Last_Name), '')), 'Unnamed contact') AS name,
                    {viewed_title_sql} AS job_title,
                    COUNT(*) AS total
                FROM prospect_dashboard_profile_views pv
                INNER JOIN {source_table} e ON e.id = pv.emails_id
                {enrichment_join_sql}
                GROUP BY e.id, name, job_title
                ORDER BY total DESC, e.id DESC
                LIMIT 6
                """
            )
            viewed_rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    has_next_page = len(rows) > PAGE_SIZE
    page_rows = rows[:PAGE_SIZE]
    total_matches = offset + len(page_rows) + (1 if has_next_page else 0)

    categories: Dict[str, int] = {}
    geography: Dict[str, int] = {}
    source_backed_contacts = 0
    contacts_with_email = 0

    serialized_rows = [serialize_contact(row) for row in page_rows]
    for row in serialized_rows:
        category_label = row["job_category"] or row["job_title"] or "Unknown title"
        categories[category_label] = categories.get(category_label, 0) + 1
        geography[row["countries"] or "Unknown"] = geography.get(row["countries"] or "Unknown", 0) + 1
        if row["source"]:
            source_backed_contacts += 1
        if row["email"]:
            contacts_with_email += 1

    return {
        "dataset": overview,
        "runtime": {
            "source_table": schema["source_table"],
            "has_enrichment": schema["has_enrichment"],
            "has_verification_jobs": schema["has_verification_jobs"],
        },
        "filters": effective,
        "pagination": {
            "page": page,
            "page_size": PAGE_SIZE,
            "total_matches": total_matches,
            "total_pages": page + 1 if has_next_page else page,
        },
        "summary": {
            "matching_contacts": total_matches,
            "current_page_results": len(serialized_rows),
            "dataset_contacts": overview["stats"]["dataset_contacts"],
            "normalized_contacts": int(sample_row.get("normalized_contacts") or 0),
            "contacts_with_email": contacts_with_email,
            "source_backed_contacts": source_backed_contacts,
            "missing_title_contacts": int(sample_row.get("missing_title_contacts") or 0),
        },
        "categories": [{"label": label, "total": total} for label, total in sorted(categories.items(), key=lambda item: (-item[1], item[0]))[:8]],
        "geography": [{"label": label, "total": total} for label, total in sorted(geography.items(), key=lambda item: (-item[1], item[0]))[:8]],
        "search_trends": [{"label": row["label"], "total": int(row["total"])} for row in trend_rows],
        "most_viewed": [{"id": row["id"], "label": row["name"], "meta": row["job_title"], "total": int(row["total"])} for row in viewed_rows],
        "results": serialized_rows,
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
    }


def fetch_profile(contact_id: int) -> Dict[str, Any]:
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        schema = load_runtime_schema(cur)
        source_table = source_table_sql(schema)
        enrichment_select_sql, enrichment_join_sql = build_enrichment_sql(schema)
        email_verification_sql = verification_status_sql(schema)
        cur.execute(
            f"""
            SELECT
                e.id,
                e.Full_name AS full_name,
                e.First_Name AS first_name,
                e.Last_Name AS last_name,
                e.Emails AS email,
                e.Mobile AS mobile,
                e.Phone_numbers AS phone_numbers,
                e.Company_Name AS company_name,
                e.Job_title AS job_title,
                e.Industry AS industry,
                e.Company_Industry AS company_industry,
                e.Location AS location,
                e.Locality AS locality,
                e.City AS city,
                e.Region AS region,
                e.Countries AS countries,
                e.Skills AS skills,
                e.Years_Experience AS years_experience,
                e.Summary AS summary,
                e.source AS source,
                {enrichment_select_sql}
                {email_verification_sql}
            FROM {source_table} e
            {enrichment_join_sql}
            WHERE e.id = %s
            LIMIT 1
            """,
            (contact_id,),
        )
        row = cur.fetchone()
        if not row:
            return {"error": "Contact not found"}

        contact = serialize_contact(row)
        log_profile_view(contact_id)
    finally:
        cur.close()
        conn.close()

    return {
        "contact": contact,
        "similar_contacts": [],
    }


def render_stats_html(summary: Dict[str, Any], dataset: Dict[str, Any], runtime: Dict[str, Any]) -> str:
    stats = dataset.get("stats", {})
    cards = [
        ("Dataset Records", stats.get("dataset_contacts", 0), f"Live source: {runtime.get('source_table', 'emails')}"),
        ("Current Page", summary.get("current_page_results", 0), "Visible contacts for the active search"),
        ("With Mobile", stats.get("contacts_with_mobile", 0), "Records carrying a mobile field"),
        ("With Phone", stats.get("contacts_with_phone", 0), "Records carrying a phone_numbers field"),
        ("Email + Phone", stats.get("contacts_with_email_and_phone", 0), "Best direct-contact coverage"),
        ("Company-Backed", stats.get("company_backed_contacts", 0), "Records with a company name"),
        ("Source-Backed", stats.get("source_backed_contacts", 0), "Records with a recorded source"),
    ]
    if runtime.get("has_verification_jobs"):
        cards.append(("Verified Email", stats.get("verified_contacts", 0), "Finished verification rows marked Valid"))
    return "".join(
        f"""
        <article class="stat">
          <div class="kicker">{h(label)}</div>
          <div class="value">{int(value):,}</div>
          <div class="note">{h(note)}</div>
        </article>
        """
        for label, value, note in cards
    )


def render_distribution_html(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return '<div class="empty">No data for the current query.</div>'
    max_total = max(row.get("total", 0) for row in rows) or 1
    svg_rows = rows[:6]
    left_pad = 130
    right_pad = 52
    bar_height = 22
    gap = 14
    chart_height = len(svg_rows) * (bar_height + gap) + 8
    svg_parts = []
    for index, row in enumerate(svg_rows):
        y = index * (bar_height + gap) + 4
        width = max(16, (row.get("total", 0) / max_total) * (520 - left_pad - right_pad))
        svg_parts.append(
            f"""
            <text x="0" y="{y + 15}" class="chart-label">{h(str(row.get("label", ""))[:22])}</text>
            <rect x="{left_pad}" y="{y}" rx="10" ry="10" width="{520 - left_pad - right_pad}" height="{bar_height}" fill="rgba(127, 127, 127, 0.12)"></rect>
            <rect x="{left_pad}" y="{y}" rx="10" ry="10" width="{width}" height="{bar_height}" fill="url(#grad)"></rect>
            <text x="{left_pad + width + 8}" y="{y + 15}" class="chart-value">{int(row.get("total", 0)):,}</text>
            """
        )
    bars = "".join(
        f"""
        <div class="bar-row">
          <div class="bar-head">
            <strong>{h(row.get("label", ""))}</strong>
            <span>{int(row.get("total", 0)):,}</span>
          </div>
          <div class="bar-track">
            <div class="bar-fill" style="width:{max(8, (row.get('total', 0) / max_total) * 100)}%"></div>
          </div>
        </div>
        """
        for row in rows
    )
    return f"""
    <div class="chart-shell">
      <svg class="chart-svg" viewBox="0 0 520 {chart_height}" preserveAspectRatio="none">
        {''.join(svg_parts)}
        <defs>
          <linearGradient id="grad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stop-color="var(--accent)"></stop>
            <stop offset="100%" stop-color="var(--accent-2)"></stop>
          </linearGradient>
        </defs>
      </svg>
    </div>
    <div class="bars">{bars}</div>
    """


def render_ranked_html(rows: List[Dict[str, Any]], key_meta: str = "meta") -> str:
    if not rows:
        return '<div class="empty">No data yet.</div>'
    return "".join(
        f"""
        <div class="rank-row">
          <div class="result-top">
            <strong>{h(row.get("label", ""))}</strong>
            <span>{int(row.get("total", 0)):,}</span>
          </div>
          {'<div class="statusline">' + h(row.get(key_meta, '')) + '</div>' if row.get(key_meta) else ''}
        </div>
        """
        for row in rows
    )


def render_results_html(rows: List[Dict[str, Any]], active_id: Optional[int]) -> str:
    if not rows:
        return '<div class="empty">No contacts matched the current search.</div>'
    body = "".join(
        f"""
        <tr class="results-row {'active' if active_id == row.get('id') else ''}" data-id="{row.get('id')}">
          <td>
            <div class="cell-name">{h(row.get("name", ""))}</div>
            <div class="cell-sub">{h(row.get("job_category") or row.get("job_title") or "Unknown title")}</div>
          </td>
          <td>
            <div>{h(row.get("job_title") or "Unknown title")}</div>
            <div class="cell-sub">{h(row.get("confidence_score"))}% confidence</div>
          </td>
          <td>{h(row.get("company") or "Independent")}</td>
          <td>{h(row.get("location") or "Unknown location")}</td>
          <td>{h(row.get("email") or "Unavailable")}</td>
          <td>{h(row.get("email_verification_status") or "unverified")}</td>
          <td>{h(row.get("contact_score"))}/99</td>
        </tr>
        """
        for row in rows
    )
    return f"""
    <div class="results-table-wrap">
      <table class="results-table">
        <thead>
          <tr>
            <th>Contact</th>
            <th>Role</th>
            <th>Company</th>
            <th>Location</th>
            <th>Email</th>
            <th>Verification</th>
            <th>Score</th>
          </tr>
        </thead>
        <tbody>{body}</tbody>
      </table>
    </div>
    """


def render_profile_html(payload: Optional[Dict[str, Any]]) -> str:
    if not payload or payload.get("error"):
        return """
        <div class="eyebrow">Profile</div>
        <h2>Select a contact</h2>
        <div class="statusline">Open a result to inspect verification state, source signal, and similar contacts.</div>
        """
    c = payload["contact"]
    return f"""
    <div class="eyebrow">Profile</div>
    <h2>{h(c.get("name"))}</h2>
    <div class="role">{h(c.get("job_title") or "Unknown title")}</div>
    <div class="chips">
      <span class="chip">{h(c.get("email_verification_status"))}</span>
      <span class="chip">{h(c.get("contact_score"))}/99 score</span>
      <span class="chip">{h(c.get("confidence_score"))}% confidence</span>
    </div>
    <div class="detail-list">
      <div class="detail"><div class="label">Email</div><div>{h(c.get("email") or "Unavailable")}</div></div>
      <div class="detail"><div class="label">Phone</div><div>{h(c.get("phone") or "Unavailable")}</div></div>
      <div class="detail"><div class="label">Company</div><div>{h(c.get("company") or "Independent")}</div></div>
      <div class="detail"><div class="label">Location</div><div>{h(c.get("location") or "Unknown")}</div></div>
      <div class="detail"><div class="label">Industry</div><div>{h(c.get("industry") or "Unknown")}</div></div>
      <div class="detail"><div class="label">Source</div><div>{h(c.get("source") or "Not recorded")}</div></div>
      <div class="detail"><div class="label">Skills</div><div>{h(c.get("skills") or "Not recorded")}</div></div>
      <div class="detail"><div class="label">Summary</div><div>{h(c.get("summary") or "No summary available")}</div></div>
    </div>
    <div class="detail">
      <div class="label">Similar Contacts</div>
      <div class="similar"><div class="empty">No similar contacts yet.</div></div>
    </div>
    """


@app.get("/health")
def health() -> Dict[str, bool]:
    return {"ok": True}


@app.on_event("startup")
def startup() -> None:
    ensure_dashboard_schema()


@app.get("/dashboards", response_class=HTMLResponse)
def dashboards(
    q: str = Query("", alias="q"),
    profession: str = "",
    industry: str = "",
    location: str = "",
    email_domain: str = "",
    company: str = "",
    seniority: str = "",
    page: int = 1,
) -> str:
    payload = fetch_search_payload(q, profession, industry, location, email_domain, company, seniority, max(page, 1))
    first_result_id = payload["results"][0]["id"] if payload.get("results") else None
    profile_payload = fetch_profile(first_result_id) if first_result_id else None
    html_doc = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Verified & Source-Backed Contacts</title>
  <style>
    :root {
      --bg: #f5efe4;
      --panel: rgba(255, 252, 246, 0.88);
      --panel-strong: #fffaf2;
      --text: #1d2a20;
      --muted: #6d7569;
      --line: rgba(48, 68, 53, 0.14);
      --accent: #b5542f;
      --accent-2: #2f6b52;
      --shadow: 0 20px 60px rgba(64, 52, 36, 0.12);
    }
    body[data-theme="dark"] {
      --bg: #111712;
      --panel: rgba(24, 33, 25, 0.88);
      --panel-strong: #162018;
      --text: #edf2ea;
      --muted: #95a092;
      --line: rgba(164, 188, 167, 0.14);
      --accent: #ef8f62;
      --accent-2: #83c8a6;
      --shadow: 0 20px 60px rgba(0, 0, 0, 0.28);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
      color: var(--text);
      background:
        radial-gradient(circle at top left, rgba(181, 84, 47, 0.14), transparent 26%),
        radial-gradient(circle at top right, rgba(47, 107, 82, 0.12), transparent 22%),
        linear-gradient(180deg, rgba(255,255,255,0.32), transparent 38%),
        var(--bg);
      min-height: 100vh;
    }
    .shell {
      width: min(1320px, calc(100vw - 28px));
      margin: 0 auto;
      padding: 22px 0 40px;
    }
    .hero, .panel, .profile {
      border: 1px solid var(--line);
      background: var(--panel);
      backdrop-filter: blur(18px);
      box-shadow: var(--shadow);
      border-radius: 28px;
    }
    .hero {
      padding: 26px;
      display: grid;
      gap: 18px;
    }
    .hero-top {
      display: flex;
      justify-content: space-between;
      gap: 18px;
      align-items: start;
    }
    .eyebrow {
      font-size: 12px;
      letter-spacing: 0.18em;
      text-transform: uppercase;
      color: var(--accent);
      margin-bottom: 10px;
      font-weight: 700;
    }
    h1 {
      margin: 0;
      font-family: "IBM Plex Serif", Georgia, serif;
      font-size: clamp(36px, 6vw, 64px);
      line-height: 0.95;
      letter-spacing: -0.05em;
      max-width: 10ch;
    }
    .sub {
      margin: 12px 0 0;
      color: var(--muted);
      max-width: 64ch;
      line-height: 1.55;
      font-size: 15px;
    }
    .controls {
      display: grid;
      grid-template-columns: 2.2fr repeat(5, 1fr);
      gap: 12px;
    }
    .field, .search-box {
      display: grid;
      gap: 6px;
    }
    .field label, .search-box label {
      font-size: 11px;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      color: var(--muted);
      font-weight: 700;
    }
    input, select, button {
      border: 1px solid var(--line);
      background: var(--panel-strong);
      color: var(--text);
      border-radius: 16px;
      padding: 13px 14px;
      font: inherit;
    }
    .search-row {
      display: grid;
      grid-template-columns: 1fr auto auto;
      gap: 10px;
    }
    .btn {
      cursor: pointer;
      font-weight: 600;
    }
    .btn-primary {
      background: var(--accent);
      color: #fff;
      border-color: transparent;
    }
    .btn-secondary {
      background: transparent;
    }
    .grid {
      display: grid;
      grid-template-columns: 1.45fr 0.95fr;
      gap: 18px;
      margin-top: 18px;
      align-items: start;
    }
    .left, .right {
      display: grid;
      gap: 18px;
    }
    .stats {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 12px;
    }
    .stat {
      padding: 18px;
      border-radius: 22px;
      background: var(--panel);
      border: 1px solid var(--line);
      box-shadow: var(--shadow);
    }
    .stat .kicker {
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.14em;
      color: var(--muted);
      margin-bottom: 8px;
      font-weight: 700;
    }
    .stat .value {
      font-size: clamp(24px, 4vw, 38px);
      line-height: 1;
      letter-spacing: -0.05em;
      font-weight: 700;
    }
    .stat .note {
      margin-top: 8px;
      color: var(--muted);
      font-size: 13px;
    }
    .panel {
      padding: 18px;
    }
    .panel-head {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: baseline;
      margin-bottom: 16px;
    }
    .panel-title {
      margin: 0;
      font-size: 19px;
      letter-spacing: -0.02em;
    }
    .panel-meta {
      color: var(--muted);
      font-size: 13px;
    }
    .mini-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px;
    }
    .bars, .ranked, .results {
      display: grid;
      gap: 10px;
    }
    .distribution {
      display: grid;
      gap: 14px;
    }
    .chart-shell {
      border: 1px solid var(--line);
      border-radius: 18px;
      background: var(--panel-strong);
      padding: 12px;
    }
    .chart-svg {
      width: 100%;
      height: auto;
      display: block;
    }
    .chart-label {
      fill: var(--muted);
      font-size: 12px;
      font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
    }
    .chart-value {
      fill: var(--text);
      font-size: 12px;
      font-weight: 700;
      font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
    }
    .bar-row, .rank-row, .result-card, .similar-card {
      border: 1px solid var(--line);
      background: var(--panel-strong);
      border-radius: 18px;
      padding: 14px;
    }
    .bar-head, .result-top {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: baseline;
    }
    .bar-track {
      margin-top: 10px;
      height: 8px;
      border-radius: 999px;
      background: rgba(127, 127, 127, 0.12);
      overflow: hidden;
    }
    .bar-fill {
      height: 100%;
      background: linear-gradient(90deg, var(--accent), var(--accent-2));
      border-radius: inherit;
    }
    .result-card {
      cursor: pointer;
      transition: transform 0.18s ease, border-color 0.18s ease;
    }
    .result-card:hover {
      transform: translateY(-2px);
      border-color: rgba(181, 84, 47, 0.28);
    }
    .name {
      font-size: 20px;
      font-weight: 700;
      letter-spacing: -0.03em;
    }
    .title {
      color: var(--accent-2);
      margin-top: 5px;
      font-weight: 600;
    }
    .meta-line, .chips {
      margin-top: 10px;
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      color: var(--muted);
      font-size: 13px;
    }
    .chip {
      border-radius: 999px;
      border: 1px solid var(--line);
      padding: 6px 10px;
      background: rgba(127, 127, 127, 0.06);
    }
    .score {
      font-size: 13px;
      font-weight: 700;
      color: var(--accent);
    }
    .empty {
      color: var(--muted);
      padding: 18px;
      border: 1px dashed var(--line);
      border-radius: 18px;
      text-align: center;
    }
    .pagination {
      margin-top: 14px;
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
    }
    .profile-shell {
      position: sticky;
      top: 18px;
    }
    .profile {
      padding: 18px;
    }
    .profile h2 {
      margin: 0;
      font-size: 26px;
      letter-spacing: -0.04em;
    }
    .profile .role {
      color: var(--accent-2);
      font-weight: 600;
      margin-top: 6px;
    }
    .detail-list, .similar {
      display: grid;
      gap: 10px;
      margin-top: 16px;
    }
    .detail {
      border-top: 1px solid var(--line);
      padding-top: 12px;
    }
    .detail .label {
      color: var(--muted);
      font-size: 11px;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      margin-bottom: 6px;
      font-weight: 700;
    }
    .statusline {
      margin-top: 8px;
      color: var(--muted);
      font-size: 13px;
    }
    .results-table-wrap {
      overflow-x: auto;
      border: 1px solid var(--line);
      border-radius: 18px;
      background: var(--panel-strong);
    }
    .results-table {
      width: 100%;
      border-collapse: collapse;
      min-width: 860px;
    }
    .results-table th,
    .results-table td {
      padding: 12px 14px;
      text-align: left;
      border-bottom: 1px solid var(--line);
      vertical-align: top;
    }
    .results-table th {
      color: var(--muted);
      font-size: 11px;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      font-weight: 700;
    }
    .results-table tr:last-child td {
      border-bottom: 0;
    }
    .results-row {
      cursor: pointer;
      transition: background 0.18s ease;
    }
    .results-row:hover,
    .results-row.active {
      background: rgba(181, 84, 47, 0.08);
    }
    .cell-name {
      font-weight: 700;
      font-size: 15px;
    }
    .cell-sub {
      margin-top: 4px;
      color: var(--muted);
      font-size: 12px;
    }
    .results-toolbar {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
      margin-bottom: 12px;
      flex-wrap: wrap;
    }
    @media (max-width: 1080px) {
      .controls, .stats, .mini-grid, .grid {
        grid-template-columns: 1fr;
      }
      .hero-top {
        flex-direction: column;
      }
      .profile-shell {
        position: static;
      }
    }
  </style>
</head>
<body>
  <div class="shell">
    <section class="hero">
      <div class="hero-top">
        <div>
          <div class="eyebrow">Verified & Source-Backed Contacts</div>
          <h1>Search the contact graph, not a CSV dump.</h1>
          <p class="sub">Natural-language search, deterministic filters, source visibility, profile-level trust signals, and dataset-wide contact analytics. Live retrieval now runs from <code>totaldata.__SOURCE_TABLE__</code>.</p>
        </div>
        <button id="themeToggle" class="btn btn-secondary">Toggle Theme</button>
      </div>

      <form class="controls" id="searchForm" method="get" action="/dashboards">
        <div class="search-box">
          <label for="query">Smart Search</label>
          <div class="search-row">
            <input id="query" name="q" list="suggestions" value="__Q__" placeholder='Try: doctors in Lahore with Gmail'>
            <button id="searchBtn" type="submit" class="btn btn-primary">Search</button>
            <button id="aiBtn" type="button" class="btn btn-secondary">AI Assist</button>
            <button id="exportBtn" type="button" class="btn btn-secondary">Export CSV</button>
          </div>
          <datalist id="suggestions"></datalist>
        </div>
        <div class="field">
          <label for="profession">Profession</label>
          <input id="profession" name="profession" value="__PROFESSION__" placeholder="teacher, realtor">
        </div>
        <div class="field">
          <label for="industry">Industry</label>
          <input id="industry" name="industry" value="__INDUSTRY__" placeholder="real estate">
        </div>
        <div class="field">
          <label for="location">Location</label>
          <input id="location" name="location" value="__LOCATION__" placeholder="city, area, country">
        </div>
        <div class="field">
          <label for="emailDomain">Email Domain</label>
          <input id="emailDomain" name="email_domain" value="__EMAIL_DOMAIN__" placeholder="gmail.com">
        </div>
        <div class="field">
          <label for="company">Company</label>
          <input id="company" name="company" value="__COMPANY__" placeholder="coldwell banker">
        </div>
      </form>
      <div id="feedback" class="statusline">__FEEDBACK__</div>
    </section>

    <section class="stats" id="stats">__STATS__</section>

    <section class="mini-grid">
      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">Channel Coverage</h2>
          <div class="panel-meta">Global dataset</div>
        </div>
        <div id="channelCoverage" class="distribution">__CHANNEL_COVERAGE__</div>
      </div>
      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">Top 10 Job Titles</h2>
          <div class="panel-meta">Global dataset</div>
        </div>
        <div id="topJobTitles" class="distribution">__TOP_JOB_TITLES__</div>
      </div>
    </section>

    <section class="mini-grid">
      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">Top 10 Industries</h2>
          <div class="panel-meta">Global dataset</div>
        </div>
        <div id="topIndustries" class="distribution">__TOP_INDUSTRIES__</div>
      </div>
      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">Top 10 Countries</h2>
          <div class="panel-meta">Global dataset</div>
        </div>
        <div id="topCountries" class="distribution">__TOP_COUNTRIES__</div>
      </div>
    </section>

    <section class="mini-grid">
      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">Source Mix</h2>
          <div class="panel-meta">Global dataset</div>
        </div>
        <div id="sourceMix" class="distribution">__SOURCE_MIX__</div>
      </div>
      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">Verification Status</h2>
          <div class="panel-meta">Finished verification jobs</div>
        </div>
        <div id="verificationStatus" class="distribution">__VERIFICATION_STATUS__</div>
      </div>
    </section>

    <section class="grid">
      <div class="left">
        <div class="panel">
          <div class="panel-head">
            <h2 class="panel-title">Top 10 Results</h2>
            <div id="matchMeta" class="panel-meta">__MATCH_META__</div>
          </div>
          <div class="results-toolbar">
            <div class="statusline">Top ranked contacts for the current filters. Click a row to inspect the full profile.</div>
            <button id="inlineExportBtn" class="btn btn-secondary">Download CSV</button>
          </div>
          <div id="results" class="results">__RESULTS__</div>
          <div class="pagination">
            <button id="prevPage" class="btn btn-secondary">Previous</button>
            <div id="pageMeta" class="panel-meta">__PAGE_META__</div>
            <button id="nextPage" class="btn btn-secondary">Next</button>
          </div>
        </div>

        <div class="mini-grid">
          <div class="panel">
            <div class="panel-head">
              <h2 class="panel-title">Category Mix</h2>
              <div class="panel-meta">Current result set</div>
            </div>
            <div id="categories" class="distribution">__CATEGORIES__</div>
          </div>
          <div class="panel">
            <div class="panel-head">
              <h2 class="panel-title">Geographic Distribution</h2>
              <div class="panel-meta">Current result set</div>
            </div>
            <div id="geography" class="distribution">__GEOGRAPHY__</div>
          </div>
        </div>
      </div>

      <div class="right">
        <div class="profile-shell">
          <aside class="profile" id="profilePanel">
            __PROFILE__
          </aside>
        </div>

        <div class="panel">
          <div class="panel-head">
            <h2 class="panel-title">Search Trends</h2>
            <div class="panel-meta">Last 7 days</div>
          </div>
          <div id="trends" class="ranked">__TRENDS__</div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <h2 class="panel-title">Gemma Assist</h2>
            <div class="panel-meta">Gemma 4 via Ollama</div>
          </div>
          <div id="aiPanel" class="ranked">
            <div class="empty">Run a search, then use AI Assist for a compact interpretation and next-query suggestions.</div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <h2 class="panel-title">Most Viewed Profiles</h2>
            <div class="panel-meta">Last 30 days</div>
          </div>
          <div id="mostViewed" class="ranked">__MOST_VIEWED__</div>
        </div>
      </div>
    </section>
  </div>

  <script>
    const state = {
      page: 1,
      totalPages: 1,
      activeId: null,
      loading: false
    };

    const els = {
      query: document.getElementById("query"),
      profession: document.getElementById("profession"),
      industry: document.getElementById("industry"),
      location: document.getElementById("location"),
      emailDomain: document.getElementById("emailDomain"),
      company: document.getElementById("company"),
      searchBtn: document.getElementById("searchBtn"),
      aiBtn: document.getElementById("aiBtn"),
      exportBtn: document.getElementById("exportBtn"),
      inlineExportBtn: document.getElementById("inlineExportBtn"),
      searchForm: document.getElementById("searchForm"),
      prevPage: document.getElementById("prevPage"),
      nextPage: document.getElementById("nextPage"),
      stats: document.getElementById("stats"),
      channelCoverage: document.getElementById("channelCoverage"),
      topJobTitles: document.getElementById("topJobTitles"),
      topIndustries: document.getElementById("topIndustries"),
      topCountries: document.getElementById("topCountries"),
      sourceMix: document.getElementById("sourceMix"),
      verificationStatus: document.getElementById("verificationStatus"),
      matchMeta: document.getElementById("matchMeta"),
      results: document.getElementById("results"),
      categories: document.getElementById("categories"),
      geography: document.getElementById("geography"),
      trends: document.getElementById("trends"),
      mostViewed: document.getElementById("mostViewed"),
      aiPanel: document.getElementById("aiPanel"),
      pageMeta: document.getElementById("pageMeta"),
      profilePanel: document.getElementById("profilePanel"),
      suggestions: document.getElementById("suggestions"),
      themeToggle: document.getElementById("themeToggle"),
      feedback: document.getElementById("feedback")
    };

    function esc(value) {
      return String(value ?? "").replace(/[&<>\"']/g, (ch) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        "\"": "&quot;",
        "'": "&#39;"
      }[ch]));
    }

    function fmt(value) {
      return new Intl.NumberFormat("en-US").format(value || 0);
    }

    function setFeedback(message, tone = "neutral") {
      if (!els.feedback) return;
      els.feedback.textContent = message;
      els.feedback.style.color = tone === "error" ? "#d95f5f" : "var(--muted)";
    }

    function paramsFromState(page = state.page) {
      const params = new URLSearchParams({
        q: els.query.value.trim(),
        profession: els.profession.value.trim(),
        industry: els.industry.value.trim(),
        location: els.location.value.trim(),
        email_domain: els.emailDomain.value.trim(),
        company: els.company.value.trim(),
        page: String(page)
      });
      return params;
    }

    function renderStats(summary, dataset, runtime) {
      const stats = (dataset || {}).stats || {};
      const cards = [
        ["Dataset Records", stats.dataset_contacts, `Live source: ${(runtime || {}).source_table || "emails"}`],
        ["Current Page", summary.current_page_results, "Visible contacts for the active search"],
        ["With Mobile", stats.contacts_with_mobile, "Records carrying a mobile field"],
        ["With Phone", stats.contacts_with_phone, "Records carrying a phone_numbers field"],
        ["Email + Phone", stats.contacts_with_email_and_phone, "Best direct-contact coverage"],
        ["Company-Backed", stats.company_backed_contacts, "Records with a company name"],
        ["Source-Backed", stats.source_backed_contacts, "Records with a recorded source"]
      ];
      if ((runtime || {}).has_verification_jobs) {
        cards.push(["Verified Email", stats.verified_contacts, "Finished verification rows marked Valid"]);
      }
      els.stats.innerHTML = cards.map(([label, value, note]) => `
        <article class="stat">
          <div class="kicker">${esc(label)}</div>
          <div class="value">${fmt(value)}</div>
          <div class="note">${esc(note)}</div>
        </article>
      `).join("");
    }

    function renderDistribution(target, rows) {
      if (!rows.length) {
        target.innerHTML = '<div class="empty">No data for the current query.</div>';
        return;
      }
      const max = Math.max(...rows.map((row) => row.total), 1);
      const chartRows = rows.slice(0, 6);
      const leftPad = 130;
      const rightPad = 52;
      const barHeight = 22;
      const gap = 14;
      const chartHeight = chartRows.length * (barHeight + gap) + 8;
      const svg = `
        <div class="chart-shell">
          <svg class="chart-svg" viewBox="0 0 520 ${chartHeight}" preserveAspectRatio="none">
            ${chartRows.map((row, index) => {
              const y = index * (barHeight + gap) + 4;
              const width = Math.max(16, (row.total / max) * (520 - leftPad - rightPad));
              return `
                <text x="0" y="${y + 15}" class="chart-label">${esc(row.label.slice(0, 22))}</text>
                <rect x="${leftPad}" y="${y}" rx="10" ry="10" width="${520 - leftPad - rightPad}" height="${barHeight}" fill="rgba(127, 127, 127, 0.12)"></rect>
                <rect x="${leftPad}" y="${y}" rx="10" ry="10" width="${width}" height="${barHeight}" fill="url(#grad)"></rect>
                <text x="${leftPad + width + 8}" y="${y + 15}" class="chart-value">${fmt(row.total)}</text>
              `;
            }).join("")}
            <defs>
              <linearGradient id="grad" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stop-color="var(--accent)"></stop>
                <stop offset="100%" stop-color="var(--accent-2)"></stop>
              </linearGradient>
            </defs>
          </svg>
        </div>
      `;
      const list = rows.map((row) => `
        <div class="bar-row">
          <div class="bar-head">
            <strong>${esc(row.label)}</strong>
            <span>${fmt(row.total)}</span>
          </div>
          <div class="bar-track">
            <div class="bar-fill" style="width:${Math.max(8, (row.total / max) * 100)}%"></div>
          </div>
        </div>
      `).join("");
      target.innerHTML = `${svg}<div class="bars">${list}</div>`;
    }

    function renderRanked(target, rows, keyMeta = "meta") {
      if (!rows.length) {
        target.innerHTML = '<div class="empty">No data yet.</div>';
        return;
      }
      target.innerHTML = rows.map((row) => `
        <div class="rank-row">
          <div class="result-top">
            <strong>${esc(row.label)}</strong>
            <span>${fmt(row.total)}</span>
          </div>
          ${row[keyMeta] ? `<div class="statusline">${esc(row[keyMeta])}</div>` : ""}
        </div>
      `).join("");
    }

    function renderResults(rows) {
      if (!rows.length) {
        els.results.innerHTML = '<div class="empty">No contacts matched the current search.</div>';
        return;
      }
      els.results.innerHTML = `
        <div class="results-table-wrap">
          <table class="results-table">
            <thead>
              <tr>
                <th>Contact</th>
                <th>Role</th>
                <th>Company</th>
                <th>Location</th>
                <th>Email</th>
                <th>Verification</th>
                <th>Score</th>
              </tr>
            </thead>
            <tbody>
              ${rows.map((row) => `
                <tr class="results-row ${String(state.activeId) === String(row.id) ? "active" : ""}" data-id="${row.id}">
                  <td>
                    <div class="cell-name">${esc(row.name)}</div>
                    <div class="cell-sub">${esc(row.job_category || row.job_title || "Unknown title")}</div>
                  </td>
                  <td>
                    <div>${esc(row.job_title || "Unknown title")}</div>
                    <div class="cell-sub">${esc(row.confidence_score)}% confidence</div>
                  </td>
                  <td>${esc(row.company || "Independent")}</td>
                  <td>${esc(row.location || "Unknown location")}</td>
                  <td>${esc(row.email || "Unavailable")}</td>
                  <td>${esc(row.email_verification_status)}</td>
                  <td>${esc(row.contact_score)}/99</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      `;
      document.querySelectorAll(".results-row").forEach((node) => {
        node.addEventListener("click", () => loadProfile(node.dataset.id));
      });
    }

    function renderProfile(payload) {
      if (payload.error) {
        els.profilePanel.innerHTML = `<div class="eyebrow">Profile</div><h2>Not found</h2><div class="statusline">${esc(payload.error)}</div>`;
        return;
      }
      const c = payload.contact;
      const similar = (payload.similar_contacts || []).map((item) => `
        <div class="similar-card">
          <strong>${esc(item.name)}</strong>
          <div class="statusline">${esc(item.job_title)}</div>
          <div class="statusline">${esc(item.company)}</div>
        </div>
      `).join("") || '<div class="empty">No similar contacts yet.</div>';

      els.profilePanel.innerHTML = `
        <div class="eyebrow">Profile</div>
        <h2>${esc(c.name)}</h2>
        <div class="role">${esc(c.job_title || "Unknown title")}</div>
        <div class="chips">
          <span class="chip">${esc(c.email_verification_status)}</span>
          <span class="chip">${esc(c.contact_score)}/99 score</span>
          <span class="chip">${esc(c.confidence_score)}% confidence</span>
        </div>
        <div class="detail-list">
          <div class="detail"><div class="label">Email</div><div>${esc(c.email || "Unavailable")}</div></div>
          <div class="detail"><div class="label">Phone</div><div>${esc(c.phone || "Unavailable")}</div></div>
          <div class="detail"><div class="label">Company</div><div>${esc(c.company || "Independent")}</div></div>
          <div class="detail"><div class="label">Location</div><div>${esc(c.location || "Unknown")}</div></div>
          <div class="detail"><div class="label">Industry</div><div>${esc(c.industry || "Unknown")}</div></div>
          <div class="detail"><div class="label">Source</div><div>${esc(c.source || "Not recorded")}</div></div>
          <div class="detail"><div class="label">Skills</div><div>${esc(c.skills || "Not recorded")}</div></div>
          <div class="detail"><div class="label">Summary</div><div>${esc(c.summary || "No summary available")}</div></div>
        </div>
        <div class="detail">
          <div class="label">Similar Contacts</div>
          <div class="similar">${similar}</div>
        </div>
      `;
    }

    function renderAi(payload) {
      const suggestions = (payload.suggested_queries || []).map((item) => `
        <span class="chip ai-suggestion" data-query="${esc(item)}">${esc(item)}</span>
      `).join("") || '<span class="chip">No follow-up suggestions</span>';
      const insights = (payload.insights || []).map((item) => `<div class="statusline">${esc(item)}</div>`).join("") || '<div class="statusline">No extra insights returned.</div>';
      els.aiPanel.innerHTML = `
        <div class="rank-row">
          <strong>Summary</strong>
          <div class="statusline">${esc(payload.summary || "No summary returned.")}</div>
        </div>
        <div class="rank-row">
          <strong>Suggested Queries</strong>
          <div class="chips">${suggestions}</div>
        </div>
        <div class="rank-row">
          <strong>Insights</strong>
          ${insights}
        </div>
      `;
      document.querySelectorAll(".ai-suggestion").forEach((node) => {
        node.addEventListener("click", () => {
          els.query.value = node.dataset.query || "";
          state.activeId = null;
          runSearch(1);
        });
      });
    }

    async function fetchSuggestions() {
      const q = els.query.value.trim();
      if (q.length < 2) {
        els.suggestions.innerHTML = "";
        return;
      }
      const res = await fetch(`/dashboards/api/suggestions?q=${encodeURIComponent(q)}`, { cache: "no-store" });
      const data = await res.json();
      els.suggestions.innerHTML = (data.suggestions || []).map((item) => `<option value="${esc(item.label)}"></option>`).join("");
    }

    async function loadProfile(id) {
      state.activeId = id;
      const res = await fetch(`/dashboards/api/profile/${id}`, { cache: "no-store" });
      const data = await res.json();
      renderProfile(data);
      document.querySelectorAll(".results-row").forEach((node) => {
        node.classList.toggle("active", String(node.dataset.id) === String(id));
      });
    }

    async function runSearch(page = 1) {
      if (state.loading) return;
      state.loading = true;
      els.searchBtn.disabled = true;
      els.searchBtn.textContent = "Searching...";
      setFeedback("Running search...");
      try {
        const params = paramsFromState(page);
        const res = await fetch(`/dashboards/api/search?${params.toString()}`, { cache: "no-store" });
        if (!res.ok) {
          throw new Error(`Search failed with status ${res.status}`);
        }
        const data = await res.json();
        state.page = data.pagination.page;
        state.totalPages = data.pagination.total_pages;
        renderStats(data.summary, data.dataset, data.runtime);
        renderResults(data.results || []);
        renderDistribution(els.channelCoverage, (data.dataset || {}).channel_coverage || []);
        renderDistribution(els.topJobTitles, (data.dataset || {}).top_job_titles || []);
        renderDistribution(els.topIndustries, (data.dataset || {}).top_industries || []);
        renderDistribution(els.topCountries, (data.dataset || {}).top_countries || []);
        renderDistribution(els.sourceMix, (data.dataset || {}).source_mix || []);
        renderDistribution(els.verificationStatus, (data.dataset || {}).verification_status || []);
        renderDistribution(els.categories, data.categories || []);
        renderDistribution(els.geography, data.geography || []);
        renderRanked(els.trends, data.search_trends || []);
        renderRanked(els.mostViewed, data.most_viewed || []);
        els.matchMeta.textContent = `Updated ${new Date(data.refreshed_at).toLocaleString()}`;
        els.pageMeta.textContent = `Showing top ${fmt(data.results.length || 0)} · Page ${data.pagination.page} of ${data.pagination.total_pages} · ${fmt(data.pagination.total_matches)} contacts`;
        setFeedback(`Loaded ${fmt(data.results.length || 0)} visible results from ${(data.runtime || {}).source_table || "emails"} for "${els.query.value.trim() || "current filters"}".`);
        if (data.results && data.results.length && !state.activeId) {
          await loadProfile(data.results[0].id);
        }
        els.prevPage.disabled = state.page <= 1;
        els.nextPage.disabled = state.page >= state.totalPages;
      } catch (error) {
        console.error(error);
        setFeedback(error.message || "Search failed.", "error");
        els.results.innerHTML = '<div class="empty">Search failed. Try the query again.</div>';
      } finally {
        state.loading = false;
        els.searchBtn.disabled = false;
        els.searchBtn.textContent = "Search";
      }
    }

    async function runAiAssist() {
      els.aiPanel.innerHTML = '<div class="empty">Gemma is analyzing the current result set.</div>';
      const params = paramsFromState(1);
      const res = await fetch(`/dashboards/api/ai/search-assist?${params.toString()}`, { cache: "no-store" });
      const data = await res.json();
      renderAi(data);
    }

    function exportCurrentSearch() {
      const params = paramsFromState(1);
      window.location.href = `/dashboards/export.csv?${params.toString()}`;
    }

    function applyTheme(theme) {
      document.body.dataset.theme = theme;
      localStorage.setItem("prospect-dashboard-theme", theme);
    }

    els.searchForm.addEventListener("submit", (event) => {
      event.preventDefault();
      state.activeId = null;
      runSearch(1);
    });
    els.aiBtn.addEventListener("click", runAiAssist);
    els.exportBtn.addEventListener("click", exportCurrentSearch);
    els.inlineExportBtn.addEventListener("click", exportCurrentSearch);
    els.prevPage.addEventListener("click", () => runSearch(Math.max(1, state.page - 1)));
    els.nextPage.addEventListener("click", () => runSearch(Math.min(state.totalPages, state.page + 1)));
    els.query.addEventListener("input", fetchSuggestions);
    els.themeToggle.addEventListener("click", () => {
      applyTheme(document.body.dataset.theme === "dark" ? "light" : "dark");
    });

    applyTheme(localStorage.getItem("prospect-dashboard-theme") || "light");
  </script>
</body>
</html>"""
    replacements = {
        "__Q__": h(q),
        "__PROFESSION__": h(profession),
        "__INDUSTRY__": h(industry),
        "__LOCATION__": h(location),
        "__EMAIL_DOMAIN__": h(email_domain),
        "__COMPANY__": h(company),
        "__SOURCE_TABLE__": h(payload["runtime"]["source_table"]),
        "__FEEDBACK__": (
            f'Loaded {len(payload.get("results", []))} visible results from {payload["runtime"]["source_table"]}.'
            if payload.get("results")
            else f'Ready. Live source: {payload["runtime"]["source_table"]}.'
        ),
        "__STATS__": render_stats_html(payload["summary"], payload["dataset"], payload["runtime"]),
        "__CHANNEL_COVERAGE__": render_distribution_html(payload["dataset"].get("channel_coverage", [])),
        "__TOP_JOB_TITLES__": render_distribution_html(payload["dataset"].get("top_job_titles", [])),
        "__TOP_INDUSTRIES__": render_distribution_html(payload["dataset"].get("top_industries", [])),
        "__TOP_COUNTRIES__": render_distribution_html(payload["dataset"].get("top_countries", [])),
        "__SOURCE_MIX__": render_distribution_html(payload["dataset"].get("source_mix", [])),
        "__VERIFICATION_STATUS__": render_distribution_html(payload["dataset"].get("verification_status", [])),
        "__MATCH_META__": h(f'Updated {datetime.fromisoformat(payload["refreshed_at"]).astimezone().strftime("%Y-%m-%d %H:%M:%S")}'),
        "__RESULTS__": render_results_html(payload.get("results", []), first_result_id),
        "__PAGE_META__": h(
            f'Showing top {len(payload.get("results", []))} · Page {payload["pagination"]["page"]} of {payload["pagination"]["total_pages"]} · {payload["pagination"]["total_matches"]:,} contacts'
        ),
        "__CATEGORIES__": render_distribution_html(payload.get("categories", [])),
        "__GEOGRAPHY__": render_distribution_html(payload.get("geography", [])),
        "__PROFILE__": render_profile_html(profile_payload),
        "__TRENDS__": render_ranked_html(payload.get("search_trends", [])),
        "__MOST_VIEWED__": render_ranked_html(payload.get("most_viewed", [])),
    }
    for key, value in replacements.items():
        html_doc = html_doc.replace(key, value)
    return html_doc


@app.get("/dashboards/api/search")
def dashboard_search(
    q: str = Query("", alias="q"),
    profession: str = "",
    industry: str = "",
    location: str = "",
    email_domain: str = "",
    company: str = "",
    seniority: str = "",
    page: int = 1,
) -> Dict[str, Any]:
    return fetch_search_payload(q, profession, industry, location, email_domain, company, seniority, max(page, 1))


@app.get("/dashboards/api/profile/{contact_id}")
def dashboard_profile(contact_id: int) -> Dict[str, Any]:
    return fetch_profile(contact_id)


@app.get("/dashboards/api/suggestions")
def dashboard_suggestions(q: str = Query("", min_length=1)) -> Dict[str, Any]:
    prefix = normalize_space(q)
    like = f"{prefix}%"
    contains = f"%{prefix}%"

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        schema = load_runtime_schema(cur)
        source_table = source_table_sql(schema)
        title_union = (
            """
                SELECT DISTINCT p.canonical_job_title AS label, 'Profession' AS kind
                FROM prospect_enrichments p
                WHERE p.canonical_job_title IS NOT NULL AND p.canonical_job_title LIKE %s
                UNION
            """
            if schema.get("has_enrichment")
            else ""
        )
        title_params: List[Any] = [like] if schema.get("has_enrichment") else []
        cur.execute(
            f"""
            SELECT label, kind
            FROM (
                {title_union}
                SELECT DISTINCT e.Company_Name AS label, 'Company' AS kind
                FROM {source_table} e
                WHERE e.Company_Name IS NOT NULL AND e.Company_Name <> '' AND e.Company_Name LIKE %s
                UNION
                SELECT DISTINCT e.City AS label, 'City' AS kind
                FROM {source_table} e
                WHERE e.City IS NOT NULL AND e.City <> '' AND e.City LIKE %s
                UNION
                SELECT DISTINCT e.source AS label, 'Source' AS kind
                FROM {source_table} e
                WHERE e.source IS NOT NULL AND e.source <> '' AND e.source LIKE %s
            ) suggestions
            WHERE label IS NOT NULL AND label <> ''
            ORDER BY
                CASE WHEN label LIKE %s THEN 0 ELSE 1 END,
                CHAR_LENGTH(label),
                label
            LIMIT 10
            """,
            [*title_params, like, like, like, like],
        )
        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    return {"suggestions": rows}


@app.get("/dashboards/export.csv")
def dashboard_export(
    q: str = Query("", alias="q"),
    profession: str = "",
    industry: str = "",
    location: str = "",
    email_domain: str = "",
    company: str = "",
    seniority: str = "",
) -> Response:
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        schema = load_runtime_schema(cur)
        source_table = source_table_sql(schema)
        _enrichment_select_sql, enrichment_join_sql = build_enrichment_sql(schema)
        where_sql, params, _effective = build_search_filters(schema, q, profession, industry, location, email_domain, company, seniority)
        job_title_sql = (
            "COALESCE(NULLIF(p.canonical_job_title, ''), NULLIF(e.Job_title, ''))"
            if schema.get("has_enrichment")
            else "NULLIF(e.Job_title, '')"
        )
        industry_sql = (
            "COALESCE(NULLIF(p.canonical_industry, ''), NULLIF(e.Industry, ''), NULLIF(e.Company_Industry, ''))"
            if schema.get("has_enrichment")
            else "COALESCE(NULLIF(e.Industry, ''), NULLIF(e.Company_Industry, ''))"
        )
        confidence_sql = "p.normalization_confidence" if schema.get("has_enrichment") else "NULL"
        status_sql = "p.normalization_status" if schema.get("has_enrichment") else "NULL"
        order_sql = "COALESCE(p.normalization_confidence, 0) DESC, e.id DESC" if schema.get("has_enrichment") else "e.id DESC"
        cur.execute(
            f"""
            SELECT
                e.id,
                COALESCE(NULLIF(TRIM(e.Full_name), ''), CONCAT_WS(' ', NULLIF(TRIM(e.First_Name), ''), NULLIF(TRIM(e.Last_Name), ''))) AS full_name,
                e.Emails AS email,
                {job_title_sql} AS job_title,
                e.Company_Name AS company_name,
                {industry_sql} AS industry,
                e.Location AS location,
                e.Countries AS countries,
                e.source AS source,
                {confidence_sql} AS normalization_confidence,
                {status_sql} AS normalization_status
            FROM {source_table} e
            {enrichment_join_sql}
            {where_sql}
            ORDER BY {order_sql}
            LIMIT 5000
            """,
            params,
        )
        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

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
        row["normalization_confidence"] = round(to_float(row.get("normalization_confidence")) * 100, 1)
        writer.writerow(row)

    filename = f"prospect_dashboard_export_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        content=handle.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/dashboards/api/ai/search-assist")
async def dashboard_ai_assist(
    q: str = Query("", alias="q"),
    profession: str = "",
    industry: str = "",
    location: str = "",
    email_domain: str = "",
    company: str = "",
    seniority: str = "",
) -> Dict[str, Any]:
    payload = fetch_search_payload(q, profession, industry, location, email_domain, company, seniority, 1)
    if not payload["results"]:
        return {
            "summary": "No matching contacts were found for the current query.",
            "parsed_filters": payload["filters"],
            "suggested_queries": [],
            "insights": [],
        }
    prompt = build_ai_prompt(q, payload["filters"], payload["results"])
    model_output = await call_gemma_json(prompt)
    if not any(
        [
            str(model_output.get("summary", "")).strip() and model_output.get("summary") != "Gemma returned an empty response.",
            model_output.get("suggested_queries"),
            model_output.get("insights"),
        ]
    ):
        model_output = build_ai_fallback(payload)
    return {
        "summary": model_output.get("summary", ""),
        "parsed_filters": model_output.get("parsed_filters", {}),
        "suggested_queries": model_output.get("suggested_queries", []),
        "insights": model_output.get("insights", []),
        "model": OLLAMA_MODEL,
    }
