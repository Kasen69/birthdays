from __future__ import annotations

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
    parse_reminder_days,
    serialize_reminder_days,
)
from bot.db.postgres import PostgresDatabase, PostgresRepository
from bot.db.sqlite import SQLiteDatabase, SQLiteRepository


def create_repository(db: BaseDatabase) -> BaseRepository:
    """Select the concrete repository implementation matching the active DB backend."""
    if isinstance(db, PostgresDatabase):
        return PostgresRepository(db)
    if isinstance(db, SQLiteDatabase):
        return SQLiteRepository(db)
    raise TypeError(f"Unsupported database backend: {type(db).__name__}")


class Repository(BaseRepository):
    """
    Unified repository facade delegating transparently to PostgreSQL or SQLite
    depending on the passed Database instance.
    """

    def __init__(self, db: BaseDatabase) -> None:
        self.db = db
        self._impl: BaseRepository = create_repository(db)
        self.backend_name = self._impl.backend_name

    async def upsert_chat(
        self,
        chat_id: int,
        title: str,
        reminder_days: str = "7,3,1,0",
        reminder_hour: int = 9,
        timezone: str = "Europe/Kyiv",
    ) -> ChatRecord:
        return await self._impl.upsert_chat(
            chat_id=chat_id,
            title=title,
            reminder_days=reminder_days,
            reminder_hour=reminder_hour,
            timezone=timezone,
        )

    async def get_chat(self, chat_id: int) -> ChatRecord | None:
        return await self._impl.get_chat(chat_id)

    async def get_active_chats(self) -> list[ChatRecord]:
        return await self._impl.get_active_chats()

    async def set_chat_active(self, chat_id: int, is_active: bool) -> None:
        await self._impl.set_chat_active(chat_id, is_active)

    async def update_chat_title(self, chat_id: int, title: str) -> None:
        await self._impl.update_chat_title(chat_id, title)

    async def toggle_chat_reminder_day(self, chat_id: int, day: int) -> ChatRecord | None:
        return await self._impl.toggle_chat_reminder_day(chat_id, day)

    async def update_chat_reminder_hour(self, chat_id: int, hour: int) -> ChatRecord | None:
        return await self._impl.update_chat_reminder_hour(chat_id, hour)

    async def upsert_user(
        self,
        user_id: int,
        username: str | None,
        default_display_name: str,
    ) -> UserRecord:
        return await self._impl.upsert_user(user_id, username, default_display_name)

    async def get_user(self, user_id: int) -> UserRecord | None:
        return await self._impl.get_user(user_id)

    async def update_user_display_name(self, user_id: int, display_name: str) -> None:
        await self._impl.update_user_display_name(user_id, display_name)

    async def update_user_birthday(
        self,
        user_id: int,
        birth_day: int | None,
        birth_month: int | None,
        birth_year: int | None,
    ) -> None:
        await self._impl.update_user_birthday(user_id, birth_day, birth_month, birth_year)

    async def update_user_wishlist(self, user_id: int, wishlist: str | None) -> None:
        await self._impl.update_user_wishlist(user_id, wishlist)

    async def set_user_blocked(self, user_id: int, is_blocked: bool) -> None:
        await self._impl.set_user_blocked(user_id, is_blocked)

    async def add_chat_member(
        self,
        chat_id: int,
        user_id: int,
        *,
        enable_notifications: bool = True,
    ) -> None:
        await self._impl.add_chat_member(
            chat_id, user_id, enable_notifications=enable_notifications
        )

    async def remove_chat_member(self, chat_id: int, user_id: int) -> bool:
        return await self._impl.remove_chat_member(chat_id, user_id)

    async def toggle_member_notifications(self, chat_id: int, user_id: int) -> bool | None:
        return await self._impl.toggle_member_notifications(chat_id, user_id)

    async def get_user_chats(self, user_id: int) -> list[ChatMemberView]:
        return await self._impl.get_user_chats(user_id)

    async def get_chat_subscribers(self, chat_id: int) -> list[UserRecord]:
        return await self._impl.get_chat_subscribers(chat_id)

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
        return await self._impl.create_manual_birthday(
            chat_id=chat_id,
            name=name,
            username=username,
            birth_day=birth_day,
            birth_month=birth_month,
            birth_year=birth_year,
            wishlist=wishlist,
            created_by=created_by,
        )

    async def get_manual_birthday(self, manual_id: int) -> ManualBirthdayRecord | None:
        return await self._impl.get_manual_birthday(manual_id)

    async def list_manual_birthdays(self, chat_id: int) -> list[ManualBirthdayRecord]:
        return await self._impl.list_manual_birthdays(chat_id)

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
        return await self._impl.update_manual_birthday(
            manual_id,
            name=name,
            username=username,
            birth_day=birth_day,
            birth_month=birth_month,
            birth_year=birth_year,
            wishlist=wishlist,
        )

    async def delete_manual_birthday(self, manual_id: int) -> bool:
        return await self._impl.delete_manual_birthday(manual_id)

    async def find_duplicate_username_in_chat(
        self,
        chat_id: int,
        username: str | None,
        *,
        exclude_manual_id: int | None = None,
    ) -> str | None:
        return await self._impl.find_duplicate_username_in_chat(
            chat_id, username, exclude_manual_id=exclude_manual_id
        )

    async def merge_manual_birthdays_for_user(
        self,
        user_id: int,
        username: str | None,
    ) -> list[ManualBirthdayRecord]:
        return await self._impl.merge_manual_birthdays_for_user(user_id, username)

    async def get_chat_birthdays(self, chat_id: int) -> list[BirthdayEntry]:
        return await self._impl.get_chat_birthdays(chat_id)

    async def has_reminder_been_sent(
        self,
        recipient_id: int,
        target_key: str,
        days_before: int,
        sent_year: int,
    ) -> bool:
        return await self._impl.has_reminder_been_sent(
            recipient_id, target_key, days_before, sent_year
        )

    async def mark_reminder_sent(
        self,
        recipient_id: int,
        target_key: str,
        days_before: int,
        sent_year: int,
    ) -> bool:
        return await self._impl.mark_reminder_sent(
            recipient_id, target_key, days_before, sent_year
        )

    async def get_sent_reminders_for_years(
        self, years: set[int]
    ) -> set[tuple[int, str, int, int]]:
        return await self._impl.get_sent_reminders_for_years(years)

    async def get_bot_stats(self) -> BotStats:
        return await self._impl.get_bot_stats()


__all__ = [
    "ALLOWED_REMINDER_DAYS",
    "BaseRepository",
    "BirthdayEntry",
    "BotStats",
    "ChatMemberView",
    "ChatRecord",
    "ManualBirthdayRecord",
    "PostgresRepository",
    "Repository",
    "SQLiteRepository",
    "UserRecord",
    "create_repository",
    "make_manual_target_key",
    "make_user_target_key",
    "normalize_username",
    "parse_reminder_days",
    "serialize_reminder_days",
]
