from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError

from bot.db.repository import ChatRecord, Repository

logger = logging.getLogger(__name__)

# Telegram GroupAnonymousBot user ID for anonymous group admins
ANONYMOUS_ADMIN_ID = 1087968824

ADMIN_STATUSES = {
    ChatMemberStatus.CREATOR,
    ChatMemberStatus.ADMINISTRATOR,
}

ACTIVE_MEMBER_STATUSES = {
    ChatMemberStatus.CREATOR,
    ChatMemberStatus.ADMINISTRATOR,
    ChatMemberStatus.MEMBER,
    ChatMemberStatus.RESTRICTED,
}


async def is_chat_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    if user_id == ANONYMOUS_ADMIN_ID:
        return True
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        return member.status in ADMIN_STATUSES
    except TelegramAPIError as exc:
        logger.debug(
            "Failed to verify admin status for user=%s in chat=%s: %s",
            user_id,
            chat_id,
            exc,
        )
        return False


async def check_user_in_chat(bot: Bot, chat_id: int, user_id: int) -> bool | None:
    """
    Returns True if user is an active member of chat_id, False if left/kicked,
    or None if Telegram API could not verify.
    """
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        return member.status in ACTIVE_MEMBER_STATUSES
    except TelegramAPIError as exc:
        logger.debug(
            "Failed to verify membership for user=%s in chat=%s: %s",
            user_id,
            chat_id,
            exc,
        )
        return None


async def get_admin_chats_for_user(
    bot: Bot, repo: Repository, user_id: int
) -> list[ChatRecord]:
    active_chats = await repo.get_active_chats()
    managed: list[ChatRecord] = []
    for chat in active_chats:
        if await is_chat_admin(bot, chat.chat_id, user_id):
            managed.append(chat)
    return managed
