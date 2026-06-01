from __future__ import annotations

from core.db import fetch_one
from repositories.runtime import load_runtime_schema


def fetch_profile(contact_id: int) -> dict[str, object] | None:
    schema = load_runtime_schema()
    sql = f"""
    SELECT
        e.id AS id,
        COALESCE(NULLIF(TRIM(e.Full_name), ''), CONCAT_WS(' ', NULLIF(TRIM(e.First_Name), ''), NULLIF(TRIM(e.Last_Name), '')), 'Unnamed contact') AS name,
        COALESCE(TRIM(e.Emails), '') AS email,
        COALESCE(NULLIF(TRIM(e.Mobile), ''), NULLIF(TRIM(e.Phone_numbers), ''), '') AS phone,
        COALESCE(TRIM(e.Company_Name), '') AS company,
        COALESCE(TRIM(e.Job_title), '') AS job_title,
        COALESCE(TRIM(e.Industry), TRIM(e.Company_Industry), '') AS industry,
        COALESCE(NULLIF(TRIM(e.Location), ''), NULLIF(TRIM(e.City), ''), NULLIF(TRIM(e.Countries), ''), 'Unknown location') AS location,
        COALESCE(TRIM(e.City), '') AS city,
        COALESCE(TRIM(e.Countries), '') AS countries,
        COALESCE(TRIM(e.source), '') AS source,
        COALESCE(TRIM(e.Skills), '') AS skills,
        COALESCE(TRIM(e.Years_Experience), '') AS years_experience,
        COALESCE(TRIM(e.Summary), '') AS summary
    FROM {schema["source_table"]} e
    WHERE e.id = :contact_id
    LIMIT 1
    """
    return fetch_one(sql, {"contact_id": contact_id})
