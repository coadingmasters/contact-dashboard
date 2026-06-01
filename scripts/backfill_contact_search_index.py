#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import time
import sys

from sqlalchemy import text
from sqlalchemy.exc import DatabaseError


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "app" if (ROOT / "app").exists() else ROOT
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.config import settings  # noqa: E402
from core.db import begin_transaction  # noqa: E402


RETRYABLE_MYSQL_ERROR_CODES = {1205, 1213}
MAX_RETRIES = 5
RETRY_SLEEP_SECONDS = 5


UPSERT_SQL = """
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
WHERE e.id BETWEEN :start_id AND :end_id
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill contact_search_index in ID chunks.")
    parser.add_argument("--start-id", type=int, required=True)
    parser.add_argument("--end-id", type=int, required=True)
    args = parser.parse_args()

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with begin_transaction() as connection:
                connection.execute(
                    text(UPSERT_SQL.format(source_table=settings.source_table)),
                    {"start_id": args.start_id, "end_id": args.end_id},
                )
            break
        except DatabaseError as exc:
            error_code = getattr(getattr(exc, "orig", None), "errno", None)
            if error_code not in RETRYABLE_MYSQL_ERROR_CODES or attempt == MAX_RETRIES:
                raise
            print(
                f"Retryable MySQL error {error_code} for IDs {args.start_id}..{args.end_id}; "
                f"retrying in {RETRY_SLEEP_SECONDS}s (attempt {attempt}/{MAX_RETRIES})",
                flush=True,
            )
            time.sleep(RETRY_SLEEP_SECONDS)
    print(f"Backfilled contact_search_index for IDs {args.start_id}..{args.end_id}")


if __name__ == "__main__":
    main()
