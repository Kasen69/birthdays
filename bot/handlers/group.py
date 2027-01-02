from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.filters import Command
from aiogram.types import ChatMemberUpdated, Message

from bot.config import Settings
from bot.db.repository import Repository
from bot.handlers.common import send_paginated_message
from bot.keyboards.inline import build_dm_deeplink_keyboard, build_group_setup_keyboard
from bot.services.dates import today_in_tz
from bot.services.formatting import esc, format_birthday_list_pages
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


@router.message(Command("birthdays"), F.chat.type.in_(GROUP_TYPES))
async def cmd_group_birthdays(
    message: Message,
    bot: Bot,
    repo: Repository,
) -> None:
    chat = await repo.get_chat(message.chat.id)
    if not chat or not chat.is_active:
        await message.reply(
            "⚠️ Цей чат ще не налаштовано. Попросіть адміністратора викликати <code>/setup</code>."
        )
        return

    entries = await repo.get_chat_birthdays(chat.chat_id)
    pages = format_birthday_list_pages(
        entries,
        today_in_tz(chat.timezone),
        header=f"🎂 <b>Найближчі дні народження — «{esc(chat.title)}»</b>",
        show_chat_names=False,
        show_manual_badge=False,
    )
    me = await bot.get_me()
    reply_markup = (
        build_group_setup_keyboard(me.username, chat.chat_id) if me.username else None
    )
    await send_paginated_message(message, pages, reply_markup)


@router.message(Command("profile"), F.chat.type.in_(GROUP_TYPES))
async def cmd_group_profile(
    message: Message,
    bot: Bot,
    repo: Repository,
) -> None:
    me = await bot.get_me()
    if not me.username:
        return
    chat = await repo.get_chat(message.chat.id)
    payload = f"profile_{chat.chat_id}" if (chat and chat.is_active) else "profile"
    await message.reply(
        "👤 Редагування профілю (дати народження та вішліста) відбувається в особистих "
        "повідомленнях, щоб не засмічувати групу:",
        reply_markup=build_dm_deeplink_keyboard(
            "👤 Відкрити мій профіль у ЛС",
            me.username,
            payload,
        ),
    )


@router.message(Command("admin"), F.chat.type.in_(GROUP_TYPES))
async def cmd_group_admin(
    message: Message,
    bot: Bot,
    repo: Repository,
    settings: Settings,
) -> None:
    if not message.from_user:
        return
    chat_id = message.chat.id
    if not await is_chat_admin(bot, chat_id, message.from_user.id):
        await message.reply(
            "⛔ Команду <code>/admin</code> може викликати лише адміністратор цього чату."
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
        return
    await message.reply(
        f"⚙️ Керування чатом <b>«{esc(chat_title)}»</b> (список ДН, ручні записи, інтервали "
        "та час розсилки) доступне в особистих повідомленнях:",
        reply_markup=build_dm_deeplink_keyboard(
            "⚙️ Відкрити адмін-панель у ЛС",
            me.username,
            f"admin_{chat_id}",
        ),
    )


@router.message(Command("stats"), F.chat.type.in_(GROUP_TYPES))
async def cmd_group_stats(
    message: Message,
    bot: Bot,
) -> None:
    if not message.from_user:
        return
    if not await is_chat_admin(bot, message.chat.id, message.from_user.id):
        await message.reply(
            "⛔ Команду <code>/stats</code> може викликати лише адміністратор цього чату."
        )
        return

    me = await bot.get_me()
    if not me.username:
        return
    await message.reply(
        "📊 Статистика бота відкривається в особистих повідомленнях:",
        reply_markup=build_dm_deeplink_keyboard(
            "📊 Відкрити статистику в ЛС",
            me.username,
            "stats",
        ),
    )


@router.message(Command("start", "menu"), F.chat.type.in_(GROUP_TYPES))
async def cmd_group_start(
    message: Message,
    bot: Bot,
    repo: Repository,
) -> None:
    me = await bot.get_me()
    if not me.username:
        return
    chat = await repo.get_chat(message.chat.id)
    if chat and chat.is_active:
        await message.reply(
            f"🎂 Натисніть кнопку нижче, щоб підключити особисті нагадування для чату "
            f"<b>«{esc(chat.title)}»</b> та вказати свій ДН:",
            reply_markup=build_group_setup_keyboard(me.username, chat.chat_id),
        )
    else:
        await message.reply(
            "🎂 Щоб активувати нагадування для цього чату, адміністратор має викликати "
            "<code>/setup</code>.",
            reply_markup=build_dm_deeplink_keyboard(
                "🤖 Відкрити бота в ЛС",
                me.username,
                "menu",
            ),
        )


@router.message(Command("help"), F.chat.type.in_(GROUP_TYPES))
async def cmd_group_help(
    message: Message,
    bot: Bot,
    repo: Repository,
) -> None:
    me = await bot.get_me()
    chat = await repo.get_chat(message.chat.id)
    markup = None
    if me.username:
        if chat and chat.is_active:
            markup = build_group_setup_keyboard(me.username, chat.chat_id)
        else:
            markup = build_dm_deeplink_keyboard(
                "🤖 Відкрити бота в ЛС", me.username, "menu"
            )
    await message.reply(
        "ℹ️ <b>Команди бота в групі:</b>\n\n"
        "• <code>/setup</code> — налаштувати нагадування для чату (адмін)\n"
        "• <code>/birthdays</code> — показати найближчі ДН цього чату\n"
        "• <code>/profile</code> — відкрити свій профіль (ДН і вішліст) у ЛС\n"
        "• <code>/admin</code> — відкрити адмін-панель цього чату в ЛС (адмін)\n"
        "• <code>/stats</code> — статистика бота в ЛС (адмін)\n\n"
        "<i>Автоматичні нагадування надсилаються лише в особисті повідомлення без спаму в групі.</i>",
        reply_markup=markup,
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
