#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from sqlalchemy import text

import sys


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "app" if (ROOT / "app").exists() else ROOT
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.db import begin_transaction  # noqa: E402
from repositories.events import ensure_runtime_tables  # noqa: E402
from repositories.runtime import reset_runtime_cache  # noqa: E402


def main() -> None:
    sql_path = ROOT / "sql" / "search_architecture.sql"
    script = sql_path.read_text()
    statements = [statement.strip() for statement in script.split(";") if statement.strip()]
    ensure_runtime_tables()
    with begin_transaction() as connection:
        for statement in statements:
            connection.execute(text(statement))
    reset_runtime_cache()
    print("Search architecture schema ensured.")


if __name__ == "__main__":
    main()
