#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "app" if (ROOT / "app").exists() else ROOT
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.db import fetch_all, fetch_one  # noqa: E402
from repositories.runtime import load_runtime_schema  # noqa: E402


def build_range_clause(alias: str, start_id: int | None, end_id: int | None) -> tuple[str, dict[str, Any]]:
    clauses: list[str] = []
    params: dict[str, Any] = {}

    if start_id is not None:
        clauses.append(f"{alias} >= :start_id")
        params["start_id"] = start_id
    if end_id is not None:
        clauses.append(f"{alias} <= :end_id")
        params["end_id"] = end_id

    return ("WHERE " + " AND ".join(clauses)) if clauses else "", params


def append_predicate(where_sql: str, predicate: str) -> str:
    if where_sql:
        return f"{where_sql} AND {predicate}"
    return f"WHERE {predicate}"


def checksum_expression(alias: str) -> str:
    return (
        f"UNHEX(MD5(CONCAT_WS('|', {alias}.Emails, {alias}.Job_title, {alias}.Company_Name, "
        f"{alias}.City, {alias}.Countries, {alias}.source)))"
    )


def fetch_table_stats(table_name: str, id_column: str, start_id: int | None, end_id: int | None) -> dict[str, int]:
    where_sql, params = build_range_clause(id_column, start_id, end_id)
    row = fetch_one(
        f"""
        SELECT
            COUNT(*) AS row_count,
            COALESCE(MIN({id_column}), 0) AS min_id,
            COALESCE(MAX({id_column}), 0) AS max_id
        FROM {table_name}
        {where_sql}
        """,
        params,
    ) or {}
    return {
        "row_count": int(row.get("row_count") or 0),
        "min_id": int(row.get("min_id") or 0),
        "max_id": int(row.get("max_id") or 0),
    }


def fetch_missing_rows(
    source_table: str,
    index_table: str,
    start_id: int | None,
    end_id: int | None,
    sample_limit: int,
) -> dict[str, Any]:
    where_sql, params = build_range_clause("e.id", start_id, end_id)
    missing_where = append_predicate(where_sql, "i.contact_id IS NULL")
    count_row = fetch_one(
        f"""
        SELECT COUNT(*) AS missing_count
        FROM {source_table} e
        LEFT JOIN {index_table} i ON i.contact_id = e.id
        {missing_where}
        """,
        params,
    ) or {}
    sample_rows = fetch_all(
        f"""
        SELECT e.id
        FROM {source_table} e
        LEFT JOIN {index_table} i ON i.contact_id = e.id
        {missing_where}
        ORDER BY e.id ASC
        LIMIT :sample_limit
        """,
        {**params, "sample_limit": sample_limit},
    )
    return {
        "count": int(count_row.get("missing_count") or 0),
        "sample_ids": [int(row.get("id") or 0) for row in sample_rows],
    }


def fetch_orphan_rows(
    source_table: str,
    index_table: str,
    start_id: int | None,
    end_id: int | None,
    sample_limit: int,
) -> dict[str, Any]:
    where_sql, params = build_range_clause("i.contact_id", start_id, end_id)
    orphan_where = append_predicate(where_sql, "e.id IS NULL")
    count_row = fetch_one(
        f"""
        SELECT COUNT(*) AS orphan_count
        FROM {index_table} i
        LEFT JOIN {source_table} e ON e.id = i.contact_id
        {orphan_where}
        """,
        params,
    ) or {}
    sample_rows = fetch_all(
        f"""
        SELECT i.contact_id
        FROM {index_table} i
        LEFT JOIN {source_table} e ON e.id = i.contact_id
        {orphan_where}
        ORDER BY i.contact_id ASC
        LIMIT :sample_limit
        """,
        {**params, "sample_limit": sample_limit},
    )
    return {
        "count": int(count_row.get("orphan_count") or 0),
        "sample_ids": [int(row.get("contact_id") or 0) for row in sample_rows],
    }


def fetch_stale_rows(
    source_table: str,
    index_table: str,
    start_id: int | None,
    end_id: int | None,
    sample_limit: int,
) -> dict[str, Any]:
    where_sql, params = build_range_clause("e.id", start_id, end_id)
    stale_where = append_predicate(where_sql, f"(i.row_checksum IS NULL OR i.row_checksum <> {checksum_expression('e')})")
    count_row = fetch_one(
        f"""
        SELECT COUNT(*) AS stale_count
        FROM {source_table} e
        INNER JOIN {index_table} i ON i.contact_id = e.id
        {stale_where}
        """,
        params,
    ) or {}
    sample_rows = fetch_all(
        f"""
        SELECT e.id
        FROM {source_table} e
        INNER JOIN {index_table} i ON i.contact_id = e.id
        {stale_where}
        ORDER BY e.id ASC
        LIMIT :sample_limit
        """,
        {**params, "sample_limit": sample_limit},
    )
    return {
        "count": int(count_row.get("stale_count") or 0),
        "sample_ids": [int(row.get("id") or 0) for row in sample_rows],
    }


