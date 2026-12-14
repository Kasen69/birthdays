"""Tests for scheduled reminder delivery and APScheduler configuration."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock

from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

from birthday_bot.config import Settings
from birthday_bot.services.birthday_service import BirthdayService
from birthday_bot.services.scheduler import (
    create_birthday_scheduler,
    send_upcoming_birthday_reminders,
)


async def test_send_upcoming_reminders_delivers_html_messages(
    service: BirthdayService,
    settings: Settings,
) -> None:
    await service.add_birthday(manager_id=100, raw_name="Олег <Dev>", raw_date="15.06")
    await service.add_birthday(manager_id=100, raw_name="Анна & Ко", raw_date="15.06")
    await service.add_birthday(manager_id=200, raw_name="Інший День", raw_date="20.06")

    bot = AsyncMock()
    now = datetime(2026, 6, 14, 9, 0, tzinfo=settings.tzinfo)

    sent = await send_upcoming_birthday_reminders(
        bot=bot,
        service=service,
        settings=settings,
        now=now,
    )

    assert sent == 1
    bot.send_message.assert_awaited_once()
    call_kwargs = bot.send_message.await_args.kwargs
    assert call_kwargs["chat_id"] == 100
    assert "Анна &amp; Ко" in call_kwargs["text"]
    assert "Олег &lt;Dev&gt;" in call_kwargs["text"]
    assert "Завтра (15.06)" in call_kwargs["text"]


async def test_send_upcoming_reminders_continues_after_blocked_user(
    service: BirthdayService,
    settings: Settings,
) -> None:
    await service.add_birthday(manager_id=100, raw_name="Користувач 1", raw_date="15.06")
    await service.add_birthday(manager_id=200, raw_name="Користувач 2", raw_date="15.06")

    bot = AsyncMock()
    forbidden = TelegramForbiddenError(
        method=SendMessage(chat_id=100, text="test"),
        message="Forbidden: bot was blocked by the user",
    )
    bot.send_message.side_effect = [forbidden, None]

    now = datetime(2026, 6, 14, 9, 0, tzinfo=settings.tzinfo)
    sent = await send_upcoming_birthday_reminders(
        bot=bot,
        service=service,
        settings=settings,
        now=now,
    )

    assert sent == 1
    assert bot.send_message.await_count == 2


def test_create_birthday_scheduler_registers_daily_job(
    service: BirthdayService,
    settings: Settings,
) -> None:
    bot = AsyncMock()
    scheduler = create_birthday_scheduler(bot=bot, service=service, settings=settings)

    job = scheduler.get_job("daily_birthday_reminders")
    assert job is not None
    assert job.misfire_grace_time == 3600
