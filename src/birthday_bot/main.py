"""Application wiring, lifecycle hooks, and bot entrypoint."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from birthday_bot.bot.handlers import birthdays_router, common_router
from birthday_bot.config import Settings
from birthday_bot.repositories.birthday_repo import BirthdayRepository
from birthday_bot.services.birthday_service import BirthdayService
from birthday_bot.services.scheduler import create_birthday_scheduler

logger = logging.getLogger(__name__)

BOT_COMMANDS: tuple[BotCommand, ...] = (
    BotCommand(command="start", description="Початок роботи та довідка"),
    BotCommand(command="add_bd", description="Додати день народження"),
    BotCommand(command="birthdays", description="Список, редагування та видалення"),
    BotCommand(command="cancel", description="Скасувати поточну дію"),
    BotCommand(command="id", description="Дізнатися свій Telegram ID"),
)


def configure_logging(level: int) -> None:
    """Configure application-wide structured console logging."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )


def create_dispatcher(service: BirthdayService) -> Dispatcher:
    """Build the aiogram Dispatcher with dependency injection and routers."""
    dp = Dispatcher(birthday_service=service)
    dp.include_router(common_router)
    dp.include_router(birthdays_router)
    return dp


async def run_bot(settings: Settings | None = None) -> None:
    """Initialize dependencies, start the reminder scheduler, and begin polling."""
    app_settings = settings or Settings.from_env()
    configure_logging(app_settings.log_level_int)

    repository = BirthdayRepository(app_settings.db_path)
    service = BirthdayService(repository=repository, tzinfo=app_settings.tzinfo)
    await service.init()

    bot = Bot(
        token=app_settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = create_dispatcher(service)
    scheduler = create_birthday_scheduler(bot=bot, service=service, settings=app_settings)

    await bot.set_my_commands(list(BOT_COMMANDS))
    scheduler.start()

    logger.info(
        "Birthday bot started (timezone=%s, reminder=%02d:%02d, days_before=%d)",
        app_settings.timezone,
        app_settings.reminder_hour,
        app_settings.reminder_minute,
        app_settings.remind_days_before,
    )

    try:
        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
        )
    finally:
        logger.info("Shutting down birthday bot...")
        if scheduler.running:
            scheduler.shutdown(wait=False)
        await bot.session.close()


def run() -> None:
    """Synchronous CLI entrypoint."""
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user interrupt")
