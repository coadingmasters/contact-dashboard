from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from utils.text import COMMON_EMAIL_DOMAINS, normalize_keyword, normalize_location_value, normalize_space, singularize_keyword_phrase


ROLE_HINT_TERMS = {
    "teacher",
    "owner",
    "manager",
    "engineer",
    "developer",
    "nurse",
    "doctor",
    "attorney",
    "lawyer",
    "paralegal",
    "broker",
    "realtor",
    "agent",
    "assistant",
    "director",
    "executive",
    "professor",
    "educator",
    "technician",
    "driver",
    "operator",
    "caregiver",
    "therapist",
    "marketer",
    "marketing",
    "sales",
    "consultant",
}


CONTACTABILITY_PATTERNS = [
    (r"\b(?:with|has|have)\s+(?:email\s*(?:\+|and)\s*phone|phone\s*(?:\+|and)\s*email|both)\b", "email_phone"),
    (r"\bemail\s*(?:\+|and)\s*phone\b", "email_phone"),
    (r"\bphone\s*(?:\+|and)\s*email\b", "email_phone"),
    (r"\b(?:without|no)\s+phone\b", "no_phone"),
    (r"\b(?:with|has|have)\s+(?:a\s+)?(?:mobile|cell)\b", "with_mobile"),
    (r"\b(?:with|has|have)\s+(?:a\s+)?phone\s+number\b", "with_phone_number"),
    (r"\b(?:with|has|have)\s+(?:a\s+)?phone\b", "with_phone"),
    (r"\b(?:with|has|have)\s+(?:an?\s+)?email\b", "with_email"),
]


def normalize_list(value: str = "") -> list[str]:
    return [
        normalize_space(item).lower()
        for item in re.split(r"[,;\n]+", value or "")
        if normalize_space(item)
    ][:20]


def normalize_bool(value: str = "", default: bool = False) -> bool:
    normalized = normalize_space(value).lower()
    if not normalized:
        return default
    return normalized in {"1", "true", "yes", "on", "apply", "applied"}


def normalize_date(value: str = "") -> str:
    normalized = normalize_space(value)
    if not normalized:
        return ""
    try:
        return datetime.fromisoformat(normalized[:10]).date().isoformat()
    except ValueError:
        return ""


def freshness_cutoff(value: str = "") -> str:
    normalized = normalize_space(value)
    if not normalized:
        return ""
    try:
        days = max(1, min(int(normalized), 3650))
    except ValueError:
        return ""
    return (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()


def normalize_contactability(value: str = "") -> str:
    return normalize_space(value).lower().replace("+", "_").replace(" ", "_").replace("-", "_")


def infer_profession_term(general_term: str, has_structured_context: bool) -> tuple[str, str]:
    normalized = singularize_keyword_phrase(general_term)
    if not normalized:
        return "", ""

    tokens = [token for token in re.findall(r"[a-z0-9]+", normalize_keyword(normalized)) if token]
    if not tokens or len(tokens) > 4:
        return normalized, ""

    if has_structured_context:
        return "", normalized

    if any(token in ROLE_HINT_TERMS for token in tokens):
        return "", normalized

    return normalized, ""


def parse_query_filters(
    query: str,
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
) -> dict[str, object]:
    original = normalize_space(query)
    cleaned = original
    lowered = original.lower()

    detected_location = ""
    detected_company = ""
    detected_email_domain = ""
    detected_contactability = ""

    location_match = re.search(r"\b(?:in|near|from)\s+([a-z0-9 .,'-]+?)(?=\s+(?:with|at)\b|$)", lowered)
    if location_match:
        detected_location = location_match.group(1).strip(" ,.")
        cleaned = re.sub(re.escape(location_match.group(0)), " ", cleaned, flags=re.IGNORECASE)

    company_match = re.search(r"\bat\s+([a-z0-9 .,&'-]+?)(?=\s+(?:in|with)\b|$)", lowered)
    if company_match:
        detected_company = company_match.group(1).strip(" ,.")
        cleaned = re.sub(re.escape(company_match.group(0)), " ", cleaned, flags=re.IGNORECASE)

    explicit_domain = re.search(r"@([a-z0-9.-]+\.[a-z]{2,})", lowered)
    if explicit_domain:
        detected_email_domain = explicit_domain.group(1)
    else:
        for token, mapped in COMMON_EMAIL_DOMAINS.items():
            if re.search(rf"\b{re.escape(token)}\b", lowered):
                detected_email_domain = mapped
                cleaned = re.sub(rf"\b{re.escape(token)}\b", " ", cleaned, flags=re.IGNORECASE)
                cleaned = re.sub(r"\bwith\b", " ", cleaned, flags=re.IGNORECASE)
                break

    for pattern, value in CONTACTABILITY_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            detected_contactability = value
            cleaned = re.sub(pattern, " ", cleaned, flags=re.IGNORECASE)
            break

    general_term = normalize_space(cleaned)
    explicit_profession = normalize_space(profession).lower()
    structured_context = bool(detected_location or detected_company or detected_email_domain)
    if explicit_profession:
        normalized_general_term = normalize_keyword(general_term)
        inferred_profession = explicit_profession
    else:
        normalized_general_term, inferred_profession = infer_profession_term(general_term, structured_context)

    return {
        "query": original,
        "general_term": normalized_general_term,
        "profession": inferred_profession,
        "industry": normalize_space(industry).lower(),
        "location": normalize_location_value(location or detected_location),
        "email_domain": normalize_space(email_domain or detected_email_domain).lstrip("@").lower(),
        "company": normalize_space(company or detected_company).lower(),
        "seniority": normalize_space(seniority).lower(),
        "city": normalize_space(city).lower(),
        "state": normalize_location_value(state),
        "zip_code": normalize_space(zip_code).lower(),
        "company_size": normalize_space(company_size).lower(),
        "source": normalize_space(source).lower(),
        "contactability": normalize_contactability(contactability) or detected_contactability,
        "show_all": normalize_bool(show_all, False),
        "homeowner_status": normalize_space(homeowner_status).lower(),
        "last_verified_after": normalize_date(last_verified_after),
        "last_updated_after": normalize_date(last_updated_after) or freshness_cutoff(freshness_days),
        "exclude_terms": normalize_list(exclude_terms),
        "exclude_profession": normalize_list(exclude_profession),
        "exclude_industry": normalize_list(exclude_industry),
        "exclude_company": normalize_list(exclude_company),
        "exclude_email_domain": [item.lstrip("@") for item in normalize_list(exclude_email_domain)],
        "exclude_company_size": normalize_list(exclude_company_size),
        "exclude_status": normalize_list(exclude_status),
        "apply_suppression": normalize_bool(apply_suppression, True),
        "campaign_use_case": normalize_space(campaign_use_case).lower(),
    }
