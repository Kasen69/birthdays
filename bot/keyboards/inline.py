from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.db.repository import (
    ALLOWED_REMINDER_DAYS,
    ChatMemberView,
    ChatRecord,
    ManualBirthdayRecord,
    UserRecord,
)
from bot.keyboards.callbacks import (
    AdminCb,
    AdminDayCb,
    AdminHourCb,
    ManualCb,
    MenuCb,
    ProfileCb,
    UserChatCb,
)
from bot.services.dates import format_birth_date_numeric

DAY_BUTTON_LABELS = {
    7: "За 7 днів",
    3: "За 3 дні",
    1: "За 1 день",
    0: "У день ДН (0)",
}


def build_greeting_keyboard(
    username: str | None,
    user_id: int | None,
) -> InlineKeyboardMarkup | None:
    """Builds the Day 0 '💌 Написати привітання' button if username or user_id is available."""
    if username:
        url = f"https://t.me/{username}"
    elif user_id is not None:
        url = f"tg://user?id={user_id}"
    else:
        return None

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💌 Написати привітання", url=url)]
        ]
    )


def build_dm_deeplink_keyboard(
    button_text: str,
    bot_username: str,
    payload: str,
) -> InlineKeyboardMarkup:
    deep_link = f"https://t.me/{bot_username}?start={payload}"
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=button_text, url=deep_link)]]
    )


def build_group_setup_keyboard(bot_username: str, chat_id: int) -> InlineKeyboardMarkup:
    return build_dm_deeplink_keyboard(
        "🎂 Вказати свій ДН / Увімкнути нагадування",
        bot_username,
        f"join_{chat_id}",
    )


def build_main_menu_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="👤 Мій профіль", callback_data=MenuCb(action="profile"))
    builder.button(text="🎂 Найближчі ДН", callback_data=MenuCb(action="birthdays"))
    builder.button(text="🔔 Мої чати та сповіщення", callback_data=MenuCb(action="chats"))
    builder.button(text="⚙️ Адмін-панель", callback_data=MenuCb(action="admin"))
    builder.adjust(2, 1, 1)
    return builder.as_markup()


def build_onboarding_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="🎂 Вказати свій ДН",
        callback_data=ProfileCb(action="wizard_start"),
    )
    builder.button(
        text="⏭ Пропустити (головне меню)",
        callback_data=MenuCb(action="home"),
    )
    builder.adjust(1)
    return builder.as_markup()


def build_profile_keyboard(user: UserRecord) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✏️ Змінити ім'я", callback_data=ProfileCb(action="edit_name"))
    builder.button(
        text="📅 Вказати / змінити ДН" if user.has_birthday else "📅 Вказати ДН",
        callback_data=ProfileCb(action="edit_bday"),
    )
    builder.button(
        text="🎁 Змінити вішліст" if user.wishlist else "🎁 Додати вішліст",
        callback_data=ProfileCb(action="edit_wish"),
    )
    if user.wishlist:
        builder.button(
            text="🗑 Очистити вішліст",
            callback_data=ProfileCb(action="clear_wish"),
        )
    if user.has_birthday:
        builder.button(
            text="🗑 Прибрати дату ДН",
            callback_data=ProfileCb(action="clear_bday"),
        )
    builder.button(text="⬅️ Головне меню", callback_data=MenuCb(action="home"))
    builder.adjust(1)
    return builder.as_markup()


