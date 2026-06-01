from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, URL

from core.config import settings


logger = logging.getLogger(__name__)


engine = create_engine(
    URL.create(
        "mysql+mysqlconnector",
        username=settings.db_user,
        password=settings.db_password,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    ),
    future=True,
    pool_pre_ping=True,
    pool_recycle=settings.db_pool_recycle_seconds,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
)


@contextmanager
def get_connection() -> Iterator[Connection]:
    connection = engine.connect()
    try:
        yield connection
    finally:
        connection.close()


@contextmanager
def begin_transaction() -> Iterator[Connection]:
    with engine.begin() as connection:
        yield connection


def fetch_all(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    with get_connection() as connection:
        result = connection.execute(text(sql), params or {})
        return [dict(row) for row in result.mappings().all()]


def fetch_one(sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    with get_connection() as connection:
        result = connection.execute(text(sql), params or {})
        row = result.mappings().first()
        return dict(row) if row else None


def fetch_scalar(sql: str, params: dict[str, Any] | None = None) -> Any:
    with get_connection() as connection:
        result = connection.execute(text(sql), params or {})
        return result.scalar()


def execute(sql: str, params: dict[str, Any] | None = None) -> None:
    with begin_transaction() as connection:
        connection.execute(text(sql), params or {})

