"""Scheduled daily birthday reminder notifications."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from birthday_bot.bot.texts import format_reminder_message
from birthday_bot.config import Settings
from birthday_bot.services.birthday_service import BirthdayService

logger = logging.getLogger(__name__)


async def send_upcoming_birthday_reminders(
    bot: Bot,
    service: BirthdayService,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> int:
    """Check for upcoming birthdays and send HTML reminders to their owners.

    Returns the number of reminder messages delivered successfully.
    """
    current_time = now or datetime.now(tz=settings.tzinfo)
    target_date = (current_time + timedelta(days=settings.remind_days_before)).date()

    grouped_reminders = await service.get_reminders_for_date(target_date)
    if not grouped_reminders:
        logger.debug("No birthday reminders scheduled for %s", target_date.isoformat())
        return 0

    sent_count = 0
    for manager_id, birthdays in grouped_reminders.items():
        text = format_reminder_message(
            birthdays=birthdays,
            target_date=target_date,
            days_before=settings.remind_days_before,
        )
        try:
            await bot.send_message(chat_id=manager_id, text=text)
            sent_count += 1
        except TelegramForbiddenError:
            logger.warning(
                "Cannot send reminder to user %s: bot was blocked or chat is inaccessible",
                manager_id,
            )
        except TelegramAPIError:
            logger.exception("Telegram API error while sending reminder to user %s", manager_id)

    logger.info(
        "Sent %d/%d birthday reminder(s) for %s",
        sent_count,
        len(grouped_reminders),
        target_date.isoformat(),
    )
    return sent_count


def create_birthday_scheduler(
    bot: Bot,
    service: BirthdayService,
    settings: Settings,
) -> AsyncIOScheduler:
    """Configure an AsyncIOScheduler for daily birthday checks (not yet started)."""
    scheduler = AsyncIOScheduler(timezone=settings.tzinfo)
    scheduler.add_job(
        send_upcoming_birthday_reminders,
        trigger="cron",
        id="daily_birthday_reminders",
        replace_existing=True,
        misfire_grace_time=3600,
        hour=settings.reminder_hour,
        minute=settings.reminder_minute,
        kwargs={
            "bot": bot,
            "service": service,
            "settings": settings,
        },
    )
    return scheduler
