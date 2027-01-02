from __future__ import annotations

from dataclasses import dataclass, field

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


def make_user_target_key(user_id: int) -> str:
    return f"user:{user_id}"


def make_manual_target_key(manual_id: int, username: str | None) -> str:
    norm = normalize_username(username)
    if norm:
        return f"username:{norm}"
    return f"manual:{manual_id}"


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


@dataclass(frozen=True)
class BotStats:
    """Aggregated bot statistics calculated in a single database query."""

    active_chats: int
    total_users: int
    users_with_birthday: int
    manual_birthdays: int
    sent_reminders: int
