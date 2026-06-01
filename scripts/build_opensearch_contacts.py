#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any

import httpx
from sqlalchemy import text


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "app" if (ROOT / "app").exists() else ROOT
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.config import settings  # noqa: E402
from core.db import get_connection  # noqa: E402
from repositories.runtime import load_runtime_schema  # noqa: E402


MAPPING = {
    "settings": {
        "index": {
            "number_of_shards": 3,
            "number_of_replicas": 0,
            "refresh_interval": "-1",
        }
    },
    "mappings": {
        "dynamic": "false",
        "properties": {
            "contact_id": {"type": "long"},
            "full_name": {"type": "text"},
            "full_name_norm": {"type": "keyword", "ignore_above": 256},
            "email": {"type": "keyword", "ignore_above": 320},
            "email_domain": {"type": "keyword", "ignore_above": 191},
            "job_title": {"type": "text"},
            "job_title_norm": {"type": "keyword", "ignore_above": 256},
            "company_name": {"type": "text"},
            "company_name_norm": {"type": "keyword", "ignore_above": 256},
            "industry": {"type": "text"},
            "industry_norm": {"type": "keyword", "ignore_above": 256},
            "city": {"type": "keyword", "ignore_above": 120},
            "city_norm": {"type": "keyword", "ignore_above": 120},
            "region": {"type": "keyword", "ignore_above": 120},
            "region_norm": {"type": "keyword", "ignore_above": 120},
            "country": {"type": "keyword", "ignore_above": 120},
            "country_norm": {"type": "keyword", "ignore_above": 120},
            "source": {"type": "keyword", "ignore_above": 120},
            "source_norm": {"type": "keyword", "ignore_above": 120},
            "has_email": {"type": "boolean"},
            "has_mobile": {"type": "boolean"},
            "has_phone": {"type": "boolean"},
            "verification_status": {"type": "keyword", "ignore_above": 80},
            "quality_score": {"type": "integer"},
            "search_text": {"type": "text"},
            "updated_at": {"type": "date"},
        },
    },
}


def _request(client: httpx.Client, method: str, path: str, **kwargs: Any) -> httpx.Response:
    response = client.request(method, f"{settings.opensearch_url}{path}", **kwargs)
    response.raise_for_status()
    return response


def wait_for_opensearch(timeout_seconds: int) -> None:
    deadline = time.monotonic() + timeout_seconds
    with httpx.Client(timeout=5) as client:
        while time.monotonic() < deadline:
            try:
                response = client.get(f"{settings.opensearch_url}/_cluster/health")
                if response.status_code < 500:
                    return
            except Exception:
                pass
            time.sleep(2)
    raise RuntimeError("OpenSearch did not become reachable before timeout")


def create_index(client: httpx.Client, index_name: str, replace: bool) -> None:
    exists = client.head(f"{settings.opensearch_url}/{index_name}").status_code == 200
    if exists and replace:
        _request(client, "DELETE", f"/{index_name}")
        exists = False
    if exists:
        raise RuntimeError(f"Index {index_name} already exists. Use --replace to rebuild it.")
    _request(client, "PUT", f"/{index_name}", json=MAPPING)


def suppression_sql(schema: dict[str, Any]) -> str:
    clauses = ["COALESCE(TRIM(i.email), '') <> ''"]
    if schema.get("has_email_suppressions"):
        clauses.append("NOT EXISTS (SELECT 1 FROM email_suppressions s WHERE LOWER(s.email) = LOWER(i.email) LIMIT 1)")
    if schema.get("has_suppressed_emails"):
        clauses.append("NOT EXISTS (SELECT 1 FROM suppressed_emails s WHERE LOWER(s.email) = LOWER(i.email) LIMIT 1)")
    if schema.get("has_contact_suppressions"):
        clauses.append("NOT EXISTS (SELECT 1 FROM contact_suppressions s WHERE s.contact_id = i.contact_id LIMIT 1)")
    return " AND ".join(clauses)


