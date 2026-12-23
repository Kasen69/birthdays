from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.filters import Command
from aiogram.types import ChatMemberUpdated, Message

from bot.config import Settings
from bot.db.repository import Repository
from bot.keyboards.inline import build_group_setup_keyboard
from bot.services.formatting import esc
from bot.services.permissions import is_chat_admin

logger = logging.getLogger(__name__)

router = Router(name="group")

GROUP_TYPES = {ChatType.GROUP, ChatType.SUPERGROUP}
LEFT_STATUSES = {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
ACTIVE_BOT_STATUSES = {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR}


@router.message(Command("setup"), F.chat.type.in_(GROUP_TYPES))
async def cmd_setup_group(
    message: Message,
    bot: Bot,
    repo: Repository,
    settings: Settings,
) -> None:
    if not message.from_user:
        return

    chat_id = message.chat.id
    user_id = message.from_user.id

    if not await is_chat_admin(bot, chat_id, user_id):
        await message.reply(
            "⛔ Команду <code>/setup</code> може викликати лише адміністратор цього чату."
        )
        return

    chat_title = message.chat.title or f"Чат {chat_id}"
    await repo.upsert_chat(
        chat_id=chat_id,
        title=chat_title,
        reminder_days=settings.default_reminder_days,
        reminder_hour=settings.default_reminder_hour,
        timezone=settings.default_timezone,
    )

    me = await bot.get_me()
    if not me.username:
        await message.reply("⚠️ Не вдалося отримати username бота.")
        return

    text = (
        f"🎂 <b>Нагадування про дні народження для чату «{esc(chat_title)}» налаштовано!</b>\n\n"
        "Усі нагадування надсилаються <b>лише в особисті повідомлення</b> (жодного спаму в групу).\n\n"
        "Натисніть кнопку нижче та запустіть бота, щоб:\n"
        "• вказати свою дату народження та вішліст (1 раз на всі чати);\n"
        "• отримувати нагадування про ДН учасників цього чату.\n\n"
        "<i>Адміністратори можуть керувати ручними записами, інтервалами та часом розсилки "
        "через розділ «⚙️ Адмін-панель» у ЛС з ботом.</i>"
    )

    await message.answer(
        text,
        reply_markup=build_group_setup_keyboard(me.username, chat_id),
    )


@router.message(F.chat.type.in_(GROUP_TYPES), F.new_chat_title)
async def on_group_title_changed(message: Message, repo: Repository) -> None:
    if message.new_chat_title:
        await repo.update_chat_title(message.chat.id, message.new_chat_title)


@router.my_chat_member(F.chat.type.in_(GROUP_TYPES))
async def on_bot_membership_changed(
    event: ChatMemberUpdated,
    repo: Repository,
    settings: Settings,
) -> None:
    chat_id = event.chat.id
    new_status = event.new_chat_member.status

    if new_status in LEFT_STATUSES:
        await repo.set_chat_active(chat_id, False)
        logger.info("Bot removed from chat %s; marked inactive", chat_id)
    elif new_status in ACTIVE_BOT_STATUSES:
        title = event.chat.title or f"Чат {chat_id}"
        await repo.upsert_chat(
            chat_id=chat_id,
            title=title,
            reminder_days=settings.default_reminder_days,
            reminder_hour=settings.default_reminder_hour,
            timezone=settings.default_timezone,
        )
        logger.info("Bot active in chat %s (%s)", chat_id, title)


@router.chat_member(F.chat.type.in_(GROUP_TYPES))
async def on_member_status_changed(
    event: ChatMemberUpdated,
    repo: Repository,
) -> None:
    """Auto-unsubscribe a user from this chat's notifications when they leave or are removed."""
    new_status = event.new_chat_member.status
    target_user = event.new_chat_member.user

    if target_user.is_bot:
        return

    if new_status in LEFT_STATUSES:
        removed = await repo.remove_chat_member(event.chat.id, target_user.id)
        if removed:
            logger.info(
                "User %s left chat %s; unsubscribed from notifications",
                target_user.id,
                event.chat.id,
            )
