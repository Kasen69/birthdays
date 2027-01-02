from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from bot.db.models import (
    BirthdayEntry,
    BotStats,
    ChatMemberView,
    ChatRecord,
    ManualBirthdayRecord,
    UserRecord,
)


class BaseDatabase(ABC):
    """Abstract async database lifecycle interface (SQLite or PostgreSQL)."""

    backend_name: str

    @abstractmethod
    async def connect(self) -> None:
        """Open connection/pool and ensure schema & indexes exist."""

    @abstractmethod
    async def close(self) -> None:
        """Gracefully close database connections/pool."""


class BaseRepository(ABC):
    """Abstract data access contract implemented by SQLite and PostgreSQL backends."""

    backend_name: str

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

    # Chats
    @abstractmethod
    async def upsert_chat(
        self,
        chat_id: int,
        title: str,
        reminder_days: str = "7,3,1,0",
        reminder_hour: int = 9,
        timezone: str = "Europe/Kyiv",
    ) -> ChatRecord: ...

    @abstractmethod
    async def get_chat(self, chat_id: int) -> ChatRecord | None: ...

    @abstractmethod
    async def get_active_chats(self) -> list[ChatRecord]: ...

    @abstractmethod
    async def set_chat_active(self, chat_id: int, is_active: bool) -> None: ...

    @abstractmethod
    async def update_chat_title(self, chat_id: int, title: str) -> None: ...

    @abstractmethod
    async def toggle_chat_reminder_day(
        self, chat_id: int, day: int
    ) -> ChatRecord | None: ...

    @abstractmethod
    async def update_chat_reminder_hour(
        self, chat_id: int, hour: int
    ) -> ChatRecord | None: ...

    # Users
    @abstractmethod
    async def upsert_user(
        self,
        user_id: int,
        username: str | None,
        default_display_name: str,
    ) -> UserRecord: ...

    @abstractmethod
    async def get_user(self, user_id: int) -> UserRecord | None: ...

    @abstractmethod
    async def update_user_display_name(self, user_id: int, display_name: str) -> None: ...

    @abstractmethod
    async def update_user_birthday(
        self,
        user_id: int,
        birth_day: int | None,
        birth_month: int | None,
        birth_year: int | None,
    ) -> None: ...

    @abstractmethod
    async def update_user_wishlist(self, user_id: int, wishlist: str | None) -> None: ...

    @abstractmethod
    async def set_user_blocked(self, user_id: int, is_blocked: bool) -> None: ...

    # Chat members
    @abstractmethod
    async def add_chat_member(
        self,
        chat_id: int,
        user_id: int,
        *,
        enable_notifications: bool = True,
    ) -> None: ...

    @abstractmethod
    async def remove_chat_member(self, chat_id: int, user_id: int) -> bool: ...

    @abstractmethod
    async def toggle_member_notifications(
        self, chat_id: int, user_id: int
    ) -> bool | None: ...

    @abstractmethod
    async def get_user_chats(self, user_id: int) -> list[ChatMemberView]: ...

    @abstractmethod
    async def get_chat_subscribers(self, chat_id: int) -> list[UserRecord]: ...

    # Manual birthdays & auto-merge
    @abstractmethod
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
    ) -> ManualBirthdayRecord: ...

    @abstractmethod
    async def get_manual_birthday(
        self, manual_id: int
    ) -> ManualBirthdayRecord | None: ...

    @abstractmethod
    async def list_manual_birthdays(
        self, chat_id: int
    ) -> list[ManualBirthdayRecord]: ...

    @abstractmethod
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
    ) -> ManualBirthdayRecord | None: ...

    @abstractmethod
    async def delete_manual_birthday(self, manual_id: int) -> bool: ...

    @abstractmethod
    async def find_duplicate_username_in_chat(
        self,
        chat_id: int,
        username: str | None,
        *,
        exclude_manual_id: int | None = None,
    ) -> str | None: ...

    @abstractmethod
    async def merge_manual_birthdays_for_user(
        self,
        user_id: int,
        username: str | None,
    ) -> list[ManualBirthdayRecord]: ...

    # Unified birthday queries
    @abstractmethod
    async def get_chat_birthdays(self, chat_id: int) -> list[BirthdayEntry]: ...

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

    # Sent reminders (idempotency)
    @abstractmethod
    async def has_reminder_been_sent(
        self,
        recipient_id: int,
        target_key: str,
        days_before: int,
        sent_year: int,
    ) -> bool: ...

    @abstractmethod
    async def mark_reminder_sent(
        self,
        recipient_id: int,
        target_key: str,
        days_before: int,
        sent_year: int,
    ) -> bool: ...

    @abstractmethod
    async def get_sent_reminders_for_years(
        self, years: set[int]
    ) -> set[tuple[int, str, int, int]]: ...

    # Statistics
    @abstractmethod
    async def get_bot_stats(self) -> BotStats: ...
