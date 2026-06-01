#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

from sqlalchemy import text
from sqlalchemy.exc import DatabaseError


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "app" if (ROOT / "app").exists() else ROOT
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.config import settings  # noqa: E402
from core.db import begin_transaction, fetch_all, fetch_one  # noqa: E402


UPSERT_MISSING_SQL = """
INSERT INTO contact_search_index (
  contact_id, full_name, full_name_norm, email, email_domain, job_title, job_title_norm,
  company_name, company_name_norm, industry, industry_norm, city, city_norm,
  region, region_norm, country, country_norm, source, source_norm,
  has_email, has_mobile, has_phone, verification_status, quality_score, row_checksum, updated_at, search_text
)
SELECT
  e.id,
  LEFT(TRIM(COALESCE(e.Full_name, CONCAT_WS(' ', e.First_Name, e.Last_Name))), 191),
  LEFT(LOWER(TRIM(COALESCE(e.Full_name, CONCAT_WS(' ', e.First_Name, e.Last_Name)))), 191),
  LEFT(TRIM(COALESCE(e.Emails, '')), 255),
  LEFT(LOWER(SUBSTRING_INDEX(TRIM(COALESCE(e.Emails, '')), '@', -1)), 191),
  LEFT(TRIM(COALESCE(e.Job_title, '')), 191),
  LEFT(LOWER(TRIM(COALESCE(e.Job_title, ''))), 191),
  LEFT(TRIM(COALESCE(e.Company_Name, '')), 191),
  LEFT(LOWER(TRIM(COALESCE(e.Company_Name, ''))), 191),
  LEFT(TRIM(COALESCE(e.Industry, e.Company_Industry, '')), 191),
  LEFT(LOWER(TRIM(COALESCE(e.Industry, e.Company_Industry, ''))), 191),
  LEFT(TRIM(COALESCE(e.City, '')), 120),
  LEFT(LOWER(TRIM(COALESCE(e.City, ''))), 120),
  LEFT(TRIM(COALESCE(e.Region, '')), 120),
  LEFT(LOWER(TRIM(COALESCE(e.Region, ''))), 120),
  LEFT(TRIM(COALESCE(e.Countries, '')), 120),
  LEFT(LOWER(TRIM(COALESCE(e.Countries, ''))), 120),
  LEFT(TRIM(COALESCE(e.source, '')), 120),
  LEFT(LOWER(TRIM(COALESCE(e.source, ''))), 120),
  CASE WHEN COALESCE(TRIM(e.Emails), '') <> '' THEN 1 ELSE 0 END,
  CASE WHEN COALESCE(TRIM(e.Mobile), '') <> '' THEN 1 ELSE 0 END,
  CASE WHEN COALESCE(TRIM(e.Phone_numbers), '') <> '' THEN 1 ELSE 0 END,
  NULL,
  LEAST(
    99,
    20
      + CASE WHEN COALESCE(TRIM(e.Emails), '') <> '' THEN 15 ELSE 0 END
      + CASE WHEN COALESCE(TRIM(e.Mobile), '') <> '' OR COALESCE(TRIM(e.Phone_numbers), '') <> '' THEN 10 ELSE 0 END
      + CASE WHEN COALESCE(TRIM(e.source), '') <> '' THEN 8 ELSE 0 END
      + CASE WHEN COALESCE(TRIM(e.Job_title), '') <> '' THEN 8 ELSE 0 END
  ),
  UNHEX(MD5(CONCAT_WS('|', e.Emails, e.Job_title, e.Company_Name, e.City, e.Countries, e.source))),
  UTC_TIMESTAMP(),
  LOWER(CONCAT_WS(' ', e.Full_name, e.Job_title, e.Company_Name, e.Industry, e.Company_Industry, e.City, e.Countries, e.source))
FROM {source_table} e
LEFT JOIN contact_search_index i ON i.contact_id = e.id
WHERE e.id BETWEEN :start_id AND :end_id
  AND i.contact_id IS NULL
ON DUPLICATE KEY UPDATE
  full_name = VALUES(full_name),
  full_name_norm = VALUES(full_name_norm),
  email = VALUES(email),
  email_domain = VALUES(email_domain),
  job_title = VALUES(job_title),
  job_title_norm = VALUES(job_title_norm),
  company_name = VALUES(company_name),
  company_name_norm = VALUES(company_name_norm),
  industry = VALUES(industry),
  industry_norm = VALUES(industry_norm),
  city = VALUES(city),
  city_norm = VALUES(city_norm),
  region = VALUES(region),
  region_norm = VALUES(region_norm),
  country = VALUES(country),
  country_norm = VALUES(country_norm),
  source = VALUES(source),
  source_norm = VALUES(source_norm),
  has_email = VALUES(has_email),
  has_mobile = VALUES(has_mobile),
  has_phone = VALUES(has_phone),
  quality_score = VALUES(quality_score),
  row_checksum = VALUES(row_checksum),
  updated_at = VALUES(updated_at),
  search_text = VALUES(search_text)
"""


