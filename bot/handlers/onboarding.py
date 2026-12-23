from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from bot.db.repository import ManualBirthdayRecord, Repository
from bot.keyboards.callbacks import MenuCb, ProfileCb, UserChatCb
from bot.keyboards.inline import (
    build_admin_chat_menu_keyboard,
    build_cancel_keyboard,
    build_main_menu_keyboard,
    build_onboarding_keyboard,
    build_profile_keyboard,
    build_skip_cancel_keyboard,
    build_user_chats_keyboard,
)
from bot.services.dates import format_birth_date_uk, parse_birth_date, today_in_tz
from bot.services.formatting import esc, format_profile_text
from bot.services.permissions import check_user_in_chat, is_chat_admin
from bot.states.forms import ProfileForm

logger = logging.getLogger(__name__)

router = Router(name="onboarding")

MAX_NAME_LEN = 100
MAX_WISHLIST_LEN = 1000

MAIN_MENU_TEXT = (
    "🎂 <b>Бот нагадувань про дні народження</b>\n\n"
    "Оберіть потрібний розділ нижче:"
)


async def safe_edit_text(
    callback: CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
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


def _format_merge_notice(merged: list[ManualBirthdayRecord]) -> str:
    if not merged:
        return ""
    first = merged[0]
    date_str = format_birth_date_uk(first.birth_day, first.birth_month, first.birth_year)
    return (
        "\n\n✨ <b>Знайдено та об'єднано ваш запис із чату!</b>\n"
        f"Ми автоматично підтягнули дату народження ({date_str}) "
        "до вашого профілю без дублювання. Ви можете переглянути або змінити її у розділі «👤 Мій профіль»."
    )


async def _ensure_user_and_merge(
    message_or_cb: Message | CallbackQuery,
    repo: Repository,
) -> list[ManualBirthdayRecord]:
    from_user = message_or_cb.from_user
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


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start(
    message: Message,
    command: CommandObject,
    bot: Bot,
    repo: Repository,
    state: FSMContext,
) -> None:
    await state.clear()
    if not message.from_user:
        return

    merged = await _ensure_user_and_merge(message, repo)
    user = await repo.get_user(message.from_user.id)
    assert user is not None

    payload = (command.args or "").strip()
    merge_notice = _format_merge_notice(merged)

    if payload.startswith("join_"):
        raw_chat_id = payload[len("join_") :].strip()
        try:
            chat_id = int(raw_chat_id)
        except ValueError:
            await message.answer(
                "⚠️ Некоректне посилання для приєднання до чату.\n\n" + MAIN_MENU_TEXT,
                reply_markup=build_main_menu_keyboard(),
            )
            return

        chat = await repo.get_chat(chat_id)
        if not chat or not chat.is_active:
            await message.answer(
                "⚠️ Цей чат не знайдено або бот у ньому не активний. "
                "Попросіть адміністратора викликати <code>/setup</code> у групі.",
                reply_markup=build_main_menu_keyboard(),
            )
            return

        in_chat = await check_user_in_chat(bot, chat_id, message.from_user.id)
        if in_chat is False:
            await message.answer(
                f"⛔ Ви не є учасником чату <b>«{esc(chat.title)}»</b>. "
                "Спочатку приєднайтесь до групи, а потім натисніть кнопку ще раз.",
                reply_markup=build_main_menu_keyboard(),
            )
            return

        await repo.add_chat_member(chat_id, message.from_user.id, enable_notifications=True)

        if not user.has_birthday:
            text = (
                f"✅ Ви підключили нагадування для чату <b>«{esc(chat.title)}»</b>!\n\n"
                "Тепер ви отримуватимете особисті нагадування про дні народження учасників цього чату.\n\n"
                "Бажаєте зараз вказати свій день народження та вішліст (1 раз на всі чати)?"
                f"{merge_notice}"
            )
            await message.answer(text, reply_markup=build_onboarding_keyboard())
        else:
            text = (
                f"✅ Ви підключили нагадування для чату <b>«{esc(chat.title)}»</b>!\n\n"
                "Ваш профіль вже заповнено — учасники чату автоматично отримуватимуть "
                f"нагадування про ваш ДН.{merge_notice}"
            )
            await message.answer(text, reply_markup=build_main_menu_keyboard())
        return

    if payload == "profile" or payload.startswith("profile_"):
        if payload.startswith("profile_"):
            raw_chat_id = payload[len("profile_") :].strip()
            try:
                chat_id = int(raw_chat_id)
            except ValueError:
                chat_id = None
            if chat_id is not None:
                chat = await repo.get_chat(chat_id)
                if chat and chat.is_active:
                    in_chat = await check_user_in_chat(bot, chat_id, message.from_user.id)
                    if in_chat is not False:
                        await repo.add_chat_member(
                            chat_id, message.from_user.id, enable_notifications=True
                        )
        user = await repo.get_user(message.from_user.id)
        assert user is not None
        await message.answer(
            format_profile_text(user, today_in_tz()) + merge_notice,
            reply_markup=build_profile_keyboard(user),
        )
        return

    if payload.startswith("admin_"):
        raw_chat_id = payload[len("admin_") :].strip()
        try:
            chat_id = int(raw_chat_id)
        except ValueError:
            await message.answer(MAIN_MENU_TEXT, reply_markup=build_main_menu_keyboard())
            return

        if not await is_chat_admin(bot, chat_id, message.from_user.id):
            await message.answer(
                "⛔ Доступ дозволено лише адміністраторам цього чату.",
                reply_markup=build_main_menu_keyboard(),
            )
            return

        chat = await repo.get_chat(chat_id)
        if not chat:
            await message.answer(
                "⚠️ Чат не знайдено. Викличте <code>/setup</code> у групі.",
                reply_markup=build_main_menu_keyboard(),
            )
            return

        await message.answer(
            f"⚙️ <b>Керування чатом «{esc(chat.title)}»</b>\n\nОберіть дію:{merge_notice}",
            reply_markup=build_admin_chat_menu_keyboard(chat.chat_id),
        )
        return

    if payload == "menu":
        await message.answer(
            MAIN_MENU_TEXT + merge_notice,
            reply_markup=build_main_menu_keyboard(),
        )
        return

    welcome = (
        f"Привіт, <b>{esc(user.display_name)}</b>! 👋\n\n"
        "Я допомагаю не забувати про дні народження друзів і колег — надсилаю нагадування "
        "<b>лише в особисті повідомлення</b> без спаму в групових чатах.\n\n"
        "• Додайте мене в групу та викличте <code>/setup</code> (від імені адміністратора).\n"
        "• Заповніть свій профіль один раз — він працюватиме для всіх спільних чатів."
        f"{merge_notice}"
    )
    await message.answer(welcome, reply_markup=build_main_menu_keyboard())


@router.message(Command("menu"), F.chat.type == ChatType.PRIVATE)
async def cmd_menu(message: Message, repo: Repository, state: FSMContext) -> None:
    await state.clear()
    await _ensure_user_and_merge(message, repo)
    await message.answer(MAIN_MENU_TEXT, reply_markup=build_main_menu_keyboard())


@router.message(Command("cancel"), F.chat.type == ChatType.PRIVATE)
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Дію скасовано.", reply_markup=build_main_menu_keyboard())


@router.message(Command("help"), F.chat.type == ChatType.PRIVATE)
async def cmd_help(message: Message) -> None:
    text = (
        "ℹ️ <b>Як користуватися ботом</b>\n\n"
        "1️⃣ <b>У групі:</b> адміністратор додає бота в групу та викликає <code>/setup</code>.\n"
        "2️⃣ <b>Онбординг:</b> учасники натискають кнопку під повідомленням у групі та "
        "приєднуються в ЛС.\n"
        "3️⃣ <b>Єдиний профіль:</b> ви вказуєте ім'я, дату народження (<code>ДД.ММ</code> або "
        "<code>ДД.ММ.РРРР</code>) та опційний вішліст один раз для всіх чатів.\n"
        "4️⃣ <b>Нагадування:</b> бот пише лише в ЛС (за замовчуванням за 7, 3, 1 день та у день ДН "
        "о 09:00 Europe/Kyiv). Вішліст підтягується за 7 і 3 дні, а в день ДН з'являється кнопка "
        "«💌 Написати привітання».\n"
        "5️⃣ <b>Адмін-панель:</b> адміністратори можуть додавати ручні записи, бачити повний список "
        "ДН, вмикати/вимикати інтервали (7/3/1/0) та змінювати годину розсилки."
    )
    await message.answer(text, reply_markup=build_main_menu_keyboard())


@router.message(Command("profile"), F.chat.type == ChatType.PRIVATE)
async def cmd_profile(message: Message, repo: Repository, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await _ensure_user_and_merge(message, repo)
    user = await repo.get_user(message.from_user.id)
    assert user is not None
    await message.answer(
        format_profile_text(user, today_in_tz()),
        reply_markup=build_profile_keyboard(user),
    )


# ------------------------------------------------------------------
# Main Menu Callbacks
# ------------------------------------------------------------------


@router.callback_query(MenuCb.filter(F.action == "home"))
async def cb_home(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await safe_edit_text(callback, MAIN_MENU_TEXT, build_main_menu_keyboard())
    await callback.answer()


@router.callback_query(MenuCb.filter(F.action == "cancel"))
async def cb_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await safe_edit_text(callback, MAIN_MENU_TEXT, build_main_menu_keyboard())
    await callback.answer("Скасовано")


@router.callback_query(MenuCb.filter(F.action == "profile"))
async def cb_profile(
    callback: CallbackQuery, repo: Repository, state: FSMContext
) -> None:
    await state.clear()
    if not callback.from_user:
        return
    await _ensure_user_and_merge(callback, repo)
    user = await repo.get_user(callback.from_user.id)
    assert user is not None
    await safe_edit_text(
        callback,
        format_profile_text(user, today_in_tz()),
        build_profile_keyboard(user),
    )
    await callback.answer()


@router.callback_query(MenuCb.filter(F.action == "chats"))
async def cb_user_chats(
    callback: CallbackQuery, repo: Repository, state: FSMContext
) -> None:
    await state.clear()
    if not callback.from_user:
        return
    await _ensure_user_and_merge(callback, repo)
    chats = await repo.get_user_chats(callback.from_user.id)
    if not chats:
        text = (
            "🔔 <b>Мої чати та сповіщення</b>\n\n"
            "Ви ще не приєднані до жодного чату.\n"
            "Натисніть кнопку під повідомленням <code>/setup</code> у вашій групі."
        )
    else:
        text = (
            "🔔 <b>Мої чати та сповіщення</b>\n\n"
            "Натисніть на чат, щоб увімкнути або вимкнути нагадування від нього:"
        )
    await safe_edit_text(callback, text, build_user_chats_keyboard(chats))
    await callback.answer()


@router.callback_query(UserChatCb.filter(F.action == "toggle"))
async def cb_toggle_chat_notifications(
    callback: CallbackQuery,
    callback_data: UserChatCb,
    repo: Repository,
) -> None:
    if not callback.from_user:
        return
    new_state = await repo.toggle_member_notifications(
        callback_data.chat_id, callback.from_user.id
    )
    if new_state is None:
        await callback.answer("Ви більше не прив'язані до цього чату.", show_alert=True)
        return

    chats = await repo.get_user_chats(callback.from_user.id)
    text = (
        "🔔 <b>Мої чати та сповіщення</b>\n\n"
        "Натисніть на чат, щоб увімкнути або вимкнути нагадування від нього:"
    )
    await safe_edit_text(callback, text, build_user_chats_keyboard(chats))
    await callback.answer(
        "🔔 Нагадування увімкнено" if new_state else "🔕 Нагадування вимкнено"
    )


# ------------------------------------------------------------------
# Profile Editing & Onboarding Wizard
# ------------------------------------------------------------------


@router.callback_query(ProfileCb.filter(F.action == "wizard_start"))
async def cb_wizard_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ProfileForm.wizard_birthday)
    await safe_edit_text(
        callback,
        "🎂 <b>Вкажіть вашу дату народження</b>\n\n"
        "Підтримуються формати <code>ДД.ММ</code> або <code>ДД.ММ.РРРР</code> "
        "(рік за бажанням — якщо вказати, бот автоматично рахуватиме вік).\n\n"
        "Наприклад: <code>14.08</code> або <code>14.08.1996</code>",
        build_cancel_keyboard(MenuCb(action="home")),
    )
    await callback.answer()


@router.message(ProfileForm.wizard_birthday, F.chat.type == ChatType.PRIVATE)
async def msg_wizard_birthday(
    message: Message, repo: Repository, state: FSMContext
) -> None:
    if not message.from_user or not message.text:
        await message.answer("Надішліть дату текстом, наприклад <code>14.08.1996</code>.")
        return

    try:
        parsed = parse_birth_date(message.text)
    except ValueError as exc:
        await message.answer(
            f"⚠️ {exc}",
            reply_markup=build_cancel_keyboard(MenuCb(action="home")),
        )
        return

    await repo.update_user_birthday(
        message.from_user.id, parsed.day, parsed.month, parsed.year
    )
    await state.set_state(ProfileForm.wizard_wishlist)
    await message.answer(
        f"✅ Дату народження збережено: <b>{format_birth_date_uk(parsed.day, parsed.month, parsed.year)}</b>!\n\n"
        "🎁 Бажаєте додати <b>вішліст</b> (ідеї подарунків, текст або посилання)?\n"
        "Він автоматично підтягуватиметься друзям у нагадуваннях за 7 і 3 дні до ДН.",
        reply_markup=build_skip_cancel_keyboard(
            skip_cb=ProfileCb(action="wizard_skip_wish"),
            cancel_cb=MenuCb(action="profile"),
        ),
    )


@router.callback_query(ProfileCb.filter(F.action == "wizard_skip_wish"))
async def cb_wizard_skip_wish(
    callback: CallbackQuery, repo: Repository, state: FSMContext
) -> None:
    await state.clear()
    if not callback.from_user:
        return
    user = await repo.get_user(callback.from_user.id)
    assert user is not None
    await safe_edit_text(
        callback,
        format_profile_text(user, today_in_tz()),
        build_profile_keyboard(user),
    )
    await callback.answer("Профіль збережено!")


@router.message(ProfileForm.wizard_wishlist, F.chat.type == ChatType.PRIVATE)
async def msg_wizard_wishlist(
    message: Message, repo: Repository, state: FSMContext
) -> None:
    if not message.from_user or not message.text:
        await message.answer("Надішліть вішліст текстом або натисніть «Пропустити».")
        return

    wishlist = message.text.strip()
    if len(wishlist) > MAX_WISHLIST_LEN:
        await message.answer(
            f"⚠️ Вішліст занадто довгий (максимум {MAX_WISHLIST_LEN} символів). Скоротіть текст."
        )
        return

    await repo.update_user_wishlist(message.from_user.id, wishlist)
    await state.clear()
    user = await repo.get_user(message.from_user.id)
    assert user is not None
    await message.answer(
        "✅ Профіль та вішліст збережено!\n\n" + format_profile_text(user, today_in_tz()),
        reply_markup=build_profile_keyboard(user),
    )


@router.callback_query(ProfileCb.filter(F.action == "edit_name"))
async def cb_edit_name(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ProfileForm.waiting_name)
    await safe_edit_text(
        callback,
        "✏️ Введіть нове ім'я, яке бачитимуть учасники в нагадуваннях:",
        build_cancel_keyboard(MenuCb(action="profile")),
    )
    await callback.answer()


@router.message(ProfileForm.waiting_name, F.chat.type == ChatType.PRIVATE)
async def msg_edit_name(message: Message, repo: Repository, state: FSMContext) -> None:
    if not message.from_user or not message.text:
        await message.answer("Будь ласка, введіть ім'я текстом.")
        return
    name = message.text.strip()
    if not name or len(name) > MAX_NAME_LEN:
        await message.answer(
            f"⚠️ Ім'я має містити від 1 до {MAX_NAME_LEN} символів."
        )
        return

    await repo.update_user_display_name(message.from_user.id, name)
    await state.clear()
    user = await repo.get_user(message.from_user.id)
    assert user is not None
    await message.answer(
        "✅ Ім'я оновлено!\n\n" + format_profile_text(user, today_in_tz()),
        reply_markup=build_profile_keyboard(user),
    )


@router.callback_query(ProfileCb.filter(F.action == "edit_bday"))
async def cb_edit_bday(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ProfileForm.waiting_birthday)
    await safe_edit_text(
        callback,
        "📅 Введіть дату народження у форматі <code>ДД.ММ</code> або <code>ДД.ММ.РРРР</code> "
        "(наприклад, <code>25.05</code> або <code>25.05.1994</code>):",
        build_cancel_keyboard(MenuCb(action="profile")),
    )
    await callback.answer()


@router.message(ProfileForm.waiting_birthday, F.chat.type == ChatType.PRIVATE)
async def msg_edit_bday(message: Message, repo: Repository, state: FSMContext) -> None:
    if not message.from_user or not message.text:
        await message.answer("Надішліть дату текстом, наприклад <code>25.05.1994</code>.")
        return
    try:
        parsed = parse_birth_date(message.text)
    except ValueError as exc:
        await message.answer(
            f"⚠️ {exc}",
            reply_markup=build_cancel_keyboard(MenuCb(action="profile")),
        )
        return

    await repo.update_user_birthday(
        message.from_user.id, parsed.day, parsed.month, parsed.year
    )
    await state.clear()
    user = await repo.get_user(message.from_user.id)
    assert user is not None
    await message.answer(
        "✅ Дату народження оновлено!\n\n" + format_profile_text(user, today_in_tz()),
        reply_markup=build_profile_keyboard(user),
    )


@router.callback_query(ProfileCb.filter(F.action == "clear_bday"))
async def cb_clear_bday(callback: CallbackQuery, repo: Repository) -> None:
    if not callback.from_user:
        return
    await repo.update_user_birthday(callback.from_user.id, None, None, None)
    user = await repo.get_user(callback.from_user.id)
    assert user is not None
    await safe_edit_text(
        callback,
        format_profile_text(user, today_in_tz()),
        build_profile_keyboard(user),
    )
    await callback.answer("Дату народження прибрано")


@router.callback_query(ProfileCb.filter(F.action == "edit_wish"))
async def cb_edit_wish(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ProfileForm.waiting_wishlist)
    await safe_edit_text(
        callback,
        "🎁 Надішліть текст вашого вішліста (ідеї подарунків, розміри, посилання тощо):",
        build_cancel_keyboard(MenuCb(action="profile")),
    )
    await callback.answer()


@router.message(ProfileForm.waiting_wishlist, F.chat.type == ChatType.PRIVATE)
async def msg_edit_wish(message: Message, repo: Repository, state: FSMContext) -> None:
    if not message.from_user or not message.text:
        await message.answer("Будь ласка, надішліть вішліст текстом.")
        return
    wishlist = message.text.strip()
    if len(wishlist) > MAX_WISHLIST_LEN:
        await message.answer(
            f"⚠️ Вішліст занадто довгий (максимум {MAX_WISHLIST_LEN} символів)."
        )
        return

    await repo.update_user_wishlist(message.from_user.id, wishlist)
    await state.clear()
    user = await repo.get_user(message.from_user.id)
    assert user is not None
    await message.answer(
        "✅ Вішліст оновлено!\n\n" + format_profile_text(user, today_in_tz()),
        reply_markup=build_profile_keyboard(user),
    )


@router.callback_query(ProfileCb.filter(F.action == "clear_wish"))
async def cb_clear_wish(callback: CallbackQuery, repo: Repository) -> None:
    if not callback.from_user:
        return
    await repo.update_user_wishlist(callback.from_user.id, None)
    user = await repo.get_user(callback.from_user.id)
    assert user is not None
    await safe_edit_text(
        callback,
        format_profile_text(user, today_in_tz()),
        build_profile_keyboard(user),
    )
    await callback.answer("Вішліст очищено")
