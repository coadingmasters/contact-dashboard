from __future__ import annotations

import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone

import mysql.connector


SOURCE_TABLE = os.getenv("DASHBOARD_SOURCE_TABLE", "emails_with_jobs_20260411")
BREAKDOWN_TABLE = "prospect_dashboard_dataset_breakdowns"
FACET_CACHE_TABLE = "search_facet_cache"
TOP_LIMIT = 10

STATE_NAMES = {
    "alabama",
    "alaska",
    "arizona",
    "arkansas",
    "california",
    "colorado",
    "connecticut",
    "delaware",
    "district of columbia",
    "florida",
    "georgia",
    "hawaii",
    "idaho",
    "illinois",
    "indiana",
    "iowa",
    "kansas",
    "kentucky",
    "louisiana",
    "maine",
    "maryland",
    "massachusetts",
    "michigan",
    "minnesota",
    "mississippi",
    "missouri",
    "montana",
    "nebraska",
    "nevada",
    "new hampshire",
    "new jersey",
    "new mexico",
    "new york",
    "north carolina",
    "north dakota",
    "ohio",
    "oklahoma",
    "oregon",
    "pennsylvania",
    "rhode island",
    "south carolina",
    "south dakota",
    "tennessee",
    "texas",
    "utah",
    "vermont",
    "virginia",
    "washington",
    "west virginia",
    "wisconsin",
    "wyoming",
}


def normalize_label(value: str) -> str:
    value = re.sub(r"\s+", " ", value.strip().lower())
    return value


def display_label(value: str) -> str:
    return " ".join(part.capitalize() for part in value.split())


def parse_us_location(location: str | None) -> tuple[str, str] | None:
    if not location:
        return None
    parts = [normalize_label(part) for part in str(location).split(",")]
    parts = [part for part in parts if part]
    if len(parts) < 3 or parts[-1] != "united states":
        return None
    city = parts[0]
    state = parts[-2]
    if not city or state not in STATE_NAMES:
        return None
    return city, state


def connect():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("DB_PORT", "3306")),
        database=os.environ.get("DB_NAME"),
        user=os.environ.get("DB_USER"),
        password=os.environ.get("DB_PASSWORD"),
        connection_timeout=5,
    )


def main() -> int:
    started = time.time()
    city_counts: Counter[str] = Counter()
    state_counts: Counter[str] = Counter()

    conn = connect()
    cursor = conn.cursor(buffered=False)
    cursor.execute(
        f"""
        SELECT Location
        FROM {SOURCE_TABLE}
        WHERE Location LIKE '%,%, united states%'
        """
    )

    scanned = 0
    matched = 0
    for (location,) in cursor:
        scanned += 1
        parsed = parse_us_location(location)
        if parsed:
            city, state = parsed
            city_counts[city] += 1
            state_counts[state] += 1
            matched += 1
        if scanned % 1_000_000 == 0:
            print(
                f"progress scanned={scanned:,} matched={matched:,} elapsed={time.time() - started:.1f}s",
                flush=True,
            )
    cursor.close()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_table = f"{BREAKDOWN_TABLE}_geo_backup_{stamp}"
    write_cursor = conn.cursor()
    write_cursor.execute(f"CREATE TABLE {backup_table} LIKE {BREAKDOWN_TABLE}")
    write_cursor.execute(
        f"""
        INSERT INTO {backup_table}
        SELECT *
        FROM {BREAKDOWN_TABLE}
        WHERE source_table = %s
          AND section_name IN ('top_states', 'top_cities')
        """,
        (SOURCE_TABLE,),
    )
    write_cursor.execute(
        f"""
        DELETE FROM {BREAKDOWN_TABLE}
        WHERE source_table = %s
          AND section_name IN ('top_states', 'top_cities')
        """,
        (SOURCE_TABLE,),
    )

    refreshed_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    rows = []
    for section_name, counter in (("top_states", state_counts), ("top_cities", city_counts)):
        for sort_order, (label, total) in enumerate(counter.most_common(TOP_LIMIT), start=1):
            rows.append((SOURCE_TABLE, section_name, sort_order, display_label(label), int(total), refreshed_at))
    write_cursor.executemany(
        f"""
        INSERT INTO {BREAKDOWN_TABLE} (source_table, section_name, sort_order, label, total, refreshed_at)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
          sort_order = VALUES(sort_order),
          total = VALUES(total),
          refreshed_at = VALUES(refreshed_at)
        """,
        rows,
    )

    try:
        write_cursor.execute(f"TRUNCATE TABLE {FACET_CACHE_TABLE}")
    except mysql.connector.Error as exc:
        print(f"cache_clear_warning={exc}", flush=True)

    conn.commit()
    write_cursor.close()
    conn.close()

    print(f"backup_table={backup_table}", flush=True)
    print(f"scanned={scanned:,}", flush=True)
    print(f"matched={matched:,}", flush=True)
    print(f"top_states={[(display_label(k), v) for k, v in state_counts.most_common(10)]}", flush=True)
    print(f"top_cities={[(display_label(k), v) for k, v in city_counts.most_common(10)]}", flush=True)
    print(f"elapsed={time.time() - started:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
