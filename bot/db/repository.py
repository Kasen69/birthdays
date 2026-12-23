from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from bot.db.database import Database

ALLOWED_REMINDER_DAYS = (7, 3, 1, 0)


def normalize_username(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().lstrip("@").strip().lower()
    return cleaned or None


def parse_reminder_days(raw: str | None) -> list[int]:
    if not raw:
        return []
    result: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            value = int(part)
        except ValueError:
            continue
        if value in ALLOWED_REMINDER_DAYS:
            result.add(value)
    return sorted(result, reverse=True)


def serialize_reminder_days(days: list[int] | set[int]) -> str:
    valid = sorted({d for d in days if d in ALLOWED_REMINDER_DAYS}, reverse=True)
    return ",".join(str(d) for d in valid)


@dataclass(frozen=True)
class ChatRecord:
    chat_id: int
    title: str
    reminder_days: str
    reminder_hour: int
    timezone: str
    is_active: bool

    @property
    def reminder_days_list(self) -> list[int]:
        return parse_reminder_days(self.reminder_days)


@dataclass(frozen=True)
class UserRecord:
    user_id: int
    username: str | None
    display_name: str
    birth_day: int | None
    birth_month: int | None
    birth_year: int | None
    wishlist: str | None
    is_blocked: bool

    @property
    def has_birthday(self) -> bool:
        return self.birth_day is not None and self.birth_month is not None


@dataclass(frozen=True)
class ChatMemberView:
    chat_id: int
    title: str
    notifications_enabled: bool
    reminder_days: str
    reminder_hour: int
    timezone: str


@dataclass(frozen=True)
class ManualBirthdayRecord:
    id: int
    chat_id: int
    name: str
    username: str | None
    birth_day: int
    birth_month: int
    birth_year: int | None
    wishlist: str | None
    created_by: int


@dataclass
class BirthdayEntry:
    """Unified representation of a birthday (registered user or manual entry)."""

    target_key: str
    name: str
    birth_day: int
    birth_month: int
    birth_year: int | None
    username: str | None
    wishlist: str | None
    user_id: int | None = None
    manual_id: int | None = None
    is_manual: bool = False
    chat_titles: list[str] = field(default_factory=list)


def make_user_target_key(user_id: int) -> str:
    return f"user:{user_id}"


def make_manual_target_key(manual_id: int, username: str | None) -> str:
    norm = normalize_username(username)
    if norm:
        return f"username:{norm}"
    return f"manual:{manual_id}"


class Repository:
    """Data access layer for all SQLite tables."""

    def __init__(self, db: Database) -> None:
        self.db = db

    @staticmethod
    def _row_to_chat(row: Any) -> ChatRecord:
        return ChatRecord(
            chat_id=row["chat_id"],
            title=row["title"],
            reminder_days=row["reminder_days"],
            reminder_hour=row["reminder_hour"],
            timezone=row["timezone"],
            is_active=bool(row["is_active"]),
        )

    @staticmethod
    def _row_to_user(row: Any) -> UserRecord:
        return UserRecord(
            user_id=row["user_id"],
            username=row["username"],
            display_name=row["display_name"],
            birth_day=row["birth_day"],
            birth_month=row["birth_month"],
            birth_year=row["birth_year"],
            wishlist=row["wishlist"],
            is_blocked=bool(row["is_blocked"]),
        )

    @staticmethod
    def _row_to_manual(row: Any) -> ManualBirthdayRecord:
        return ManualBirthdayRecord(
            id=row["id"],
            chat_id=row["chat_id"],
            name=row["name"],
            username=row["username"],
            birth_day=row["birth_day"],
            birth_month=row["birth_month"],
            birth_year=row["birth_year"],
            wishlist=row["wishlist"],
            created_by=row["created_by"],
        )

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
        await self.db.conn.execute(
            """
            INSERT INTO chats (chat_id, title, reminder_days, reminder_hour, timezone, is_active)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(chat_id) DO UPDATE SET
                title = excluded.title,
                is_active = 1
            """,
            (chat_id, title, reminder_days, reminder_hour, timezone),
        )
        await self.db.conn.commit()
        chat = await self.get_chat(chat_id)
        assert chat is not None
        return chat

    async def get_chat(self, chat_id: int) -> ChatRecord | None:
        async with self.db.conn.execute(
            "SELECT * FROM chats WHERE chat_id = ?", (chat_id,)
        ) as cursor:
            row = await cursor.fetchone()
        return self._row_to_chat(row) if row else None

    async def get_active_chats(self) -> list[ChatRecord]:
        async with self.db.conn.execute(
            "SELECT * FROM chats WHERE is_active = 1 ORDER BY title COLLATE NOCASE ASC"
        ) as cursor:
            rows = await cursor.fetchall()
        return [self._row_to_chat(row) for row in rows]

    async def set_chat_active(self, chat_id: int, is_active: bool) -> None:
        await self.db.conn.execute(
            "UPDATE chats SET is_active = ? WHERE chat_id = ?",
            (1 if is_active else 0, chat_id),
        )
        await self.db.conn.commit()

    async def update_chat_title(self, chat_id: int, title: str) -> None:
        await self.db.conn.execute(
            "UPDATE chats SET title = ? WHERE chat_id = ?",
            (title, chat_id),
        )
        await self.db.conn.commit()

    async def toggle_chat_reminder_day(self, chat_id: int, day: int) -> ChatRecord | None:
        if day not in ALLOWED_REMINDER_DAYS:
            raise ValueError(f"Unsupported reminder day: {day}")
        chat = await self.get_chat(chat_id)
        if not chat:
            return None
        current = set(chat.reminder_days_list)
        if day in current:
            current.remove(day)
        else:
            current.add(day)
        serialized = serialize_reminder_days(current)
        await self.db.conn.execute(
            "UPDATE chats SET reminder_days = ? WHERE chat_id = ?",
            (serialized, chat_id),
        )
        await self.db.conn.commit()
        return await self.get_chat(chat_id)

    async def update_chat_reminder_hour(self, chat_id: int, hour: int) -> ChatRecord | None:
        if not 0 <= hour <= 23:
            raise ValueError("Hour must be between 0 and 23")
        await self.db.conn.execute(
            "UPDATE chats SET reminder_hour = ? WHERE chat_id = ?",
            (hour, chat_id),
        )
        await self.db.conn.commit()
        return await self.get_chat(chat_id)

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
        await self.db.conn.execute(
            """
            INSERT INTO users (user_id, username, display_name, is_blocked)
            VALUES (?, ?, ?, 0)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                is_blocked = 0
            """,
            (user_id, norm_username, clean_name),
        )
        await self.db.conn.commit()
        user = await self.get_user(user_id)
        assert user is not None
        return user

    async def get_user(self, user_id: int) -> UserRecord | None:
        async with self.db.conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
        return self._row_to_user(row) if row else None

    async def update_user_display_name(self, user_id: int, display_name: str) -> None:
        await self.db.conn.execute(
            "UPDATE users SET display_name = ? WHERE user_id = ?",
            (display_name.strip(), user_id),
        )
        await self.db.conn.commit()

    async def update_user_birthday(
        self,
        user_id: int,
        birth_day: int | None,
        birth_month: int | None,
        birth_year: int | None,
    ) -> None:
        await self.db.conn.execute(
            """
            UPDATE users
            SET birth_day = ?, birth_month = ?, birth_year = ?
            WHERE user_id = ?
            """,
            (birth_day, birth_month, birth_year, user_id),
        )
        await self.db.conn.commit()

    async def update_user_wishlist(self, user_id: int, wishlist: str | None) -> None:
        cleaned = wishlist.strip() if wishlist else None
        await self.db.conn.execute(
            "UPDATE users SET wishlist = ? WHERE user_id = ?",
            (cleaned or None, user_id),
        )
        await self.db.conn.commit()

    async def set_user_blocked(self, user_id: int, is_blocked: bool) -> None:
        await self.db.conn.execute(
            "UPDATE users SET is_blocked = ? WHERE user_id = ?",
            (1 if is_blocked else 0, user_id),
        )
        await self.db.conn.commit()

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
        if enable_notifications:
            await self.db.conn.execute(
                """
                INSERT INTO chat_members (chat_id, user_id, notifications_enabled)
                VALUES (?, ?, 1)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    notifications_enabled = 1
                """,
                (chat_id, user_id),
            )
        else:
            await self.db.conn.execute(
                """
                INSERT OR IGNORE INTO chat_members (chat_id, user_id, notifications_enabled)
                VALUES (?, ?, 1)
                """,
                (chat_id, user_id),
            )
        await self.db.conn.commit()

    async def remove_chat_member(self, chat_id: int, user_id: int) -> bool:
        cursor = await self.db.conn.execute(
            "DELETE FROM chat_members WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        )
        await self.db.conn.commit()
        return cursor.rowcount > 0

    async def toggle_member_notifications(self, chat_id: int, user_id: int) -> bool | None:
        async with self.db.conn.execute(
            """
            SELECT notifications_enabled
            FROM chat_members
            WHERE chat_id = ? AND user_id = ?
            """,
            (chat_id, user_id),
        ) as cursor:
            row = await cursor.fetchone()
        if not row:
            return None
        new_value = 0 if row["notifications_enabled"] else 1
        await self.db.conn.execute(
            """
            UPDATE chat_members
            SET notifications_enabled = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (new_value, chat_id, user_id),
        )
        await self.db.conn.commit()
        return bool(new_value)

    async def get_user_chats(self, user_id: int) -> list[ChatMemberView]:
        async with self.db.conn.execute(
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
            WHERE cm.user_id = ? AND c.is_active = 1
            ORDER BY c.title COLLATE NOCASE ASC
            """,
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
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
        async with self.db.conn.execute(
            """
            SELECT u.*
            FROM chat_members cm
            JOIN users u ON u.user_id = cm.user_id
            WHERE cm.chat_id = ?
              AND cm.notifications_enabled = 1
              AND u.is_blocked = 0
            """,
            (chat_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        return [self._row_to_user(row) for row in rows]

    # ------------------------------------------------------------------
    # Manual Birthdays & Auto-Merge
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
        cursor = await self.db.conn.execute(
            """
            INSERT INTO manual_birthdays (
                chat_id, name, username, birth_day, birth_month, birth_year, wishlist, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chat_id,
                name.strip(),
                norm_username,
                birth_day,
                birth_month,
                birth_year,
                clean_wishlist or None,
                created_by,
            ),
        )
        await self.db.conn.commit()
        manual_id = cursor.lastrowid
        assert manual_id is not None
        record = await self.get_manual_birthday(manual_id)
        assert record is not None
        return record

    async def get_manual_birthday(self, manual_id: int) -> ManualBirthdayRecord | None:
        async with self.db.conn.execute(
            "SELECT * FROM manual_birthdays WHERE id = ?", (manual_id,)
        ) as cursor:
            row = await cursor.fetchone()
        return self._row_to_manual(row) if row else None

    async def list_manual_birthdays(self, chat_id: int) -> list[ManualBirthdayRecord]:
        async with self.db.conn.execute(
            """
            SELECT * FROM manual_birthdays
            WHERE chat_id = ?
            ORDER BY birth_month ASC, birth_day ASC, name COLLATE NOCASE ASC
            """,
            (chat_id,),
        ) as cursor:
            rows = await cursor.fetchall()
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
        record = await self.get_manual_birthday(manual_id)
        if not record:
            return None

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

        await self.db.conn.execute(
            """
            UPDATE manual_birthdays
            SET name = ?, username = ?, birth_day = ?, birth_month = ?, birth_year = ?, wishlist = ?
            WHERE id = ?
            """,
            (
                new_name,
                new_username,
                new_day,
                new_month,
                new_year,
                new_wishlist,
                manual_id,
            ),
        )
        await self.db.conn.commit()
        return await self.get_manual_birthday(manual_id)

    async def delete_manual_birthday(self, manual_id: int) -> bool:
        cursor = await self.db.conn.execute(
            "DELETE FROM manual_birthdays WHERE id = ?", (manual_id,)
        )
        await self.db.conn.commit()
        return cursor.rowcount > 0

    async def find_duplicate_username_in_chat(
        self,
        chat_id: int,
        username: str | None,
        *,
        exclude_manual_id: int | None = None,
    ) -> str | None:
        """Returns description of existing duplicate in chat if username already exists."""
        norm = normalize_username(username)
        if not norm:
            return None

        async with self.db.conn.execute(
            """
            SELECT u.display_name
            FROM chat_members cm
            JOIN users u ON u.user_id = cm.user_id
            WHERE cm.chat_id = ?
              AND LOWER(u.username) = ?
              AND u.birth_day IS NOT NULL
              AND u.birth_month IS NOT NULL
            LIMIT 1
            """,
            (chat_id, norm),
        ) as cursor:
            user_row = await cursor.fetchone()
        if user_row:
            return f"учасник «{user_row['display_name']}» вже має заповнений профіль у цьому чаті"

        query = """
            SELECT id, name
            FROM manual_birthdays
            WHERE chat_id = ? AND LOWER(username) = ?
        """
        params: list[Any] = [chat_id, norm]
        if exclude_manual_id is not None:
            query += " AND id != ?"
            params.append(exclude_manual_id)
        query += " LIMIT 1"

        async with self.db.conn.execute(query, params) as cursor:
            manual_row = await cursor.fetchone()
        if manual_row:
            return f"ручний запис «{manual_row['name']}» із таким @username вже існує в цьому чаті"

        return None

    async def merge_manual_birthdays_for_user(
        self,
        user_id: int,
        username: str | None,
    ) -> list[ManualBirthdayRecord]:
        """
        Auto-merge any manual_birthdays entries matching the user's @username
        into their unified user profile, link them to those chats, migrate
        sent_reminders keys, and delete the manual records to prevent duplicates.
        """
        norm = normalize_username(username)
        if not norm:
            return []

        async with self.db.conn.execute(
            """
            SELECT * FROM manual_birthdays
            WHERE LOWER(username) = ?
            ORDER BY id ASC
            """,
            (norm,),
        ) as cursor:
            rows = await cursor.fetchall()

        if not rows:
            return []

        merged = [self._row_to_manual(r) for r in rows]
        user = await self.get_user(user_id)
        if not user:
            return []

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
            await self.db.conn.execute(
                """
                UPDATE users
                SET birth_day = ?, birth_month = ?, birth_year = ?, wishlist = ?
                WHERE user_id = ?
                """,
                (birth_day, birth_month, birth_year, wishlist, user_id),
            )

        user_target_key = make_user_target_key(user_id)
        old_keys = {f"username:{norm}"}
        for record in merged:
            old_keys.add(f"manual:{record.id}")
            await self.db.conn.execute(
                """
                INSERT OR IGNORE INTO chat_members (chat_id, user_id, notifications_enabled)
                VALUES (?, ?, 1)
                """,
                (record.chat_id, user_id),
            )

        for old_key in old_keys:
            await self.db.conn.execute(
                """
                INSERT OR IGNORE INTO sent_reminders (recipient_id, target_key, days_before, sent_year)
                SELECT recipient_id, ?, days_before, sent_year
                FROM sent_reminders
                WHERE target_key = ?
                """,
                (user_target_key, old_key),
            )
            await self.db.conn.execute(
                "DELETE FROM sent_reminders WHERE target_key = ?",
                (old_key,),
            )

        manual_ids = [r.id for r in merged]
        placeholders = ",".join("?" for _ in manual_ids)
        await self.db.conn.execute(
            f"DELETE FROM manual_birthdays WHERE id IN ({placeholders})",
            manual_ids,
        )
        await self.db.conn.commit()
        return merged

    # ------------------------------------------------------------------
    # Unified Birthdays Queries
    # ------------------------------------------------------------------

    async def get_chat_birthdays(self, chat_id: int) -> list[BirthdayEntry]:
        chat = await self.get_chat(chat_id)
        chat_title = chat.title if chat else str(chat_id)
        entries: list[BirthdayEntry] = []

        async with self.db.conn.execute(
            """
            SELECT u.*
            FROM chat_members cm
            JOIN users u ON u.user_id = cm.user_id
            WHERE cm.chat_id = ?
              AND u.birth_day IS NOT NULL
              AND u.birth_month IS NOT NULL
            """,
            (chat_id,),
        ) as cursor:
            user_rows = await cursor.fetchall()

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

        manuals = await self.list_manual_birthdays(chat_id)
        for m in manuals:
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

    async def get_user_visible_birthdays(
        self,
        user_id: int,
        *,
        chat_id: int | None = None,
    ) -> list[BirthdayEntry]:
        """
        Returns all birthdays visible to a user across their active chats (or a specific chat),
        grouped by target_key without duplicates.
        """
        user_chats = await self.get_user_chats(user_id)
        if chat_id is not None:
            user_chats = [c for c in user_chats if c.chat_id == chat_id]

        by_key: dict[str, BirthdayEntry] = {}
        for chat in user_chats:
            chat_entries = await self.get_chat_birthdays(chat.chat_id)
            for entry in chat_entries:
                existing = by_key.get(entry.target_key)
                if existing is None:
                    by_key[entry.target_key] = entry
                else:
                    for title in entry.chat_titles:
                        if title not in existing.chat_titles:
                            existing.chat_titles.append(title)
                    if not existing.wishlist and entry.wishlist:
                        existing.wishlist = entry.wishlist
                    if existing.birth_year is None and entry.birth_year is not None:
                        existing.birth_year = entry.birth_year
                    if not existing.username and entry.username:
                        existing.username = entry.username

        return list(by_key.values())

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
        async with self.db.conn.execute(
            """
            SELECT 1 FROM sent_reminders
            WHERE recipient_id = ?
              AND target_key = ?
              AND days_before = ?
              AND sent_year = ?
            LIMIT 1
            """,
            (recipient_id, target_key, days_before, sent_year),
        ) as cursor:
            row = await cursor.fetchone()
        return row is not None

    async def mark_reminder_sent(
        self,
        recipient_id: int,
        target_key: str,
        days_before: int,
        sent_year: int,
    ) -> bool:
        cursor = await self.db.conn.execute(
            """
            INSERT OR IGNORE INTO sent_reminders (
                recipient_id, target_key, days_before, sent_year
            )
            VALUES (?, ?, ?, ?)
            """,
            (recipient_id, target_key, days_before, sent_year),
        )
        await self.db.conn.commit()
        return cursor.rowcount > 0

    async def get_sent_reminders_for_years(
        self, years: set[int]
    ) -> set[tuple[int, str, int, int]]:
        if not years:
            return set()
        placeholders = ",".join("?" for _ in years)
        async with self.db.conn.execute(
            f"""
            SELECT recipient_id, target_key, days_before, sent_year
            FROM sent_reminders
            WHERE sent_year IN ({placeholders})
            """,
            list(years),
        ) as cursor:
            rows = await cursor.fetchall()
        return {
            (
                row["recipient_id"],
                row["target_key"],
                row["days_before"],
                row["sent_year"],
            )
            for row in rows
        }
