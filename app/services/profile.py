from __future__ import annotations

from typing import Any

from repositories.profile import fetch_profile as fetch_profile_row
from utils.text import normalize_space


def get_profile(contact_id: int) -> dict[str, Any]:
    row = fetch_profile_row(contact_id)
    if not row:
        return {"error": "Contact not found"}

    return {
        "contact": {
            "id": row.get("id"),
            "name": normalize_space(row.get("name")) or "Unnamed contact",
            "email": normalize_space(row.get("email")),
            "phone": normalize_space(row.get("phone")),
            "company": normalize_space(row.get("company")),
            "job_title": normalize_space(row.get("job_title")),
            "industry": normalize_space(row.get("industry")),
            "location": normalize_space(row.get("location")),
            "city": normalize_space(row.get("city")),
            "countries": normalize_space(row.get("countries")),
            "source": normalize_space(row.get("source")),
            "skills": normalize_space(row.get("skills")),
            "years_experience": normalize_space(row.get("years_experience")),
            "summary": normalize_space(row.get("summary")),
            "confidence_score": 0.0,
            "normalization_status": "",
            "review_code_primary": "",
            "email_verification_status": "unverified",
            "contact_score": 50,
        },
        "similar_contacts": [],
    }

