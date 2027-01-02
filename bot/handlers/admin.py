from __future__ import annotations

import re

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.db.repository import Repository, normalize_username
from bot.handlers.common import (
    MAX_NAME_LEN,
    MAX_WISHLIST_LEN,
    edit_or_send_paginated,
    safe_edit_text,
)
from bot.keyboards.callbacks import AdminCb, AdminDayCb, AdminHourCb, ManualCb, MenuCb
from bot.keyboards.inline import (
    build_admin_chat_menu_keyboard,
    build_admin_chats_keyboard,
    build_admin_hours_keyboard,
    build_admin_manuals_keyboard,
    build_admin_settings_keyboard,
    build_admin_stats_keyboard,
    build_cancel_keyboard,
    build_main_menu_keyboard,
    build_manual_delete_confirm_keyboard,
    build_manual_detail_keyboard,
    build_skip_cancel_keyboard,
)
from bot.services.dates import parse_birth_date, today_in_tz
from bot.services.formatting import (
    esc,
    format_birthday_list_pages,
    format_bot_stats_text,
    format_chat_settings_text,
    format_manual_entry_text,
)
from bot.services.permissions import get_admin_chats_for_user, is_chat_admin
from bot.states.forms import ManualBirthdayForm

router = Router(name="admin")

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{5,32}$")
TME_LINK_PREFIXES = ("https://t.me/", "http://t.me/", "t.me/")


def _parse_username_input(raw: str) -> str:
    text = raw.strip()
    lower = text.lower()
    for prefix in TME_LINK_PREFIXES:
        if lower.startswith(prefix):
            text = text[len(prefix) :].split("/", 1)[0].split("?", 1)[0]
            break
    cleaned = normalize_username(text)
    if not cleaned or not USERNAME_RE.match(cleaned):
        raise ValueError(
            "Некоректний @username. Він має містити 5–32 символи (латинські літери, цифри або _), "
            "наприклад <code>@ivan_petrenko</code>."
        )
    return cleaned


async def _verify_admin_callback(
    callback: CallbackQuery,
    bot: Bot,
    chat_id: int,
) -> bool:
    if not callback.from_user:
        return False
    if not await is_chat_admin(bot, chat_id, callback.from_user.id):
        await callback.answer(
            "⛔ Доступ дозволено лише адміністраторам цього чату.",
            show_alert=True,
        )
        return False
    return True


async def _verify_admin_message(
    message: Message,
    bot: Bot,
    chat_id: int,
    state: FSMContext,
) -> bool:
    if not message.from_user:
        return False
    if not await is_chat_admin(bot, chat_id, message.from_user.id):
        await state.clear()
        await message.answer(
            "⛔ У вас більше немає прав адміністратора в цьому чаті.",
            reply_markup=build_main_menu_keyboard(),
        )
        return False
    return True


# ------------------------------------------------------------------
# Admin Entry Point & Chat Selection
# ------------------------------------------------------------------


