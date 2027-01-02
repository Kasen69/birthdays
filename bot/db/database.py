from __future__ import annotations

from pathlib import Path

from bot.config import is_postgres_url
from bot.db.base import BaseDatabase
from bot.db.postgres import PostgresDatabase
from bot.db.sqlite import SQLiteDatabase

# Backward-compatible alias for existing callers and SQLite unit tests.
Database = SQLiteDatabase


def create_database(
    *,
    database_url: str | None = None,
    db_path: Path | str = Path("data/birthdays.db"),
    pool_min_size: int = 2,
    pool_max_size: int = 10,
) -> BaseDatabase:
    """
    Factory returning PostgresDatabase when DATABASE_URL is a PostgreSQL DSN,
    or SQLiteDatabase as a zero-config fallback for local runs and unit tests.
    """
    if database_url and is_postgres_url(database_url):
        return PostgresDatabase(
            dsn=database_url,
            min_size=pool_min_size,
            max_size=pool_max_size,
        )
    return SQLiteDatabase(db_path=db_path)


__all__ = [
    "BaseDatabase",
    "Database",
    "PostgresDatabase",
    "SQLiteDatabase",
    "create_database",
]