def resolve_bounds(start_id: int | None, end_id: int | None) -> tuple[int, int]:
    lower = start_id
    upper = end_id
    if lower is None:
        row = fetch_one(f"SELECT COALESCE(MIN(id), 0) AS value FROM {settings.source_table}")
        lower = int((row or {}).get("value") or 0)
    if upper is None:
        row = fetch_one(f"SELECT COALESCE(MAX(id), 0) AS value FROM {settings.source_table}")
        upper = int((row or {}).get("value") or 0)
    return lower, upper


def next_missing_chunk(after_id: int, end_id: int, chunk_size: int) -> tuple[int, int, int] | None:
    sql = f"""
    SELECT e.id
    FROM {settings.source_table} e
    LEFT JOIN contact_search_index i ON i.contact_id = e.id
    WHERE e.id > :after_id
      AND e.id <= :end_id
      AND i.contact_id IS NULL
    ORDER BY e.id ASC
    LIMIT {int(chunk_size)}
    """
    rows = fetch_all(sql, {"after_id": after_id, "end_id": end_id})
    if not rows:
        return None
    ids = [int(row.get("id") or 0) for row in rows if int(row.get("id") or 0) > 0]
    if not ids:
        return None
    return ids[0], ids[-1], len(ids)


def is_retryable_db_error(exc: DatabaseError) -> bool:
    message = str(exc).lower()
    return "lock wait timeout exceeded" in message or "deadlock found" in message


def execute_gapfill_chunk(current_start: int, current_end: int, max_attempts: int = 5) -> None:
    delay_seconds = 2.0
    for attempt in range(1, max_attempts + 1):
        try:
            with begin_transaction() as connection:
                connection.execute(
                    text(UPSERT_MISSING_SQL.format(source_table=settings.source_table)),
                    {"start_id": current_start, "end_id": current_end},
                )
            return
        except DatabaseError as exc:
            if not is_retryable_db_error(exc) or attempt >= max_attempts:
                raise
            print(
                f"Retrying missing IDs {current_start}..{current_end} after transient DB error "
                f"on attempt {attempt}/{max_attempts}: {exc}",
                flush=True,
            )
            time.sleep(delay_seconds)
            delay_seconds = min(delay_seconds * 2, 20.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill missing rows in contact_search_index across the full source ID space.")
    parser.add_argument("--start-id", type=int)
    parser.add_argument("--end-id", type=int)
    parser.add_argument("--chunk-size", type=int, default=10000)
    args = parser.parse_args()

    chunk_size = max(1, args.chunk_size)
    start_id, end_id = resolve_bounds(args.start_id, args.end_id)

    if start_id <= 0 or end_id <= 0 or start_id > end_id:
        print(f"No work to do for bounds start_id={start_id} end_id={end_id}", flush=True)
        return

    anchor_id = max(start_id - 1, 0)
    print(
        f"Starting contact_search_index gap-fill from {start_id} to {end_id} "
        f"using missing-row chunks of {chunk_size}.",
        flush=True,
    )

    while True:
        bounds = next_missing_chunk(anchor_id, end_id, chunk_size)
        if bounds is None:
            break
        current_start, current_end, row_count = bounds
        execute_gapfill_chunk(current_start, current_end)
        print(
            f"Filled missing contact_search_index IDs {current_start}..{current_end} "
            f"covering {row_count} missing source rows",
            flush=True,
        )
        anchor_id = current_end

    print("contact_search_index gap-fill completed.", flush=True)


if __name__ == "__main__":
    main()
