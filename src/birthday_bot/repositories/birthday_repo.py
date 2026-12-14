"""Asynchronous SQLite repository for birthday records."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import aiosqlite

from birthday_bot.models import Birthday


class BirthdayRepository:
    """Handles persistence of birthday records in SQLite."""

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = str(db_path)

    @property
    def db_path(self) -> str:
        """Return the configured SQLite database path."""
        return self._db_path

    async def init(self) -> None:
        """Create the database schema and indexes if they do not exist."""
        if self._db_path != ":memory:":
            parent = Path(self._db_path).parent
            if parent and str(parent) != ".":
                parent.mkdir(parents=True, exist_ok=True)

        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS birthdays (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    manager_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    birth_date TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_birthdays_manager_id
                ON birthdays (manager_id)
                """
            )
            await db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_birthdays_birth_date
                ON birthdays (birth_date)
                """
            )
            await db.commit()

    async def add(self, manager_id: int, name: str, birth_date: str) -> Birthday:
        """Insert a new birthday record and return it."""
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "INSERT INTO birthdays (manager_id, name, birth_date) VALUES (?, ?, ?)",
                (manager_id, name, birth_date),
            )
            await db.commit()
            if cursor.lastrowid is None:
                raise RuntimeError("SQLite did not return a row ID after insert")
            return Birthday(
                id=cursor.lastrowid,
                manager_id=manager_id,
                name=name,
                birth_date=birth_date,
            )

    async def get_by_id(self, record_id: int, manager_id: int) -> Birthday | None:
        """Fetch a single birthday record owned by `manager_id`."""
        async with (
            aiosqlite.connect(self._db_path) as db,
            db.execute(
                """
                SELECT id, manager_id, name, birth_date
                FROM birthdays
                WHERE id = ? AND manager_id = ?
                """,
                (record_id, manager_id),
            ) as cursor,
        ):
            row = await cursor.fetchone()
            if row is None:
                return None
            return Birthday(
                id=int(row[0]),
                manager_id=int(row[1]),
                name=str(row[2]),
                birth_date=str(row[3]),
            )

    async def list_by_manager(self, manager_id: int) -> list[Birthday]:
        """Return all birthday records belonging to `manager_id`."""
        async with (
            aiosqlite.connect(self._db_path) as db,
            db.execute(
                """
                SELECT id, manager_id, name, birth_date
                FROM birthdays
                WHERE manager_id = ?
                ORDER BY id ASC
                """,
                (manager_id,),
            ) as cursor,
        ):
            rows = await cursor.fetchall()
            return [
                Birthday(
                    id=int(row[0]),
                    manager_id=int(row[1]),
                    name=str(row[2]),
                    birth_date=str(row[3]),
                )
                for row in rows
            ]

    async def update(
        self,
        record_id: int,
        manager_id: int,
        name: str,
        birth_date: str,
    ) -> bool:
        """Update an existing birthday record. Returns True if a row was updated."""
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                """
                UPDATE birthdays
                SET name = ?, birth_date = ?
                WHERE id = ? AND manager_id = ?
                """,
                (name, birth_date, record_id, manager_id),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def delete(self, record_id: int, manager_id: int) -> bool:
        """Delete a birthday record owned by `manager_id`. Returns True if deleted."""
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "DELETE FROM birthdays WHERE id = ? AND manager_id = ?",
                (record_id, manager_id),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def find_by_dates(self, birth_dates: Sequence[str]) -> list[Birthday]:
        """Find all birthdays matching any of the given DD.MM strings."""
        if not birth_dates:
            return []

        placeholders = ", ".join("?" for _ in birth_dates)
        query = (
            f"SELECT id, manager_id, name, birth_date "
            f"FROM birthdays WHERE birth_date IN ({placeholders}) ORDER BY name ASC"
        )
        async with (
            aiosqlite.connect(self._db_path) as db,
            db.execute(query, tuple(birth_dates)) as cursor,
        ):
            rows = await cursor.fetchall()
            return [
                Birthday(
                    id=int(row[0]),
                    manager_id=int(row[1]),
                    name=str(row[2]),
                    birth_date=str(row[3]),
                )
                for row in rows
            ]
