from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

POSTGRES_SCHEMES = ("postgresql://", "postgres://")


def is_postgres_url(url: str | None) -> bool:
    if not url:
        return False
    return url.strip().lower().startswith(POSTGRES_SCHEMES)


@dataclass(frozen=True)
class Settings:
    bot_token: str
    db_path: Path
    database_url: str | None = None
    db_pool_min_size: int = 2
    db_pool_max_size: int = 10
    default_timezone: str = "Europe/Kyiv"
    default_reminder_hour: int = 9
    default_reminder_days: str = "7,3,1,0"
    scheduler_poll_seconds: int = 60
    log_level: str = "INFO"

    @property
    def uses_postgres(self) -> bool:
        return is_postgres_url(self.database_url)


def load_settings() -> Settings:
    load_dotenv()

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError(
            "BOT_TOKEN is not set. Create a .env file from .env.example and set BOT_TOKEN."
        )

    raw_db_url = os.getenv("DATABASE_URL", "").strip()
    database_url: str | None = raw_db_url or None
    if database_url is not None and not is_postgres_url(database_url):
        raise RuntimeError(
            "DATABASE_URL must start with 'postgresql://' or 'postgres://'. "
            "Leave DATABASE_URL empty to use the SQLite fallback (DB_PATH)."
        )

    db_pool_min_size = int(os.getenv("DB_POOL_MIN_SIZE", "2"))
    db_pool_max_size = int(os.getenv("DB_POOL_MAX_SIZE", "10"))
    if db_pool_min_size < 1 or db_pool_max_size < db_pool_min_size:
        raise RuntimeError(
            "DB_POOL_MIN_SIZE must be >= 1 and DB_POOL_MAX_SIZE must be >= DB_POOL_MIN_SIZE."
        )

    db_path = Path(os.getenv("DB_PATH", "data/birthdays.db"))
    default_timezone = os.getenv("DEFAULT_TIMEZONE", "Europe/Kyiv").strip() or "Europe/Kyiv"
    default_reminder_hour = int(os.getenv("DEFAULT_REMINDER_HOUR", "9"))
    if not 0 <= default_reminder_hour <= 23:
        raise RuntimeError("DEFAULT_REMINDER_HOUR must be between 0 and 23.")

    default_reminder_days = os.getenv("DEFAULT_REMINDER_DAYS", "7,3,1,0").strip() or "7,3,1,0"
    scheduler_poll_seconds = max(10, int(os.getenv("SCHEDULER_POLL_SECONDS", "60")))
    log_level = os.getenv("LOG_LEVEL", "INFO").upper().strip() or "INFO"

    return Settings(
        bot_token=bot_token,
        db_path=db_path,
        database_url=database_url,
        db_pool_min_size=db_pool_min_size,
        db_pool_max_size=db_pool_max_size,
        default_timezone=default_timezone,
        default_reminder_hour=default_reminder_hour,
        default_reminder_days=default_reminder_days,
        scheduler_poll_seconds=scheduler_poll_seconds,
        log_level=log_level,
    )