def build_user_chats_keyboard(chats: list[ChatMemberView]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for chat in chats:
        icon = "🔔" if chat.notifications_enabled else "🔕"
        status = "Увімк." if chat.notifications_enabled else "Вимк."
        label = f"{icon} {chat.title[:32]} ({status})"
        builder.button(
            text=label,
            callback_data=UserChatCb(action="toggle", chat_id=chat.chat_id),
        )
    builder.button(text="⬅️ Головне меню", callback_data=MenuCb(action="home"))
    builder.adjust(1)
    return builder.as_markup()


def build_birthdays_filter_keyboard(
    chats: list[ChatMemberView],
    selected_chat_id: int | None,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if len(chats) > 1:
        all_prefix = "✅ " if selected_chat_id is None else ""
        builder.button(
            text=f"{all_prefix}Усі чати",
            callback_data=MenuCb(action="birthdays"),
        )
        for chat in chats:
            prefix = "✅ " if selected_chat_id == chat.chat_id else ""
            builder.button(
                text=f"{prefix}{chat.title[:30]}",
                callback_data=UserChatCb(action="bday_list", chat_id=chat.chat_id),
            )
    builder.button(text="⬅️ Головне меню", callback_data=MenuCb(action="home"))
    builder.adjust(1)
    return builder.as_markup()


def build_admin_chats_keyboard(chats: list[ChatRecord]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for chat in chats:
        builder.button(
            text=f"💬 {chat.title[:40]}",
            callback_data=AdminCb(action="open", chat_id=chat.chat_id),
        )
    builder.button(text="📊 Статистика бота", callback_data=MenuCb(action="stats"))
    builder.button(text="⬅️ Головне меню", callback_data=MenuCb(action="home"))
    builder.adjust(1)
    return builder.as_markup()


def build_admin_stats_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Оновити", callback_data=MenuCb(action="stats"))
    builder.button(text="⚙️ Адмін-панель", callback_data=MenuCb(action="admin"))
    builder.button(text="⬅️ Головне меню", callback_data=MenuCb(action="home"))
    builder.adjust(1)
    return builder.as_markup()


def build_admin_chat_menu_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="📋 Список усіх ДН чату",
        callback_data=AdminCb(action="list", chat_id=chat_id),
    )
    builder.button(
        text="✏️ Ручні записи",
        callback_data=AdminCb(action="manuals", chat_id=chat_id),
    )
    builder.button(
        text="🔔 Інтервали та час розсилки",
        callback_data=AdminCb(action="settings", chat_id=chat_id),
    )
    builder.button(text="⬅️ До списку чатів", callback_data=MenuCb(action="admin"))
    builder.adjust(1)
    return builder.as_markup()


def build_admin_settings_keyboard(chat: ChatRecord) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    enabled = set(chat.reminder_days_list)
    for day in ALLOWED_REMINDER_DAYS:
        mark = "✅" if day in enabled else "❌"
        builder.button(
            text=f"{mark} {DAY_BUTTON_LABELS[day]}",
            callback_data=AdminDayCb(chat_id=chat.chat_id, day=day),
        )
    builder.button(
        text=f"⏰ Змінити годину розсилки ({chat.reminder_hour:02d}:00)",
        callback_data=AdminCb(action="hours", chat_id=chat.chat_id),
    )
    builder.button(
        text="⬅️ Назад до чату",
        callback_data=AdminCb(action="open", chat_id=chat.chat_id),
    )
    builder.adjust(2, 2, 1, 1)
    return builder.as_markup()


def build_admin_hours_keyboard(chat: ChatRecord) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for hour in range(24):
        prefix = "✅ " if hour == chat.reminder_hour else ""
        builder.button(
            text=f"{prefix}{hour:02d}:00",
            callback_data=AdminHourCb(chat_id=chat.chat_id, hour=hour),
        )
    builder.button(
        text="⬅️ Назад до налаштувань",
        callback_data=AdminCb(action="settings", chat_id=chat.chat_id),
    )
    builder.adjust(4, 4, 4, 4, 4, 4, 1)
    return builder.as_markup()


def build_admin_manuals_keyboard(
    chat_id: int,
    manuals: list[ManualBirthdayRecord],
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="➕ Додати ручний запис",
        callback_data=AdminCb(action="add_manual", chat_id=chat_id),
    )
    for record in manuals:
        date_str = format_birth_date_numeric(record.birth_day, record.birth_month)
        user_suffix = f" (@{record.username})" if record.username else ""
        label = f"🎂 {record.name[:22]} — {date_str}{user_suffix}"
        builder.button(
            text=label[:60],
            callback_data=ManualCb(
                action="view", chat_id=chat_id, manual_id=record.id
            ),
        )
    builder.button(
        text="⬅️ Назад до чату",
        callback_data=AdminCb(action="open", chat_id=chat_id),
    )
    builder.adjust(1)
    return builder.as_markup()


def build_manual_detail_keyboard(record: ManualBirthdayRecord) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="✏️ Змінити ім'я",
        callback_data=ManualCb(
            action="edit_name", chat_id=record.chat_id, manual_id=record.id
        ),
    )
    builder.button(
        text="📅 Змінити дату",
        callback_data=ManualCb(
            action="edit_bday", chat_id=record.chat_id, manual_id=record.id
        ),
    )
    builder.button(
        text="🔗 Змінити @username",
        callback_data=ManualCb(
            action="edit_user", chat_id=record.chat_id, manual_id=record.id
        ),
    )
    if record.username:
        builder.button(
            text="🧹 Прибрати @username",
            callback_data=ManualCb(
                action="clear_user", chat_id=record.chat_id, manual_id=record.id
            ),
        )
    builder.button(
        text="🎁 Змінити вішліст / нотатку",
        callback_data=ManualCb(
            action="edit_wish", chat_id=record.chat_id, manual_id=record.id
        ),
    )
    if record.wishlist:
        builder.button(
            text="🧹 Очистити вішліст",
            callback_data=ManualCb(
                action="clear_wish", chat_id=record.chat_id, manual_id=record.id
            ),
        )
    builder.button(
        text="🗑 Видалити запис",
        callback_data=ManualCb(
            action="del_ask", chat_id=record.chat_id, manual_id=record.id
        ),
    )
    builder.button(
        text="⬅️ До ручних записів",
        callback_data=AdminCb(action="manuals", chat_id=record.chat_id),
    )
    builder.adjust(1)
    return builder.as_markup()


def build_manual_delete_confirm_keyboard(
    chat_id: int, manual_id: int
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="✅ Так, видалити",
        callback_data=ManualCb(action="del_yes", chat_id=chat_id, manual_id=manual_id),
    )
    builder.button(
        text="❌ Скасувати",
        callback_data=ManualCb(action="view", chat_id=chat_id, manual_id=manual_id),
    )
    builder.adjust(2)
    return builder.as_markup()


def build_cancel_keyboard(
    back_cb: object | None = None,
) -> InlineKeyboardMarkup:
    cb_data = back_cb if back_cb is not None else MenuCb(action="cancel")
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Скасувати", callback_data=cb_data)
    return builder.as_markup()


def build_skip_cancel_keyboard(
    skip_cb: object,
    cancel_cb: object | None = None,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="⏭ Пропустити", callback_data=skip_cb)
    builder.button(
        text="❌ Скасувати",
        callback_data=cancel_cb if cancel_cb is not None else MenuCb(action="cancel"),
    )
    builder.adjust(1)
    return builder.as_markup()
