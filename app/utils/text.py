from __future__ import annotations

import re
from typing import Optional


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

KNOWN_COUNTRY_VALUES = {
    "australia",
    "canada",
    "india",
    "pakistan",
    "united arab emirates",
    "united kingdom",
    "united states",
}


def sanitize_identifier(value: Optional[str], fallback: str) -> str:
    candidate = str(value or fallback).strip()
    if not re.fullmatch(r"[A-Za-z0-9_]+", candidate):
        return fallback
    return candidate


def normalize_space(value: Optional[str]) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def normalize_keyword(value: Optional[str]) -> str:
    return normalize_space(value).lower()


def normalize_location_value(value: Optional[str]) -> str:
    cleaned = normalize_keyword(value).strip(" ,.")
    return LOCATION_ALIASES.get(cleaned, cleaned)


def is_country_location_value(value: Optional[str]) -> bool:
    return normalize_location_value(value) in KNOWN_COUNTRY_VALUES


def singularize_keyword_phrase(value: Optional[str]) -> str:
    words = [word for word in normalize_keyword(value).split(" ") if word]
    normalized_words: list[str] = []
    for word in words:
        if len(word) > 4 and word.endswith("ies"):
            normalized_words.append(word[:-3] + "y")
        elif len(word) > 4 and word.endswith("ses") and not word.endswith(("sses", "uses")):
            normalized_words.append(word[:-2])
        elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            normalized_words.append(word[:-1])
        else:
            normalized_words.append(word)
    return " ".join(normalized_words)


def build_fulltext_boolean_query(value: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", normalize_keyword(value))
    return " ".join(f"+{token}*" for token in tokens[:8])
