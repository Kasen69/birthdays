from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest_asyncio

from bot.config import is_postgres_url
from bot.db import PostgresDatabase, Repository, SQLiteDatabase

TRUNCATE_ALL_PG = (
    "TRUNCATE TABLE sent_reminders, manual_birthdays, chat_members, users, chats "
    "RESTART IDENTITY CASCADE"
)


def _select_backends() -> list[str]:
    pg_url = os.getenv("TEST_DATABASE_URL", "").strip()
    forced = os.getenv("TEST_DB_BACKEND", "").strip().lower()
    if forced == "postgres":
        return ["postgres"]
    if pg_url and is_postgres_url(pg_url):
        return ["sqlite", "postgres"]
    return ["sqlite"]


@pytest_asyncio.fixture(params=_select_backends())
async def repo(request: pytest_asyncio.FixtureRequest) -> AsyncIterator[Repository]:
    backend = request.param
    if backend == "postgres":
        pg_url = os.getenv("TEST_DATABASE_URL", "").strip()
        if not pg_url or not is_postgres_url(pg_url):
            raise RuntimeError(
                "TEST_DATABASE_URL must be set to a postgresql:// DSN when running postgres tests."
            )
        db = PostgresDatabase(pg_url, min_size=1, max_size=4)
        await db.connect()
        async with db.pool.acquire() as conn:
            await conn.execute(TRUNCATE_ALL_PG)
        try:
            yield Repository(db)
        finally:
            async with db.pool.acquire() as conn:
                await conn.execute(TRUNCATE_ALL_PG)
            await db.close()
    else:
        db = SQLiteDatabase(":memory:")
        await db.connect()
        try:
            yield Repository(db)
        finally:
            await db.close()
