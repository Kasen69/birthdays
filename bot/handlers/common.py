from __future__ import annotations

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from bot.db.repository import ManualBirthdayRecord, Repository

MAX_NAME_LEN = 100
MAX_WISHLIST_LEN = 1000


async def safe_edit_text(
    callback: CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Safely edit a callback message, ignoring Telegram's 'message is not modified' error."""
    if not callback.message or not isinstance(callback.message, Message):
        return
    try:
        await callback.message.edit_text(
            text,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


async def send_paginated_message(
    message: Message,
    pages: list[str],
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Send one or more paginated HTML messages, attaching reply_markup to the last page."""
    for idx, page in enumerate(pages):
        markup = reply_markup if idx == len(pages) - 1 else None
        await message.answer(
            page,
            reply_markup=markup,
            disable_web_page_preview=True,
        )


async def edit_or_send_paginated(
    callback: CallbackQuery,
    pages: list[str],
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Edit the first page into the callback message and send any overflow pages below it."""
    if not pages:
        return
    await safe_edit_text(callback, pages[0], reply_markup if len(pages) == 1 else None)
    if len(pages) > 1 and callback.message and isinstance(callback.message, Message):
        await send_paginated_message(callback.message, pages[1:], reply_markup)


async def ensure_user_and_merge(
    event: Message | CallbackQuery,
    repo: Repository,
) -> list[ManualBirthdayRecord]:
    """Upsert the Telegram user and auto-merge any manual birthday entries matching @username."""
    from_user = event.from_user
    if not from_user:
        return []
    await repo.upsert_user(
        user_id=from_user.id,
        username=from_user.username,
        default_display_name=from_user.full_name,
    )
    return await repo.merge_manual_birthdays_for_user(
        user_id=from_user.id,
        username=from_user.username,
    )
