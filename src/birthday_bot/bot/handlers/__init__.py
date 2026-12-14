"""Telegram update routers."""

from birthday_bot.bot.handlers.birthdays import router as birthdays_router
from birthday_bot.bot.handlers.common import router as common_router

__all__ = ["birthdays_router", "common_router"]
