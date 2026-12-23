from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    bot_token: str
    db_path: Path
    default_timezone: str = "Europe/Kyiv"
    default_reminder_hour: int = 9
    default_reminder_days: str = "7,3,1,0"
    scheduler_poll_seconds: int = 60
    log_level: str = "INFO"


def load_settings() -> Settings:
    load_dotenv()

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError(
            "BOT_TOKEN is not set. Create a .env file from .env.example and set BOT_TOKEN."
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
        default_timezone=default_timezone,
        default_reminder_hour=default_reminder_hour,
        default_reminder_days=default_reminder_days,
        scheduler_poll_seconds=scheduler_poll_seconds,
        log_level=log_level,
    )
