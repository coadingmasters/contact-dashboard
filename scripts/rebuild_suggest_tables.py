#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path
import sys

from sqlalchemy import text


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "app" if (ROOT / "app").exists() else ROOT
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.config import settings  # noqa: E402
from core.db import begin_transaction  # noqa: E402


TERM_LIMIT = 191
DISPLAY_LIMIT = 191


def rebuild_table(table_name: str, value_expr: str) -> None:
    term_expr = f"LEFT(LOWER(TRIM(COALESCE({value_expr}, ''))), {TERM_LIMIT})"
    display_expr = f"LEFT(TRIM(COALESCE({value_expr}, '')), {DISPLAY_LIMIT})"
    with begin_transaction() as connection:
        connection.execute(text(f"TRUNCATE TABLE {table_name}"))
        connection.execute(
            text(
                f"""
                INSERT INTO {table_name} (term_norm, display_value, doc_count, popularity_score, updated_at)
                SELECT
                  {term_expr} AS term_norm,
                  {display_expr} AS display_value,
                  COUNT(*) AS doc_count,
                  COUNT(*) AS popularity_score,
                  UTC_TIMESTAMP() AS updated_at
                FROM {settings.source_table}
                WHERE {term_expr} <> ''
                GROUP BY {term_expr}, {display_expr}
                ORDER BY COUNT(*) DESC, {display_expr} ASC
                """
            )
        )


def main() -> None:
    rebuild_table("suggest_titles", "Job_title")
    rebuild_table("suggest_companies", "Company_Name")
    rebuild_table("suggest_cities", "City")
    rebuild_table("suggest_sources", "source")
    print("Suggest tables rebuilt.")


if __name__ == "__main__":
    main()