@router.message(Command("admin"), F.chat.type == ChatType.PRIVATE)
async def cmd_admin(
    message: Message, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    await state.clear()
    if not message.from_user:
        return
    chats = await get_admin_chats_for_user(bot, repo, message.from_user.id)
    if not chats:
        await message.answer(
            "⚙️ <b>Адмін-панель</b>\n\n"
            "Не знайдено активних чатів, де ви є адміністратором.\n"
            "Додайте бота в групу та викличте там команду <code>/setup</code>.",
            reply_markup=build_main_menu_keyboard(),
        )
        return
    await message.answer(
        "⚙️ <b>Адмін-панель</b>\n\nОберіть чат для керування:",
        reply_markup=build_admin_chats_keyboard(chats),
    )


@router.message(Command("stats"), F.chat.type == ChatType.PRIVATE)
async def cmd_stats(
    message: Message, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    await state.clear()
    if not message.from_user:
        return
    chats = await get_admin_chats_for_user(bot, repo, message.from_user.id)
    if not chats:
        await message.answer(
            "⛔ Статистика доступна лише адміністраторам підключених чатів.",
            reply_markup=build_main_menu_keyboard(),
        )
        return
    stats = await repo.get_bot_stats()
    await message.answer(
        format_bot_stats_text(stats, backend_name=repo.backend_name),
        reply_markup=build_admin_stats_keyboard(),
    )


@router.callback_query(MenuCb.filter(F.action == "stats"))
async def cb_admin_stats(
    callback: CallbackQuery, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    await state.clear()
    if not callback.from_user:
        return
    chats = await get_admin_chats_for_user(bot, repo, callback.from_user.id)
    if not chats:
        await callback.answer(
            "⛔ Статистика доступна лише адміністраторам підключених чатів.",
            show_alert=True,
        )
        return
    stats = await repo.get_bot_stats()
    await safe_edit_text(
        callback,
        format_bot_stats_text(stats, backend_name=repo.backend_name),
        build_admin_stats_keyboard(),
    )
    await callback.answer()


@router.callback_query(MenuCb.filter(F.action == "admin"))
async def cb_admin_chats(
    callback: CallbackQuery, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    await state.clear()
    if not callback.from_user:
        return
    chats = await get_admin_chats_for_user(bot, repo, callback.from_user.id)
    if not chats:
        await safe_edit_text(
            callback,
            "⚙️ <b>Адмін-панель</b>\n\n"
            "Не знайдено активних чатів, де ви є адміністратором.\n"
            "Додайте бота в групу та викличте там команду <code>/setup</code>.",
            build_main_menu_keyboard(),
        )
        await callback.answer()
        return

    await safe_edit_text(
        callback,
        "⚙️ <b>Адмін-панель</b>\n\nОберіть чат для керування:",
        build_admin_chats_keyboard(chats),
    )
    await callback.answer()


@router.callback_query(AdminCb.filter(F.action == "open"))
async def cb_admin_open_chat(
    callback: CallbackQuery,
    callback_data: AdminCb,
    bot: Bot,
    repo: Repository,
    state: FSMContext,
) -> None:
    await state.clear()
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    chat = await repo.get_chat(callback_data.chat_id)
    if not chat:
        await callback.answer("Чат не знайдено.", show_alert=True)
        return

    await safe_edit_text(
        callback,
        f"⚙️ <b>Керування чатом «{esc(chat.title)}»</b>\n\nОберіть дію:",
        build_admin_chat_menu_keyboard(chat.chat_id),
    )
    await callback.answer()


# ------------------------------------------------------------------
# Admin: Full Birthday List for Chat
# ------------------------------------------------------------------


@router.callback_query(AdminCb.filter(F.action == "list"))
async def cb_admin_chat_birthdays(
    callback: CallbackQuery,
    callback_data: AdminCb,
    bot: Bot,
    repo: Repository,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    chat = await repo.get_chat(callback_data.chat_id)
    if not chat:
        await callback.answer("Чат не знайдено.", show_alert=True)
        return

    entries = await repo.get_chat_birthdays(chat.chat_id)
    pages = format_birthday_list_pages(
        entries,
        today_in_tz(chat.timezone),
        header=f"📋 <b>Усі дні народження — «{esc(chat.title)}»</b>",
        show_chat_names=False,
        show_manual_badge=True,
    )
    back_kb = build_admin_chat_menu_keyboard(chat.chat_id)
    await edit_or_send_paginated(callback, pages, back_kb)
    await callback.answer()


# ------------------------------------------------------------------
# Admin: Reminder Intervals (7 / 3 / 1 / 0) and Hour Settings
# ------------------------------------------------------------------


@router.callback_query(AdminCb.filter(F.action == "settings"))
async def cb_admin_settings(
    callback: CallbackQuery,
    callback_data: AdminCb,
    bot: Bot,
    repo: Repository,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    chat = await repo.get_chat(callback_data.chat_id)
    if not chat:
        await callback.answer("Чат не знайдено.", show_alert=True)
        return
    await safe_edit_text(
        callback,
        format_chat_settings_text(chat),
        build_admin_settings_keyboard(chat),
    )
    await callback.answer()


@router.callback_query(AdminDayCb.filter())
async def cb_admin_toggle_day(
    callback: CallbackQuery,
    callback_data: AdminDayCb,
    bot: Bot,
    repo: Repository,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    chat = await repo.toggle_chat_reminder_day(callback_data.chat_id, callback_data.day)
    if not chat:
        await callback.answer("Чат не знайдено.", show_alert=True)
        return
    await safe_edit_text(
        callback,
        format_chat_settings_text(chat),
        build_admin_settings_keyboard(chat),
    )
    await callback.answer("Інтервали оновлено")


@router.callback_query(AdminCb.filter(F.action == "hours"))
async def cb_admin_hours(
    callback: CallbackQuery,
    callback_data: AdminCb,
    bot: Bot,
    repo: Repository,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    chat = await repo.get_chat(callback_data.chat_id)
    if not chat:
        await callback.answer("Чат не знайдено.", show_alert=True)
        return
    await safe_edit_text(
        callback,
        f"⏰ <b>Оберіть годину розсилки для чату «{esc(chat.title)}»</b>\n"
        f"Часовий пояс: <code>{esc(chat.timezone)}</code>",
        build_admin_hours_keyboard(chat),
    )
    await callback.answer()


@router.callback_query(AdminHourCb.filter())
async def cb_admin_set_hour(
    callback: CallbackQuery,
    callback_data: AdminHourCb,
    bot: Bot,
    repo: Repository,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    chat = await repo.update_chat_reminder_hour(callback_data.chat_id, callback_data.hour)
    if not chat:
        await callback.answer("Чат не знайдено.", show_alert=True)
        return
    await safe_edit_text(
        callback,
        format_chat_settings_text(chat),
        build_admin_settings_keyboard(chat),
    )
    await callback.answer(f"Годину розсилки змінено на {chat.reminder_hour:02d}:00")


# ------------------------------------------------------------------
# Admin: Manual Birthdays List & View
# ------------------------------------------------------------------


@router.callback_query(AdminCb.filter(F.action == "manuals"))
async def cb_admin_manuals(
    callback: CallbackQuery,
    callback_data: AdminCb,
    bot: Bot,
    repo: Repository,
    state: FSMContext,
) -> None:
    await state.clear()
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    chat = await repo.get_chat(callback_data.chat_id)
    if not chat:
        await callback.answer("Чат не знайдено.", show_alert=True)
        return
    manuals = await repo.list_manual_birthdays(chat.chat_id)
    if manuals:
        text = (
            f"✏️ <b>Ручні записи чату «{esc(chat.title)}»</b>\n\n"
            "Оберіть запис для редагування/видалення або додайте новий:"
        )
    else:
        text = (
            f"✏️ <b>Ручні записи чату «{esc(chat.title)}»</b>\n\n"
            "Поки що немає ручних записів. Ви можете додати людей, які ще не зайшли в бота."
        )
    await safe_edit_text(
        callback,
        text,
        build_admin_manuals_keyboard(chat.chat_id, manuals),
    )
    await callback.answer()


@router.callback_query(ManualCb.filter(F.action == "view"))
async def cb_manual_view(
    callback: CallbackQuery,
    callback_data: ManualCb,
    bot: Bot,
    repo: Repository,
    state: FSMContext,
) -> None:
    await state.clear()
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    record = await repo.get_manual_birthday(callback_data.manual_id)
    if not record or record.chat_id != callback_data.chat_id:
        await callback.answer("Запис не знайдено.", show_alert=True)
        return
    await safe_edit_text(
        callback,
        format_manual_entry_text(record),
        build_manual_detail_keyboard(record),
    )
    await callback.answer()


# ------------------------------------------------------------------
# Admin: Add Manual Birthday FSM
# ------------------------------------------------------------------


@router.callback_query(AdminCb.filter(F.action == "add_manual"))
async def cb_manual_add_start(
    callback: CallbackQuery,
    callback_data: AdminCb,
    bot: Bot,
    state: FSMContext,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    await state.set_state(ManualBirthdayForm.add_name)
    await state.update_data(chat_id=callback_data.chat_id)
    await safe_edit_text(
        callback,
        "➕ <b>Новий ручний запис (крок 1/4)</b>\n\nВведіть <b>ім'я</b> іменинника:",
        build_cancel_keyboard(AdminCb(action="manuals", chat_id=callback_data.chat_id)),
    )
    await callback.answer()


@router.message(ManualBirthdayForm.add_name, F.chat.type == ChatType.PRIVATE)
async def msg_manual_add_name(
    message: Message, bot: Bot, state: FSMContext
) -> None:
    data = await state.get_data()
    chat_id = data["chat_id"]
    if not await _verify_admin_message(message, bot, chat_id, state):
        return
    if not message.text:
        await message.answer("Будь ласка, введіть ім'я текстом.")
        return
    name = message.text.strip()
    if not name or len(name) > MAX_NAME_LEN:
        await message.answer(
            f"⚠️ Ім'я має містити від 1 до {MAX_NAME_LEN} символів."
        )
        return

    await state.update_data(name=name)
    await state.set_state(ManualBirthdayForm.add_birthday)
    await message.answer(
        "➕ <b>Новий ручний запис (крок 2/4)</b>\n\n"
        f"Ім'я: <b>{esc(name)}</b>\n"
        "Введіть <b>дату народження</b> у форматі <code>ДД.ММ</code> або <code>ДД.ММ.РРРР</code>:",
        reply_markup=build_cancel_keyboard(AdminCb(action="manuals", chat_id=chat_id)),
    )


@router.message(ManualBirthdayForm.add_birthday, F.chat.type == ChatType.PRIVATE)
async def msg_manual_add_birthday(
    message: Message, bot: Bot, state: FSMContext
) -> None:
    data = await state.get_data()
    chat_id = data["chat_id"]
    if not await _verify_admin_message(message, bot, chat_id, state):
        return
    if not message.text:
        await message.answer("Введіть дату у форматі <code>ДД.ММ</code> або <code>ДД.ММ.РРРР</code>.")
        return

    try:
        parsed = parse_birth_date(message.text)
    except ValueError as exc:
        await message.answer(
            f"⚠️ {exc}",
            reply_markup=build_cancel_keyboard(
                AdminCb(action="manuals", chat_id=chat_id)
            ),
        )
        return

    await state.update_data(
        birth_day=parsed.day,
        birth_month=parsed.month,
        birth_year=parsed.year,
    )
    await state.set_state(ManualBirthdayForm.add_username)
    await message.answer(
        "➕ <b>Новий ручний запис (крок 3/4)</b>\n\n"
        "Введіть <b>@username</b> людини (опційно).\n"
        "<i>Якщо людина пізніше зайде в бота під цим @username, запис автоматично "
        "об'єднається з її профілем без дублювання.</i>",
        reply_markup=build_skip_cancel_keyboard(
            skip_cb=AdminCb(action="skip_username", chat_id=chat_id),
            cancel_cb=AdminCb(action="manuals", chat_id=chat_id),
        ),
    )


@router.callback_query(
    ManualBirthdayForm.add_username, AdminCb.filter(F.action == "skip_username")
)
async def cb_manual_skip_username(
    callback: CallbackQuery,
    callback_data: AdminCb,
    bot: Bot,
    state: FSMContext,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        await state.clear()
        return
    await state.update_data(username=None)
    await state.set_state(ManualBirthdayForm.add_wishlist)
    await safe_edit_text(
        callback,
        "➕ <b>Новий ручний запис (крок 4/4)</b>\n\n"
        "Введіть <b>вішліст або нотатку</b> щодо подарунків (опційно):",
        build_skip_cancel_keyboard(
            skip_cb=AdminCb(action="skip_wish", chat_id=callback_data.chat_id),
            cancel_cb=AdminCb(action="manuals", chat_id=callback_data.chat_id),
        ),
    )
    await callback.answer()


@router.message(ManualBirthdayForm.add_username, F.chat.type == ChatType.PRIVATE)
async def msg_manual_add_username(
    message: Message, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    data = await state.get_data()
    chat_id = data["chat_id"]
    if not await _verify_admin_message(message, bot, chat_id, state):
        return
    if not message.text:
        await message.answer("Надішліть @username текстом або натисніть «Пропустити».")
        return

    try:
        username = _parse_username_input(message.text)
    except ValueError as exc:
        await message.answer(
            f"⚠️ {exc}",
            reply_markup=build_skip_cancel_keyboard(
                skip_cb=AdminCb(action="skip_username", chat_id=chat_id),
                cancel_cb=AdminCb(action="manuals", chat_id=chat_id),
            ),
        )
        return

    dup_reason = await repo.find_duplicate_username_in_chat(chat_id, username)
    if dup_reason:
        await message.answer(
            f"⚠️ Неможливо додати <code>@{esc(username)}</code>: {esc(dup_reason)}.\n"
            "Введіть інший @username або натисніть «Пропустити».",
            reply_markup=build_skip_cancel_keyboard(
                skip_cb=AdminCb(action="skip_username", chat_id=chat_id),
                cancel_cb=AdminCb(action="manuals", chat_id=chat_id),
            ),
        )
        return

    await state.update_data(username=username)
    await state.set_state(ManualBirthdayForm.add_wishlist)
    await message.answer(
        "➕ <b>Новий ручний запис (крок 4/4)</b>\n\n"
        "Введіть <b>вішліст або нотатку</b> щодо подарунків (опційно):",
        reply_markup=build_skip_cancel_keyboard(
            skip_cb=AdminCb(action="skip_wish", chat_id=chat_id),
            cancel_cb=AdminCb(action="manuals", chat_id=chat_id),
        ),
    )


async def _finalize_manual_add(
    repo: Repository,
    state: FSMContext,
    created_by: int,
    wishlist: str | None,
):
    data = await state.get_data()
    record = await repo.create_manual_birthday(
        chat_id=data["chat_id"],
        name=data["name"],
        username=data.get("username"),
        birth_day=data["birth_day"],
        birth_month=data["birth_month"],
        birth_year=data.get("birth_year"),
        wishlist=wishlist,
        created_by=created_by,
    )
    await state.clear()
    return record


@router.callback_query(
    ManualBirthdayForm.add_wishlist, AdminCb.filter(F.action == "skip_wish")
)
async def cb_manual_skip_wish(
    callback: CallbackQuery,
    callback_data: AdminCb,
    bot: Bot,
    repo: Repository,
    state: FSMContext,
) -> None:
    if not callback.from_user:
        return
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        await state.clear()
        return
    record = await _finalize_manual_add(repo, state, callback.from_user.id, None)
    await safe_edit_text(
        callback,
        "✅ Ручний запис створено!\n\n" + format_manual_entry_text(record),
        build_manual_detail_keyboard(record),
    )
    await callback.answer("Збережено")


@router.message(ManualBirthdayForm.add_wishlist, F.chat.type == ChatType.PRIVATE)
async def msg_manual_add_wishlist(
    message: Message, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    data = await state.get_data()
    chat_id = data["chat_id"]
    if not await _verify_admin_message(message, bot, chat_id, state):
        return
    if not message.from_user or not message.text:
        await message.answer("Надішліть текст вішліста або натисніть «Пропустити».")
        return

    wishlist = message.text.strip()
    if len(wishlist) > MAX_WISHLIST_LEN:
        await message.answer(
            f"⚠️ Текст занадто довгий (максимум {MAX_WISHLIST_LEN} символів)."
        )
        return

    record = await _finalize_manual_add(repo, state, message.from_user.id, wishlist)
    await message.answer(
        "✅ Ручний запис створено!\n\n" + format_manual_entry_text(record),
        reply_markup=build_manual_detail_keyboard(record),
    )


# ------------------------------------------------------------------
# Admin: Edit & Delete Manual Birthday
# ------------------------------------------------------------------


@router.callback_query(ManualCb.filter(F.action == "edit_name"))
async def cb_manual_edit_name(
    callback: CallbackQuery,
    callback_data: ManualCb,
    bot: Bot,
    state: FSMContext,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    await state.set_state(ManualBirthdayForm.edit_name)
    await state.update_data(
        chat_id=callback_data.chat_id, manual_id=callback_data.manual_id
    )
    await safe_edit_text(
        callback,
        "✏️ Введіть нове ім'я для запису:",
        build_cancel_keyboard(
            ManualCb(
                action="view",
                chat_id=callback_data.chat_id,
                manual_id=callback_data.manual_id,
            )
        ),
    )
    await callback.answer()


@router.message(ManualBirthdayForm.edit_name, F.chat.type == ChatType.PRIVATE)
async def msg_manual_edit_name(
    message: Message, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    data = await state.get_data()
    chat_id = data["chat_id"]
    manual_id = data["manual_id"]
    if not await _verify_admin_message(message, bot, chat_id, state):
        return
    if not message.text:
        await message.answer("Введіть ім'я текстом.")
        return
    name = message.text.strip()
    if not name or len(name) > MAX_NAME_LEN:
        await message.answer(f"⚠️ Ім'я має містити від 1 до {MAX_NAME_LEN} символів.")
        return

    record = await repo.update_manual_birthday(manual_id, name=name)
    await state.clear()
    if not record:
        await message.answer("Запис не знайдено.", reply_markup=build_main_menu_keyboard())
        return
    await message.answer(
        "✅ Ім'я оновлено!\n\n" + format_manual_entry_text(record),
        reply_markup=build_manual_detail_keyboard(record),
    )


@router.callback_query(ManualCb.filter(F.action == "edit_bday"))
async def cb_manual_edit_bday(
    callback: CallbackQuery,
    callback_data: ManualCb,
    bot: Bot,
    state: FSMContext,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    await state.set_state(ManualBirthdayForm.edit_birthday)
    await state.update_data(
        chat_id=callback_data.chat_id, manual_id=callback_data.manual_id
    )
    await safe_edit_text(
        callback,
        "📅 Введіть нову дату народження у форматі <code>ДД.ММ</code> або <code>ДД.ММ.РРРР</code>:",
        build_cancel_keyboard(
            ManualCb(
                action="view",
                chat_id=callback_data.chat_id,
                manual_id=callback_data.manual_id,
            )
        ),
    )
    await callback.answer()


@router.message(ManualBirthdayForm.edit_birthday, F.chat.type == ChatType.PRIVATE)
async def msg_manual_edit_bday(
    message: Message, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    data = await state.get_data()
    chat_id = data["chat_id"]
    manual_id = data["manual_id"]
    if not await _verify_admin_message(message, bot, chat_id, state):
        return
    if not message.text:
        await message.answer("Введіть дату текстом.")
        return
    try:
        parsed = parse_birth_date(message.text)
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}")
        return

    record = await repo.update_manual_birthday(
        manual_id,
        birth_day=parsed.day,
        birth_month=parsed.month,
        birth_year=parsed.year,
    )
    await state.clear()
    if not record:
        await message.answer("Запис не знайдено.", reply_markup=build_main_menu_keyboard())
        return
    await message.answer(
        "✅ Дату оновлено!\n\n" + format_manual_entry_text(record),
        reply_markup=build_manual_detail_keyboard(record),
    )


@router.callback_query(ManualCb.filter(F.action == "edit_user"))
async def cb_manual_edit_user(
    callback: CallbackQuery,
    callback_data: ManualCb,
    bot: Bot,
    state: FSMContext,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    await state.set_state(ManualBirthdayForm.edit_username)
    await state.update_data(
        chat_id=callback_data.chat_id, manual_id=callback_data.manual_id
    )
    await safe_edit_text(
        callback,
        "🔗 Введіть новий <b>@username</b> (наприклад, <code>@olena_k</code>):",
        build_cancel_keyboard(
            ManualCb(
                action="view",
                chat_id=callback_data.chat_id,
                manual_id=callback_data.manual_id,
            )
        ),
    )
    await callback.answer()


@router.message(ManualBirthdayForm.edit_username, F.chat.type == ChatType.PRIVATE)
async def msg_manual_edit_user(
    message: Message, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    data = await state.get_data()
    chat_id = data["chat_id"]
    manual_id = data["manual_id"]
    if not await _verify_admin_message(message, bot, chat_id, state):
        return
    if not message.text:
        await message.answer("Введіть @username текстом.")
        return

    try:
        username = _parse_username_input(message.text)
    except ValueError as exc:
        await message.answer(f"⚠️ {exc}")
        return

    dup_reason = await repo.find_duplicate_username_in_chat(
        chat_id, username, exclude_manual_id=manual_id
    )
    if dup_reason:
        await message.answer(
            f"⚠️ Неможливо зберегти <code>@{esc(username)}</code>: {esc(dup_reason)}."
        )
        return

    record = await repo.update_manual_birthday(manual_id, username=username)
    await state.clear()
    if not record:
        await message.answer("Запис не знайдено.", reply_markup=build_main_menu_keyboard())
        return
    await message.answer(
        "✅ Username оновлено!\n\n" + format_manual_entry_text(record),
        reply_markup=build_manual_detail_keyboard(record),
    )


@router.callback_query(ManualCb.filter(F.action == "clear_user"))
async def cb_manual_clear_user(
    callback: CallbackQuery,
    callback_data: ManualCb,
    bot: Bot,
    repo: Repository,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    record = await repo.update_manual_birthday(callback_data.manual_id, username=None)
    if not record:
        await callback.answer("Запис не знайдено.", show_alert=True)
        return
    await safe_edit_text(
        callback,
        format_manual_entry_text(record),
        build_manual_detail_keyboard(record),
    )
    await callback.answer("Username прибрано")


@router.callback_query(ManualCb.filter(F.action == "edit_wish"))
async def cb_manual_edit_wish(
    callback: CallbackQuery,
    callback_data: ManualCb,
    bot: Bot,
    state: FSMContext,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    await state.set_state(ManualBirthdayForm.edit_wishlist)
    await state.update_data(
        chat_id=callback_data.chat_id, manual_id=callback_data.manual_id
    )
    await safe_edit_text(
        callback,
        "🎁 Введіть новий текст вішліста / нотатки:",
        build_cancel_keyboard(
            ManualCb(
                action="view",
                chat_id=callback_data.chat_id,
                manual_id=callback_data.manual_id,
            )
        ),
    )
    await callback.answer()


@router.message(ManualBirthdayForm.edit_wishlist, F.chat.type == ChatType.PRIVATE)
async def msg_manual_edit_wish(
    message: Message, bot: Bot, repo: Repository, state: FSMContext
) -> None:
    data = await state.get_data()
    chat_id = data["chat_id"]
    manual_id = data["manual_id"]
    if not await _verify_admin_message(message, bot, chat_id, state):
        return
    if not message.text:
        await message.answer("Надішліть текст вішліста / нотатки.")
        return
    wishlist = message.text.strip()
    if len(wishlist) > MAX_WISHLIST_LEN:
        await message.answer(
            f"⚠️ Текст занадто довгий (максимум {MAX_WISHLIST_LEN} символів)."
        )
        return

    record = await repo.update_manual_birthday(manual_id, wishlist=wishlist)
    await state.clear()
    if not record:
        await message.answer("Запис не знайдено.", reply_markup=build_main_menu_keyboard())
        return
    await message.answer(
        "✅ Вішліст оновлено!\n\n" + format_manual_entry_text(record),
        reply_markup=build_manual_detail_keyboard(record),
    )


@router.callback_query(ManualCb.filter(F.action == "clear_wish"))
async def cb_manual_clear_wish(
    callback: CallbackQuery,
    callback_data: ManualCb,
    bot: Bot,
    repo: Repository,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    record = await repo.update_manual_birthday(callback_data.manual_id, wishlist=None)
    if not record:
        await callback.answer("Запис не знайдено.", show_alert=True)
        return
    await safe_edit_text(
        callback,
        format_manual_entry_text(record),
        build_manual_detail_keyboard(record),
    )
    await callback.answer("Вішліст очищено")


@router.callback_query(ManualCb.filter(F.action == "del_ask"))
async def cb_manual_delete_ask(
    callback: CallbackQuery,
    callback_data: ManualCb,
    bot: Bot,
    repo: Repository,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    record = await repo.get_manual_birthday(callback_data.manual_id)
    if not record or record.chat_id != callback_data.chat_id:
        await callback.answer("Запис не знайдено.", show_alert=True)
        return
    await safe_edit_text(
        callback,
        f"🗑 Ви дійсно бажаєте видалити ручний запис <b>{esc(record.name)}</b>?",
        build_manual_delete_confirm_keyboard(record.chat_id, record.id),
    )
    await callback.answer()


@router.callback_query(ManualCb.filter(F.action == "del_yes"))
async def cb_manual_delete_confirm(
    callback: CallbackQuery,
    callback_data: ManualCb,
    bot: Bot,
    repo: Repository,
) -> None:
    if not await _verify_admin_callback(callback, bot, callback_data.chat_id):
        return
    deleted = await repo.delete_manual_birthday(callback_data.manual_id)
    manuals = await repo.list_manual_birthdays(callback_data.chat_id)
    chat = await repo.get_chat(callback_data.chat_id)
    title = chat.title if chat else str(callback_data.chat_id)
    await safe_edit_text(
        callback,
        f"✏️ <b>Ручні записи чату «{esc(title)}»</b>\n\n"
        + (
            "Запис видалено. Оберіть запис або додайте новий:"
            if deleted
            else "Запис вже було видалено."
        ),
        build_admin_manuals_keyboard(callback_data.chat_id, manuals),
    )
    await callback.answer("Видалено" if deleted else "Не знайдено")
