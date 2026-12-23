from aiogram import Router

from bot.handlers.admin import router as admin_router
from bot.handlers.birthdays import router as birthdays_router
from bot.handlers.group import router as group_router
from bot.handlers.onboarding import router as onboarding_router


def setup_routers() -> Router:
    root = Router()
    root.include_router(group_router)
    root.include_router(onboarding_router)
    root.include_router(birthdays_router)
    root.include_router(admin_router)
    return root


__all__ = ["setup_routers"]
