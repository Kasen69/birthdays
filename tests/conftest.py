"""Shared pytest fixtures for the birthday bot test suite."""

from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from birthday_bot.config import Settings
from birthday_bot.repositories.birthday_repo import BirthdayRepository
from birthday_bot.services.birthday_service import BirthdayService


@pytest.fixture
async def repository(tmp_path: Path) -> BirthdayRepository:
    """Provide an initialized SQLite repository backed by a temporary file."""
    repo = BirthdayRepository(tmp_path / "test_birthdays.db")
    await repo.init()
    return repo


@pytest.fixture
async def service(repository: BirthdayRepository) -> BirthdayService:
    """Provide a BirthdayService connected to the temporary repository."""
    return BirthdayService(repository=repository, tzinfo=ZoneInfo("Europe/Kyiv"))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Provide deterministic test application settings."""
    return Settings(
        bot_token="123456:TEST_TOKEN",
        db_path=tmp_path / "test_birthdays.db",
        timezone="Europe/Kyiv",
        reminder_hour=9,
        reminder_minute=0,
        remind_days_before=1,
        log_level="INFO",
    )
