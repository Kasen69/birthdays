from pathlib import Path

import pytest

from bot.config import is_postgres_url, load_settings
from bot.db import PostgresDatabase, SQLiteDatabase, create_database


def test_is_postgres_url() -> None:
    assert is_postgres_url("postgresql://user:pass@localhost:5432/db") is True
    assert is_postgres_url("postgres://user:pass@localhost:5432/db") is True
    assert is_postgres_url("POSTGRESQL://user:pass@localhost:5432/db") is True
    assert is_postgres_url("sqlite:///data/birthdays.db") is False
    assert is_postgres_url("") is False
    assert is_postgres_url(None) is False


def test_load_settings_sqlite_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOT_TOKEN", "12345:test-token")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "local.db"))

    settings = load_settings()
    assert settings.uses_postgres is False
    assert settings.database_url is None

    db = create_database(
        database_url=settings.database_url,
        db_path=settings.db_path,
        pool_min_size=settings.db_pool_min_size,
        pool_max_size=settings.db_pool_max_size,
    )
    assert isinstance(db, SQLiteDatabase)


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql://birthdays:birthdays@localhost:5432/birthdays",
        "postgres://birthdays:birthdays@localhost:5432/birthdays",
    ],
)
def test_load_settings_postgres(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, dsn: str
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOT_TOKEN", "12345:test-token")
    monkeypatch.setenv("DATABASE_URL", dsn)
    monkeypatch.setenv("DB_POOL_MIN_SIZE", "2")
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "10")

    settings = load_settings()
    assert settings.uses_postgres is True
    assert settings.database_url == dsn
    assert settings.db_pool_min_size == 2
    assert settings.db_pool_max_size == 10

    db = create_database(
        database_url=settings.database_url,
        db_path=settings.db_path,
        pool_min_size=settings.db_pool_min_size,
        pool_max_size=settings.db_pool_max_size,
    )
    assert isinstance(db, PostgresDatabase)
    assert db.min_size == 2
    assert db.max_size == 10


def test_load_settings_rejects_invalid_database_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOT_TOKEN", "12345:test-token")
    monkeypatch.setenv("DATABASE_URL", "mysql://user:pass@localhost:3306/db")

    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        load_settings()


def test_load_settings_rejects_invalid_pool_bounds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOT_TOKEN", "12345:test-token")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_POOL_MIN_SIZE", "8")
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "4")

    with pytest.raises(RuntimeError, match="DB_POOL_MIN_SIZE"):
        load_settings()


@pytest.mark.asyncio
async def test_postgres_merge_runs_inside_atomic_transaction() -> None:
    """Verify PostgresRepository wraps @username auto-merge in conn.transaction()."""
    from bot.db import PostgresDatabase, Repository

    tx_entered = False
    tx_exited = False
    executed_queries: list[str] = []

    class _FakeTx:
        async def __aenter__(self) -> "_FakeTx":
            nonlocal tx_entered
            tx_entered = True
            return self

        async def __aexit__(self, exc_type, exc, tb) -> None:
            nonlocal tx_exited
            tx_exited = True

    class _FakeConn:
        def transaction(self) -> _FakeTx:
            return _FakeTx()

        async def fetch(self, sql: str, *args: object) -> list[dict[str, object]]:
            executed_queries.append(sql)
            return [
                {
                    "id": 11,
                    "chat_id": -1001234567890,
                    "name": "Олена",
                    "username": "olena",
                    "birth_day": 15,
                    "birth_month": 5,
                    "birth_year": 1996,
                    "wishlist": "Книга",
                    "created_by": 99,
                }
            ]

        async def fetchrow(self, sql: str, *args: object) -> dict[str, object]:
            executed_queries.append(sql)
            return {
                "user_id": 5000000001,
                "username": "olena",
                "display_name": "Олена",
                "birth_day": None,
                "birth_month": None,
                "birth_year": None,
                "wishlist": None,
                "is_blocked": False,
            }

        async def execute(self, sql: str, *args: object) -> str:
            executed_queries.append(sql)
            return "OK"

    class _AcquireCtx:
        async def __aenter__(self) -> _FakeConn:
            return _FakeConn()

        async def __aexit__(self, exc_type, exc, tb) -> None:
            return None

    class _FakePool:
        def acquire(self) -> _AcquireCtx:
            return _AcquireCtx()

    db = PostgresDatabase("postgresql://user:pass@localhost:5432/db")
    db._pool = _FakePool()  # type: ignore[assignment]
    repo = Repository(db)
    assert repo.backend_name == "PostgreSQL"

    merged = await repo.merge_manual_birthdays_for_user(5000000001, "@Olena")
    assert len(merged) == 1
    assert tx_entered is True and tx_exited is True
    assert any("FOR UPDATE" in q for q in executed_queries)
    assert any("ANY($1::bigint[])" in q for q in executed_queries)
