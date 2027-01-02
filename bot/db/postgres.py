from __future__ import annotations

from typing import TYPE_CHECKING

from bot.db.base import BaseDatabase, BaseRepository
from bot.db.models import (
    ALLOWED_REMINDER_DAYS,
    BirthdayEntry,
    BotStats,
    ChatMemberView,
    ChatRecord,
    ManualBirthdayRecord,
    UserRecord,
    make_manual_target_key,
    make_user_target_key,
    normalize_username,
    serialize_reminder_days,
)

if TYPE_CHECKING:
    import asyncpg

POSTGRES_SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS chats (
        chat_id BIGINT PRIMARY KEY,
        title TEXT NOT NULL,
        reminder_days TEXT NOT NULL DEFAULT '7,3,1,0',
        reminder_hour SMALLINT NOT NULL DEFAULT 9
            CHECK (reminder_hour >= 0 AND reminder_hour <= 23),
        timezone TEXT NOT NULL DEFAULT 'Europe/Kyiv',
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS users (
        user_id BIGINT PRIMARY KEY,
        username TEXT,
        display_name TEXT NOT NULL,
        birth_day SMALLINT
            CHECK (birth_day IS NULL OR (birth_day >= 1 AND birth_day <= 31)),
        birth_month SMALLINT
            CHECK (birth_month IS NULL OR (birth_month >= 1 AND birth_month <= 12)),
        birth_year SMALLINT
            CHECK (birth_year IS NULL OR (birth_year >= 1900 AND birth_year <= 2200)),
        wishlist TEXT,
        is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS chat_members (
        chat_id BIGINT NOT NULL REFERENCES chats (chat_id) ON DELETE CASCADE,
        user_id BIGINT NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
        notifications_enabled BOOLEAN NOT NULL DEFAULT TRUE,
        joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (chat_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS manual_birthdays (
        id BIGSERIAL PRIMARY KEY,
        chat_id BIGINT NOT NULL REFERENCES chats (chat_id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        username TEXT,
        birth_day SMALLINT NOT NULL CHECK (birth_day >= 1 AND birth_day <= 31),
        birth_month SMALLINT NOT NULL CHECK (birth_month >= 1 AND birth_month <= 12),
        birth_year SMALLINT
            CHECK (birth_year IS NULL OR (birth_year >= 1900 AND birth_year <= 2200)),
        wishlist TEXT,
        created_by BIGINT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sent_reminders (
        recipient_id BIGINT NOT NULL,
        target_key TEXT NOT NULL,
        days_before SMALLINT NOT NULL,
        sent_year SMALLINT NOT NULL,
        sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (recipient_id, target_key, days_before, sent_year)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_users_username_lower
        ON users (LOWER(username))
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_users_birth_month_day
        ON users (birth_month, birth_day)
        WHERE birth_month IS NOT NULL AND birth_day IS NOT NULL
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_chat_members_user_id
        ON chat_members (user_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_chat_members_chat_id
        ON chat_members (chat_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_manual_birthdays_chat_id
        ON manual_birthdays (chat_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_manual_birthdays_birth_month_day
        ON manual_birthdays (birth_month, birth_day)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_manual_birthdays_username_lower
        ON manual_birthdays (LOWER(username))
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_sent_reminders_year
        ON sent_reminders (sent_year)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_sent_reminders_recipient_id
        ON sent_reminders (recipient_id)
    """,
)


class PostgresDatabase(BaseDatabase):
    """Async PostgreSQL database lifecycle manager backed by an asyncpg connection pool."""

    backend_name = "PostgreSQL (asyncpg)"

    def __init__(
        self,
        dsn: str,
        *,
        min_size: int = 2,
        max_size: int = 10,
    ) -> None:
        self.dsn = dsn
        self.min_size = min_size
        self.max_size = max_size
        self._pool: asyncpg.Pool | None = None

    @property
    def pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("Database pool is not connected. Call connect() first.")
        return self._pool

    async def connect(self) -> None:
        try:
            import asyncpg
        except ImportError as exc:
            raise RuntimeError(
                "asyncpg is required when DATABASE_URL is set. "
                "Install dependencies with `pip install -r requirements.txt`."
            ) from exc

        self._pool = await asyncpg.create_pool(
            dsn=self.dsn,
            min_size=self.min_size,
            max_size=self.max_size,
        )
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                for statement in POSTGRES_SCHEMA_STATEMENTS:
                    await conn.execute(statement)

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None


class PostgresRepository(BaseRepository):
    """Data access implementation for PostgreSQL using native $1/$2 asyncpg queries."""

    backend_name = "PostgreSQL"

    def __init__(self, db: PostgresDatabase) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Chats
    # ------------------------------------------------------------------

    async def upsert_chat(
        self,
        chat_id: int,
        title: str,
        reminder_days: str = "7,3,1,0",
        reminder_hour: int = 9,
        timezone: str = "Europe/Kyiv",
    ) -> ChatRecord:
        async with self.db.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO chats (
                    chat_id, title, reminder_days, reminder_hour, timezone, is_active
                )
                VALUES ($1, $2, $3, $4, $5, TRUE)
                ON CONFLICT (chat_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    is_active = TRUE
                RETURNING *
                """,
                chat_id,
                title,
                reminder_days,
                reminder_hour,
                timezone,
            )
        assert row is not None
        return self._row_to_chat(row)

    async def get_chat(self, chat_id: int) -> ChatRecord | None:
        async with self.db.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM chats WHERE chat_id = $1",
                chat_id,
            )
        return self._row_to_chat(row) if row else None

    async def get_active_chats(self) -> list[ChatRecord]:
        async with self.db.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM chats
                WHERE is_active = TRUE
                ORDER BY LOWER(title) ASC, title ASC
                """
            )
        return [self._row_to_chat(row) for row in rows]

    async def set_chat_active(self, chat_id: int, is_active: bool) -> None:
        async with self.db.pool.acquire() as conn:
            await conn.execute(
                "UPDATE chats SET is_active = $1 WHERE chat_id = $2",
                is_active,
                chat_id,
            )

    async def update_chat_title(self, chat_id: int, title: str) -> None:
        async with self.db.pool.acquire() as conn:
            await conn.execute(
                "UPDATE chats SET title = $1 WHERE chat_id = $2",
                title,
                chat_id,
            )

    async def toggle_chat_reminder_day(self, chat_id: int, day: int) -> ChatRecord | None:
        if day not in ALLOWED_REMINDER_DAYS:
            raise ValueError(f"Unsupported reminder day: {day}")
        async with self.db.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT * FROM chats WHERE chat_id = $1 FOR UPDATE",
                    chat_id,
                )
                if not row:
                    return None
                chat = self._row_to_chat(row)
                current = set(chat.reminder_days_list)
                if day in current:
                    current.remove(day)
                else:
                    current.add(day)
                serialized = serialize_reminder_days(current)
                updated = await conn.fetchrow(
                    """
                    UPDATE chats
                    SET reminder_days = $1
                    WHERE chat_id = $2
                    RETURNING *
                    """,
                    serialized,
                    chat_id,
                )
        return self._row_to_chat(updated) if updated else None

    async def update_chat_reminder_hour(self, chat_id: int, hour: int) -> ChatRecord | None:
        if not 0 <= hour <= 23:
            raise ValueError("Hour must be between 0 and 23")
        async with self.db.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE chats
                SET reminder_hour = $1
                WHERE chat_id = $2
                RETURNING *
                """,
                hour,
                chat_id,
            )
        return self._row_to_chat(row) if row else None

    # ------------------------------------------------------------------
    # Users
    # ------------------------------------------------------------------

    async def upsert_user(
        self,
        user_id: int,
        username: str | None,
        default_display_name: str,
    ) -> UserRecord:
        norm_username = normalize_username(username)
        clean_name = default_display_name.strip() or f"User {user_id}"
        async with self.db.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO users (user_id, username, display_name, is_blocked)
                VALUES ($1, $2, $3, FALSE)
                ON CONFLICT (user_id) DO UPDATE SET
                    username = EXCLUDED.username,
                    is_blocked = FALSE
                RETURNING *
                """,
                user_id,
                norm_username,
                clean_name,
            )
        assert row is not None
        return self._row_to_user(row)

    async def get_user(self, user_id: int) -> UserRecord | None:
        async with self.db.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM users WHERE user_id = $1",
                user_id,
            )
        return self._row_to_user(row) if row else None

    async def update_user_display_name(self, user_id: int, display_name: str) -> None:
        async with self.db.pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET display_name = $1 WHERE user_id = $2",
                display_name.strip(),
                user_id,
            )

    async def update_user_birthday(
        self,
        user_id: int,
        birth_day: int | None,
        birth_month: int | None,
        birth_year: int | None,
    ) -> None:
        async with self.db.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE users
                SET birth_day = $1, birth_month = $2, birth_year = $3
                WHERE user_id = $4
                """,
                birth_day,
                birth_month,
                birth_year,
                user_id,
            )

    async def update_user_wishlist(self, user_id: int, wishlist: str | None) -> None:
        cleaned = wishlist.strip() if wishlist else None
        async with self.db.pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET wishlist = $1 WHERE user_id = $2",
                cleaned or None,
                user_id,
            )

    async def set_user_blocked(self, user_id: int, is_blocked: bool) -> None:
        async with self.db.pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET is_blocked = $1 WHERE user_id = $2",
                is_blocked,
                user_id,
            )

    # ------------------------------------------------------------------
    # Chat Members
    # ------------------------------------------------------------------

    async def add_chat_member(
        self,
        chat_id: int,
        user_id: int,
        *,
        enable_notifications: bool = True,
    ) -> None:
        async with self.db.pool.acquire() as conn:
            if enable_notifications:
                await conn.execute(
                    """
                    INSERT INTO chat_members (chat_id, user_id, notifications_enabled)
                    VALUES ($1, $2, TRUE)
                    ON CONFLICT (chat_id, user_id) DO UPDATE SET
                        notifications_enabled = TRUE
                    """,
                    chat_id,
                    user_id,
                )
            else:
                await conn.execute(
                    """
                    INSERT INTO chat_members (chat_id, user_id, notifications_enabled)
                    VALUES ($1, $2, TRUE)
                    ON CONFLICT (chat_id, user_id) DO NOTHING
                    """,
                    chat_id,
                    user_id,
                )

    async def remove_chat_member(self, chat_id: int, user_id: int) -> bool:
        async with self.db.pool.acquire() as conn:
            deleted = await conn.fetchval(
                """
                DELETE FROM chat_members
                WHERE chat_id = $1 AND user_id = $2
                RETURNING 1
                """,
                chat_id,
                user_id,
            )
        return deleted is not None

    async def toggle_member_notifications(self, chat_id: int, user_id: int) -> bool | None:
        async with self.db.pool.acquire() as conn:
            new_value = await conn.fetchval(
                """
                UPDATE chat_members
                SET notifications_enabled = NOT notifications_enabled
                WHERE chat_id = $1 AND user_id = $2
                RETURNING notifications_enabled
                """,
                chat_id,
                user_id,
            )
        return bool(new_value) if new_value is not None else None

    async def get_user_chats(self, user_id: int) -> list[ChatMemberView]:
        async with self.db.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT
                    c.chat_id,
                    c.title,
                    cm.notifications_enabled,
                    c.reminder_days,
                    c.reminder_hour,
                    c.timezone
                FROM chat_members cm
                JOIN chats c ON c.chat_id = cm.chat_id
                WHERE cm.user_id = $1 AND c.is_active = TRUE
                ORDER BY LOWER(c.title) ASC, c.title ASC
                """,
                user_id,
            )
        return [
            ChatMemberView(
                chat_id=row["chat_id"],
                title=row["title"],
                notifications_enabled=bool(row["notifications_enabled"]),
                reminder_days=row["reminder_days"],
                reminder_hour=row["reminder_hour"],
                timezone=row["timezone"],
            )
            for row in rows
        ]

    async def get_chat_subscribers(self, chat_id: int) -> list[UserRecord]:
        async with self.db.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT u.*
                FROM chat_members cm
                JOIN users u ON u.user_id = cm.user_id
                WHERE cm.chat_id = $1
                  AND cm.notifications_enabled = TRUE
                  AND u.is_blocked = FALSE
                """,
                chat_id,
            )
        return [self._row_to_user(row) for row in rows]

    # ------------------------------------------------------------------
    # Manual Birthdays & Atomic Auto-Merge
    # ------------------------------------------------------------------

    async def create_manual_birthday(
        self,
        chat_id: int,
        name: str,
        username: str | None,
        birth_day: int,
        birth_month: int,
        birth_year: int | None,
        wishlist: str | None,
        created_by: int,
    ) -> ManualBirthdayRecord:
        norm_username = normalize_username(username)
        clean_wishlist = wishlist.strip() if wishlist else None
        async with self.db.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO manual_birthdays (
                    chat_id, name, username, birth_day, birth_month,
                    birth_year, wishlist, created_by
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                RETURNING *
                """,
                chat_id,
                name.strip(),
                norm_username,
                birth_day,
                birth_month,
                birth_year,
                clean_wishlist or None,
                created_by,
            )
        assert row is not None
        return self._row_to_manual(row)

    async def get_manual_birthday(self, manual_id: int) -> ManualBirthdayRecord | None:
        async with self.db.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM manual_birthdays WHERE id = $1",
                manual_id,
            )
        return self._row_to_manual(row) if row else None

    async def list_manual_birthdays(self, chat_id: int) -> list[ManualBirthdayRecord]:
        async with self.db.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM manual_birthdays
                WHERE chat_id = $1
                ORDER BY birth_month ASC, birth_day ASC, LOWER(name) ASC, name ASC
                """,
                chat_id,
            )
        return [self._row_to_manual(row) for row in rows]

    async def update_manual_birthday(
        self,
        manual_id: int,
        *,
        name: str | None = None,
        username: str | None = ...,  # type: ignore[assignment]
        birth_day: int | None = None,
        birth_month: int | None = None,
        birth_year: int | None = ...,  # type: ignore[assignment]
        wishlist: str | None = ...,  # type: ignore[assignment]
    ) -> ManualBirthdayRecord | None:
        async with self.db.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT * FROM manual_birthdays WHERE id = $1 FOR UPDATE",
                    manual_id,
                )
                if not row:
                    return None
                record = self._row_to_manual(row)

                new_name = name.strip() if name is not None else record.name
                new_username = (
                    record.username if username is ... else normalize_username(username)
                )
                new_day = birth_day if birth_day is not None else record.birth_day
                new_month = birth_month if birth_month is not None else record.birth_month
                new_year = record.birth_year if birth_year is ... else birth_year
                if wishlist is ...:
                    new_wishlist = record.wishlist
                else:
                    cleaned = wishlist.strip() if wishlist else None
                    new_wishlist = cleaned or None

                updated = await conn.fetchrow(
                    """
                    UPDATE manual_birthdays
                    SET name = $1,
                        username = $2,
                        birth_day = $3,
                        birth_month = $4,
                        birth_year = $5,
                        wishlist = $6
                    WHERE id = $7
                    RETURNING *
                    """,
                    new_name,
                    new_username,
                    new_day,
                    new_month,
                    new_year,
                    new_wishlist,
                    manual_id,
                )
        return self._row_to_manual(updated) if updated else None

    async def delete_manual_birthday(self, manual_id: int) -> bool:
        async with self.db.pool.acquire() as conn:
            deleted = await conn.fetchval(
                "DELETE FROM manual_birthdays WHERE id = $1 RETURNING 1",
                manual_id,
            )
        return deleted is not None

    async def find_duplicate_username_in_chat(
        self,
        chat_id: int,
        username: str | None,
        *,
        exclude_manual_id: int | None = None,
    ) -> str | None:
        norm = normalize_username(username)
        if not norm:
            return None

        async with self.db.pool.acquire() as conn:
            user_row = await conn.fetchrow(
                """
                SELECT u.display_name
                FROM chat_members cm
                JOIN users u ON u.user_id = cm.user_id
                WHERE cm.chat_id = $1
                  AND LOWER(u.username) = $2
                  AND u.birth_day IS NOT NULL
                  AND u.birth_month IS NOT NULL
                LIMIT 1
                """,
                chat_id,
                norm,
            )
            if user_row:
                return (
                    f"учасник «{user_row['display_name']}» вже має заповнений профіль у цьому чаті"
                )

            manual_row = await conn.fetchrow(
                """
                SELECT id, name
                FROM manual_birthdays
                WHERE chat_id = $1
                  AND LOWER(username) = $2
                  AND ($3::bigint IS NULL OR id != $3)
                LIMIT 1
                """,
                chat_id,
                norm,
                exclude_manual_id,
            )
            if manual_row:
                return (
                    f"ручний запис «{manual_row['name']}» із таким @username вже існує в цьому чаті"
                )

        return None

    async def merge_manual_birthdays_for_user(
        self,
        user_id: int,
        username: str | None,
    ) -> list[ManualBirthdayRecord]:
        """
        Atomically merge matching manual_birthdays into the user's unified profile inside
        a single PostgreSQL transaction with row-level locks (FOR UPDATE).
        """
        norm = normalize_username(username)
        if not norm:
            return []

        async with self.db.pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch(
                    """
                    SELECT * FROM manual_birthdays
                    WHERE LOWER(username) = $1
                    ORDER BY id ASC
                    FOR UPDATE
                    """,
                    norm,
                )
                if not rows:
                    return []

                user_row = await conn.fetchrow(
                    "SELECT * FROM users WHERE user_id = $1 FOR UPDATE",
                    user_id,
                )
                if not user_row:
                    return []

                merged = [self._row_to_manual(r) for r in rows]
                user = self._row_to_user(user_row)

                birth_day = user.birth_day
                birth_month = user.birth_month
                birth_year = user.birth_year
                wishlist = user.wishlist

                for record in merged:
                    if birth_day is None or birth_month is None:
                        birth_day = record.birth_day
                        birth_month = record.birth_month
                        birth_year = record.birth_year
                    if not wishlist and record.wishlist:
                        wishlist = record.wishlist

                if (
                    birth_day != user.birth_day
                    or birth_month != user.birth_month
                    or birth_year != user.birth_year
                    or wishlist != user.wishlist
                ):
                    await conn.execute(
                        """
                        UPDATE users
                        SET birth_day = $1, birth_month = $2, birth_year = $3, wishlist = $4
                        WHERE user_id = $5
                        """,
                        birth_day,
                        birth_month,
                        birth_year,
                        wishlist,
                        user_id,
                    )

                user_target_key = make_user_target_key(user_id)
                old_keys = {f"username:{norm}"}
                for record in merged:
                    old_keys.add(f"manual:{record.id}")
                    await conn.execute(
                        """
                        INSERT INTO chat_members (chat_id, user_id, notifications_enabled)
                        VALUES ($1, $2, TRUE)
                        ON CONFLICT (chat_id, user_id) DO NOTHING
                        """,
                        record.chat_id,
                        user_id,
                    )

                old_keys_list = sorted(old_keys)
                await conn.execute(
                    """
                    INSERT INTO sent_reminders (recipient_id, target_key, days_before, sent_year)
                    SELECT recipient_id, $1, days_before, sent_year
                    FROM sent_reminders
                    WHERE target_key = ANY($2::text[])
                    ON CONFLICT (recipient_id, target_key, days_before, sent_year) DO NOTHING
                    """,
                    user_target_key,
                    old_keys_list,
                )
                await conn.execute(
                    "DELETE FROM sent_reminders WHERE target_key = ANY($1::text[])",
                    old_keys_list,
                )

                manual_ids = [r.id for r in merged]
                await conn.execute(
                    "DELETE FROM manual_birthdays WHERE id = ANY($1::bigint[])",
                    manual_ids,
                )

                return merged

    # ------------------------------------------------------------------
    # Unified Birthdays Queries
    # ------------------------------------------------------------------

    async def get_chat_birthdays(self, chat_id: int) -> list[BirthdayEntry]:
        async with self.db.pool.acquire() as conn:
            chat_row = await conn.fetchrow(
                "SELECT title FROM chats WHERE chat_id = $1",
                chat_id,
            )
            chat_title = chat_row["title"] if chat_row else str(chat_id)

            user_rows = await conn.fetch(
                """
                SELECT u.*
                FROM chat_members cm
                JOIN users u ON u.user_id = cm.user_id
                WHERE cm.chat_id = $1
                  AND u.birth_day IS NOT NULL
                  AND u.birth_month IS NOT NULL
                """,
                chat_id,
            )
            manual_rows = await conn.fetch(
                """
                SELECT * FROM manual_birthdays
                WHERE chat_id = $1
                ORDER BY birth_month ASC, birth_day ASC, LOWER(name) ASC, name ASC
                """,
                chat_id,
            )

        entries: list[BirthdayEntry] = []
        for row in user_rows:
            entries.append(
                BirthdayEntry(
                    target_key=make_user_target_key(row["user_id"]),
                    name=row["display_name"],
                    birth_day=row["birth_day"],
                    birth_month=row["birth_month"],
                    birth_year=row["birth_year"],
                    username=row["username"],
                    wishlist=row["wishlist"],
                    user_id=row["user_id"],
                    is_manual=False,
                    chat_titles=[chat_title],
                )
            )

        for row in manual_rows:
            m = self._row_to_manual(row)
            entries.append(
                BirthdayEntry(
                    target_key=make_manual_target_key(m.id, m.username),
                    name=m.name,
                    birth_day=m.birth_day,
                    birth_month=m.birth_month,
                    birth_year=m.birth_year,
                    username=m.username,
                    wishlist=m.wishlist,
                    manual_id=m.id,
                    is_manual=True,
                    chat_titles=[chat_title],
                )
            )

        return entries

    # ------------------------------------------------------------------
    # Sent Reminders (Idempotency)
    # ------------------------------------------------------------------

    async def has_reminder_been_sent(
        self,
        recipient_id: int,
        target_key: str,
        days_before: int,
        sent_year: int,
    ) -> bool:
        async with self.db.pool.acquire() as conn:
            found = await conn.fetchval(
                """
                SELECT 1 FROM sent_reminders
                WHERE recipient_id = $1
                  AND target_key = $2
                  AND days_before = $3
                  AND sent_year = $4
                LIMIT 1
                """,
                recipient_id,
                target_key,
                days_before,
                sent_year,
            )
        return found is not None

    async def mark_reminder_sent(
        self,
        recipient_id: int,
        target_key: str,
        days_before: int,
        sent_year: int,
    ) -> bool:
        async with self.db.pool.acquire() as conn:
            inserted = await conn.fetchval(
                """
                INSERT INTO sent_reminders (
                    recipient_id, target_key, days_before, sent_year
                )
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (recipient_id, target_key, days_before, sent_year) DO NOTHING
                RETURNING 1
                """,
                recipient_id,
                target_key,
                days_before,
                sent_year,
            )
        return inserted is not None

    async def get_sent_reminders_for_years(
        self, years: set[int]
    ) -> set[tuple[int, str, int, int]]:
        if not years:
            return set()
        async with self.db.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT recipient_id, target_key, days_before, sent_year
                FROM sent_reminders
                WHERE sent_year = ANY($1::int[])
                """,
                sorted(years),
            )
        return {
            (
                row["recipient_id"],
                row["target_key"],
                row["days_before"],
                row["sent_year"],
            )
            for row in rows
        }

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------

    async def get_bot_stats(self) -> BotStats:
        async with self.db.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                WITH user_stats AS (
                    SELECT
                        COUNT(*) AS total_users,
                        COUNT(*) FILTER (
                            WHERE birth_day IS NOT NULL AND birth_month IS NOT NULL
                        ) AS users_with_birthday
                    FROM users
                )
                SELECT
                    (SELECT COUNT(*) FROM chats WHERE is_active = TRUE) AS active_chats,
                    user_stats.total_users,
                    user_stats.users_with_birthday,
                    (SELECT COUNT(*) FROM manual_birthdays) AS manual_birthdays,
                    (SELECT COUNT(*) FROM sent_reminders) AS sent_reminders
                FROM user_stats
                """
            )
        assert row is not None
        return BotStats(
            active_chats=int(row["active_chats"]),
            total_users=int(row["total_users"]),
            users_with_birthday=int(row["users_with_birthday"]),
            manual_birthdays=int(row["manual_birthdays"]),
            sent_reminders=int(row["sent_reminders"]),
        )