def doc_from_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "contact_id": int(row.get("contact_id") or 0),
        "full_name": row.get("full_name") or "",
        "full_name_norm": row.get("full_name_norm") or "",
        "email": row.get("email") or "",
        "email_domain": row.get("email_domain") or "",
        "job_title": row.get("job_title") or "",
        "job_title_norm": row.get("job_title_norm") or "",
        "company_name": row.get("company_name") or "",
        "company_name_norm": row.get("company_name_norm") or "",
        "industry": row.get("industry") or "",
        "industry_norm": row.get("industry_norm") or "",
        "city": row.get("city") or "",
        "city_norm": row.get("city_norm") or "",
        "region": row.get("region") or "",
        "region_norm": row.get("region_norm") or "",
        "country": row.get("country") or "",
        "country_norm": row.get("country_norm") or "",
        "source": row.get("source") or "",
        "source_norm": row.get("source_norm") or "",
        "has_email": bool(row.get("has_email")),
        "has_mobile": bool(row.get("has_mobile")),
        "has_phone": bool(row.get("has_phone")),
        "verification_status": row.get("verification_status") or "unverified",
        "quality_score": int(row.get("quality_score") or 0),
        "search_text": row.get("search_text") or "",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def bulk_index(client: httpx.Client, index_name: str, rows: list[dict[str, Any]]) -> None:
    lines: list[str] = []
    for row in rows:
        contact_id = int(row.get("contact_id") or 0)
        lines.append(json.dumps({"index": {"_index": index_name, "_id": contact_id}}, separators=(",", ":")))
        lines.append(json.dumps(doc_from_row(row), separators=(",", ":"), default=str))
    payload = "\n".join(lines) + "\n"
    response = _request(
        client,
        "POST",
        "/_bulk",
        content=payload,
        headers={"Content-Type": "application/x-ndjson"},
        timeout=60,
    )
    data = response.json()
    if data.get("errors"):
        items = data.get("items") or []
        first_error = next((item for item in items if (item.get("index") or {}).get("error")), {})
        raise RuntimeError(f"Bulk index failed: {first_error}")


def switch_alias(client: httpx.Client, index_name: str, alias_name: str) -> None:
    existing = client.get(f"{settings.opensearch_url}/_alias/{alias_name}")
    actions: list[dict[str, Any]] = []
    if existing.status_code == 200:
        for existing_index in (existing.json() or {}).keys():
            actions.append({"remove": {"index": existing_index, "alias": alias_name}})
    elif existing.status_code not in {404}:
        existing.raise_for_status()
    actions.append({"add": {"index": index_name, "alias": alias_name}})
    _request(
        client,
        "POST",
        "/_aliases",
        json={"actions": actions},
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the OpenSearch contact index from contact_search_index.")
    parser.add_argument("--alias", default=settings.opensearch_index)
    parser.add_argument("--index-name", default="")
    parser.add_argument("--batch-size", type=int, default=5000)
    parser.add_argument("--max-rows", type=int, default=0)
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--switch-alias", action="store_true")
    parser.add_argument("--wait-seconds", type=int, default=120)
    args = parser.parse_args()

    wait_for_opensearch(args.wait_seconds)
    index_name = args.index_name or f"{args.alias}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    schema = load_runtime_schema()
    where_sql = suppression_sql(schema)
    select_sql = text(
        f"""
        SELECT
          i.contact_id, i.full_name, i.full_name_norm, i.email, i.email_domain,
          i.job_title, i.job_title_norm, i.company_name, i.company_name_norm,
          i.industry, i.industry_norm, i.city, i.city_norm, i.region, i.region_norm,
          i.country, i.country_norm, i.source, i.source_norm, i.has_email, i.has_mobile,
          i.has_phone, i.verification_status, i.quality_score, i.search_text
        FROM {settings.search_index_table} i
        WHERE i.contact_id > :last_id AND {where_sql}
        ORDER BY i.contact_id
        LIMIT :batch_size
        """
    )

    total = 0
    last_id = 0
    started_at = time.monotonic()
    with httpx.Client(timeout=60) as client:
        create_index(client, index_name, args.replace)
        with get_connection() as connection:
            while True:
                batch_size = args.batch_size
                if args.max_rows:
                    remaining = args.max_rows - total
                    if remaining <= 0:
                        break
                    batch_size = min(batch_size, remaining)
                result = connection.execute(select_sql, {"last_id": last_id, "batch_size": batch_size})
                rows = [dict(row) for row in result.mappings().all()]
                if not rows:
                    break
                bulk_index(client, index_name, rows)
                total += len(rows)
                last_id = int(rows[-1]["contact_id"])
                elapsed = max(time.monotonic() - started_at, 1)
                print(
                    f"indexed={total:,} last_id={last_id:,} rate={total / elapsed:,.0f}/s index={index_name}",
                    flush=True,
                )

        _request(client, "PUT", f"/{index_name}/_settings", json={"index": {"refresh_interval": "1s"}})
        _request(client, "POST", f"/{index_name}/_refresh")
        if args.switch_alias and not args.max_rows:
            switch_alias(client, index_name, args.alias)
            print(f"alias {args.alias} -> {index_name}", flush=True)
        else:
            print(f"built {index_name}; alias not switched", flush=True)


if __name__ == "__main__":
    main()
