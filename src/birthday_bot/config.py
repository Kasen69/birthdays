"""Application configuration loaded from environment variables."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


def _parse_int_env(name: str, default: int, *, min_value: int, max_value: int) -> int:
    """Parse and range-validate an integer environment variable."""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default

    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got: {raw!r}") from exc

    if not (min_value <= value <= max_value):
        raise ValueError(
            f"Environment variable {name} must be between {min_value} and {max_value}, "
            f"got: {value}"
        )
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable runtime settings for the birthday reminder bot."""

    bot_token: str
    db_path: Path = Path("birthdays.db")
    timezone: str = "Europe/Kyiv"
    reminder_hour: int = 9
    reminder_minute: int = 0
    remind_days_before: int = 1
    log_level: str = "INFO"

    @property
    def tzinfo(self) -> ZoneInfo:
        """Return the configured IANA timezone object."""
        return ZoneInfo(self.timezone)

    @property
    def log_level_int(self) -> int:
        """Return the numeric logging level."""
        return getattr(logging, self.log_level, logging.INFO)

    @classmethod
    def from_env(cls, *, load_env_file: bool = True) -> Settings:
        """Load and validate application settings from environment variables."""
        if load_env_file:
            load_dotenv()

        bot_token = os.getenv("BOT_TOKEN", "").strip()
        if not bot_token:
            raise ValueError("Missing required environment variable: BOT_TOKEN")

        db_path_raw = os.getenv("DB_PATH", "birthdays.db").strip() or "birthdays.db"
        timezone = os.getenv("TIMEZONE", "Europe/Kyiv").strip() or "Europe/Kyiv"
        try:
            ZoneInfo(timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Invalid TIMEZONE value: {timezone!r}") from exc

        reminder_hour = _parse_int_env("REMINDER_HOUR", 9, min_value=0, max_value=23)
        reminder_minute = _parse_int_env("REMINDER_MINUTE", 0, min_value=0, max_value=59)
        remind_days_before = _parse_int_env("REMIND_DAYS_BEFORE", 1, min_value=0, max_value=30)

        log_level = (os.getenv("LOG_LEVEL", "INFO").strip() or "INFO").upper()
        if log_level not in VALID_LOG_LEVELS:
            allowed = ", ".join(sorted(VALID_LOG_LEVELS))
            raise ValueError(f"Invalid LOG_LEVEL {log_level!r}. Expected one of: {allowed}")

        return cls(
            bot_token=bot_token,
            db_path=Path(db_path_raw),
            timezone=timezone,
            reminder_hour=reminder_hour,
            reminder_minute=reminder_minute,
            remind_days_before=remind_days_before,
            log_level=log_level,
        )
