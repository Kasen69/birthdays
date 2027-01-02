from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeAllGroupChats, BotCommandScopeAllPrivateChats

from bot.config import load_settings
from bot.db import Repository, create_database
from bot.handlers import setup_routers
from bot.services.scheduler import ReminderScheduler

logger = logging.getLogger(__name__)


async def configure_bot_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        commands=[
            BotCommand(command="start", description="Головне меню"),
            BotCommand(command="menu", description="Повернутись у головне меню"),
            BotCommand(command="profile", description="Мій профіль (ДН та вішліст)"),
            BotCommand(command="birthdays", description="Найближчі дні народження"),
            BotCommand(command="admin", description="Адмін-панель чатів"),
            BotCommand(command="stats", description="Статистика бота (адмін)"),
            BotCommand(command="help", description="Довідка"),
            BotCommand(command="cancel", description="Скасувати поточну дію"),
        ],
        scope=BotCommandScopeAllPrivateChats(),
    )
    await bot.set_my_commands(
        commands=[
            BotCommand(
                command="setup",
                description="Налаштувати нагадування у групі (адмін)",
            ),
            BotCommand(
                command="birthdays",
                description="Найближчі дні народження цього чату",
            ),
            BotCommand(
                command="profile",
                description="Мій профіль (ДН та вішліст у ЛС)",
            ),
            BotCommand(
                command="admin",
                description="Адмін-панель цього чату (адмін)",
            ),
            BotCommand(
                command="stats",
                description="Статистика бота (адмін)",
            ),
            BotCommand(
                command="help",
                description="Довідка по боту",
            ),
            BotCommand(
                command="start",
                description="Підключити нагадування / відкрити бота",
            ),
        ],
        scope=BotCommandScopeAllGroupChats(),
    )


async def run_bot() -> None:
    settings = load_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    db = create_database(
        database_url=settings.database_url,
        db_path=settings.db_path,
        pool_min_size=settings.db_pool_min_size,
        pool_max_size=settings.db_pool_max_size,
    )
    await db.connect()
    logger.info("Connected to database backend: %s", db.backend_name)
    repo = Repository(db)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(setup_routers())

    scheduler = ReminderScheduler(
        bot=bot,
        repo=repo,
        poll_seconds=settings.scheduler_poll_seconds,
    )

    try:
        await configure_bot_commands(bot)
        scheduler.start()
        logger.info("Starting Telegram Birthday Reminder Bot...")
        await dp.start_polling(
            bot,
            allowed_updates=[
                "message",
                "callback_query",
                "chat_member",
                "my_chat_member",
            ],
            repo=repo,
            settings=settings,
        )
    finally:
        await scheduler.stop()
        await bot.session.close()
        await db.close()
        logger.info("Bot shutdown complete")


def main() -> None:
    try:
        asyncio.run(run_bot())
    except (KeyboardInterrupt, SystemExit):
        pass


if __name__ == "__main__":
    main()
