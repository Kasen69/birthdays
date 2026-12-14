"""Tests for environment-based Settings loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from birthday_bot.config import Settings


def _clear_bot_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "BOT_TOKEN",
        "DB_PATH",
        "TIMEZONE",
        "REMINDER_HOUR",
        "REMINDER_MINUTE",
        "REMIND_DAYS_BEFORE",
        "LOG_LEVEL",
    ):
        monkeypatch.delenv(key, raising=False)


def test_settings_from_env_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_bot_env(monkeypatch)
    monkeypatch.setenv("BOT_TOKEN", "12345:abc")

    settings = Settings.from_env(load_env_file=False)

    assert settings.bot_token == "12345:abc"
    assert settings.db_path == Path("birthdays.db")
    assert settings.timezone == "Europe/Kyiv"
    assert settings.reminder_hour == 9
    assert settings.reminder_minute == 0
    assert settings.remind_days_before == 1
    assert settings.log_level == "INFO"


def test_settings_from_env_custom_values(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_bot_env(monkeypatch)
    monkeypatch.setenv("BOT_TOKEN", "999:token")
    monkeypatch.setenv("DB_PATH", "data/custom.db")
    monkeypatch.setenv("TIMEZONE", "UTC")
    monkeypatch.setenv("REMINDER_HOUR", "8")
    monkeypatch.setenv("REMINDER_MINUTE", "30")
    monkeypatch.setenv("REMIND_DAYS_BEFORE", "2")
    monkeypatch.setenv("LOG_LEVEL", "debug")

    settings = Settings.from_env(load_env_file=False)

    assert settings.db_path == Path("data/custom.db")
    assert settings.timezone == "UTC"
    assert settings.reminder_hour == 8
    assert settings.reminder_minute == 30
    assert settings.remind_days_before == 2
    assert settings.log_level == "DEBUG"


def test_settings_missing_token_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_bot_env(monkeypatch)

    with pytest.raises(ValueError, match="BOT_TOKEN"):
        Settings.from_env(load_env_file=False)


@pytest.mark.parametrize(
    ("env_var", "bad_value"),
    [
        ("TIMEZONE", "Mars/Olympus"),
        ("REMINDER_HOUR", "24"),
        ("REMINDER_HOUR", "abc"),
        ("REMINDER_MINUTE", "-1"),
        ("REMIND_DAYS_BEFORE", "31"),
        ("LOG_LEVEL", "VERBOSE"),
    ],
)
def test_settings_invalid_values_raise(
    monkeypatch: pytest.MonkeyPatch,
    env_var: str,
    bad_value: str,
) -> None:
    _clear_bot_env(monkeypatch)
    monkeypatch.setenv("BOT_TOKEN", "12345:abc")
    monkeypatch.setenv(env_var, bad_value)

    with pytest.raises(ValueError):
        Settings.from_env(load_env_file=False)
