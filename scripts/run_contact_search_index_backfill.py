#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from sqlalchemy import text


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "app" if (ROOT / "app").exists() else ROOT
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.config import settings  # noqa: E402
from core.db import begin_transaction, fetch_all, fetch_one  # noqa: E402
from scripts.backfill_contact_search_index import UPSERT_SQL  # noqa: E402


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


def resolve_resume_anchor(start_id: int) -> int:
    row = fetch_one("SELECT COALESCE(MAX(contact_id), 0) AS value FROM contact_search_index")
    current_max = int((row or {}).get("value") or 0)
    if current_max >= start_id:
        return current_max
    return max(start_id - 1, 0)


def next_chunk_bounds(after_id: int, end_id: int, chunk_size: int) -> tuple[int, int, int] | None:
    sql = f"""
    SELECT id
    FROM {settings.source_table}
    WHERE id > :after_id
      AND id <= :end_id
    ORDER BY id ASC
    LIMIT {int(chunk_size)}
    """
    rows = fetch_all(sql, {"after_id": after_id, "end_id": end_id})
    if not rows:
        return None
    ids = [int(row.get("id") or 0) for row in rows if int(row.get("id") or 0) > 0]
    if not ids:
        return None
    return ids[0], ids[-1], len(ids)


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill contact_search_index by actual source rows.")
    parser.add_argument("--start-id", type=int)
    parser.add_argument("--end-id", type=int)
    parser.add_argument("--chunk-size", type=int, default=250000)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    chunk_size = max(1, args.chunk_size)
    start_id, end_id = resolve_bounds(args.start_id, args.end_id)
    anchor_id = resolve_resume_anchor(start_id) if args.resume else max(start_id - 1, 0)

    if start_id <= 0 or end_id <= 0 or start_id > end_id:
        print(f"No work to do for bounds start_id={start_id} end_id={end_id}")
        return

    print(
        f"Starting contact_search_index backfill from anchor {anchor_id} to {end_id} "
        f"using actual-row chunks of {chunk_size}."
    )

    while True:
        bounds = next_chunk_bounds(anchor_id, end_id, chunk_size)
        if bounds is None:
            break
        current_start, current_end, row_count = bounds
        with begin_transaction() as connection:
            connection.execute(
                text(UPSERT_SQL.format(source_table=settings.source_table)),
                {"start_id": current_start, "end_id": current_end},
            )
        print(
            f"Backfilled contact_search_index for IDs {current_start}..{current_end} "
            f"covering {row_count} source rows"
        )
        anchor_id = current_end

    print("contact_search_index backfill completed.")


if __name__ == "__main__":
    main()