def build_report(
    start_id: int | None,
    end_id: int | None,
    sample_limit: int,
    include_stale: bool,
) -> dict[str, Any]:
    schema = load_runtime_schema()
    source_table = str(schema["source_table"])
    index_table = str(schema["search_index_table"])

    report: dict[str, Any] = {
        "tables": {
            "source_table": source_table,
            "search_index_table": index_table,
        },
        "range": {
            "start_id": start_id,
            "end_id": end_id,
        },
        "search_index_present": bool(schema.get("has_search_index")),
    }

    if not schema.get("has_search_index"):
        report["ready_for_cutover"] = False
        report["blockers"] = [f"Search index table `{index_table}` does not exist."]
        return report

    source_stats = fetch_table_stats(source_table, "id", start_id, end_id)
    index_stats = fetch_table_stats(index_table, "contact_id", start_id, end_id)
    missing = fetch_missing_rows(source_table, index_table, start_id, end_id, sample_limit)
    orphan = fetch_orphan_rows(source_table, index_table, start_id, end_id, sample_limit)

    stale: dict[str, Any] | None = None
    if include_stale:
        stale = fetch_stale_rows(source_table, index_table, start_id, end_id, sample_limit)

    source_count = source_stats["row_count"]
    index_count = index_stats["row_count"]
    coverage_pct = round((index_count / source_count) * 100, 4) if source_count else 0.0

    blockers: list[str] = []
    if source_count == 0:
        blockers.append("Source range contains zero rows.")
    if missing["count"] > 0:
        blockers.append(f"{missing['count']:,} source rows are missing from the search index.")
    if orphan["count"] > 0:
        blockers.append(f"{orphan['count']:,} indexed rows no longer exist in the source table.")
    if stale is not None and stale["count"] > 0:
        blockers.append(f"{stale['count']:,} indexed rows have stale row checksums.")

    report.update(
        {
            "source": source_stats,
            "search_index": index_stats,
            "coverage": {
                "indexed_vs_source_pct": coverage_pct,
                "missing_rows": missing,
                "orphan_rows": orphan,
                "stale_rows": stale if include_stale else {"checked": False},
            },
            "ready_for_cutover": len(blockers) == 0 and source_count > 0,
            "blockers": blockers,
        }
    )
    return report


def print_human_report(report: dict[str, Any]) -> None:
    tables = report["tables"]
    source = report.get("source") or {}
    search_index = report.get("search_index") or {}
    coverage = report.get("coverage") or {}
    missing = coverage.get("missing_rows") or {}
    orphan = coverage.get("orphan_rows") or {}
    stale = coverage.get("stale_rows") or {}

    print("Contact Search Index Readiness")
    print(f"Source table: {tables['source_table']}")
    print(f"Index table: {tables['search_index_table']}")
    print(
        "Range: "
        f"{report['range'].get('start_id') if report['range'].get('start_id') is not None else 'start'}"
        " .. "
        f"{report['range'].get('end_id') if report['range'].get('end_id') is not None else 'end'}"
    )
    print(f"Search index present: {'yes' if report.get('search_index_present') else 'no'}")

    if source:
        print(
            f"Source rows: {source.get('row_count', 0):,} "
            f"(min_id={source.get('min_id', 0):,}, max_id={source.get('max_id', 0):,})"
        )
    if search_index:
        print(
            f"Index rows: {search_index.get('row_count', 0):,} "
            f"(min_id={search_index.get('min_id', 0):,}, max_id={search_index.get('max_id', 0):,})"
        )
    if coverage:
        print(f"Coverage: {coverage.get('indexed_vs_source_pct', 0.0)}%")
        print(
            f"Missing rows: {int((missing or {}).get('count') or 0):,} "
            f"sample={((missing or {}).get('sample_ids') or [])}"
        )
        print(
            f"Orphan rows: {int((orphan or {}).get('count') or 0):,} "
            f"sample={((orphan or {}).get('sample_ids') or [])}"
        )
        if stale.get("checked") is False:
            print("Stale rows: not checked")
        else:
            print(
                f"Stale rows: {int((stale or {}).get('count') or 0):,} "
                f"sample={((stale or {}).get('sample_ids') or [])}"
            )

    blockers = report.get("blockers") or []
    print(f"Ready for cutover: {'yes' if report.get('ready_for_cutover') else 'no'}")
    if blockers:
        print("Blockers:")
        for blocker in blockers:
            print(f"- {blocker}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Report whether contact_search_index is ready to replace legacy search."
    )
    parser.add_argument("--start-id", type=int)
    parser.add_argument("--end-id", type=int)
    parser.add_argument("--sample-limit", type=int, default=10)
    parser.add_argument("--include-stale", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--fail-if-not-ready", action="store_true")
    args = parser.parse_args()

    sample_limit = max(1, min(args.sample_limit, 100))
    report = build_report(
        start_id=args.start_id,
        end_id=args.end_id,
        sample_limit=sample_limit,
        include_stale=args.include_stale,
    )

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print_human_report(report)

    if args.fail_if_not_ready and not report.get("ready_for_cutover"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
