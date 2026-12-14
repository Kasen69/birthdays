"""Inline keyboard builders for the Telegram bot."""

from __future__ import annotations

from collections.abc import Sequence

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from birthday_bot.bot.callbacks import ActionCallback, BirthdayCallback
from birthday_bot.models import UpcomingBirthday

_MAX_BUTTON_NAME_LEN = 22


def _truncate_label(name: str) -> str:
    if len(name) <= _MAX_BUTTON_NAME_LEN:
        return name
    return f"{name[: _MAX_BUTTON_NAME_LEN - 1]}…"


def cancel_inline_keyboard() -> InlineKeyboardMarkup:
    """Build a single-button keyboard to cancel an active FSM flow."""
    builder = InlineKeyboardBuilder()
    builder.button(
        text="❌ Скасувати",
        callback_data=ActionCallback(action="cancel_fsm").pack(),
    )
    return builder.as_markup()


def birthday_list_keyboard(items: Sequence[UpcomingBirthday]) -> InlineKeyboardMarkup:
    """Build edit/delete action rows for each saved birthday."""
    rows: list[list[InlineKeyboardButton]] = []
    for item in items:
        birthday = item.birthday
        label = _truncate_label(birthday.name)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"✏️ {label}",
                    callback_data=BirthdayCallback(
                        action="edit",
                        record_id=birthday.id,
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text="🗑 Видалити",
                    callback_data=BirthdayCallback(
                        action="ask_delete",
                        record_id=birthday.id,
                    ).pack(),
                ),
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def delete_confirmation_keyboard(record_id: int) -> InlineKeyboardMarkup:
    """Build confirmation buttons for deleting a birthday record."""
    builder = InlineKeyboardBuilder()
    builder.button(
        text="✅ Так, видалити",
        callback_data=BirthdayCallback(action="confirm_delete", record_id=record_id).pack(),
    )
    builder.button(
        text="↩️ Скасувати",
        callback_data=BirthdayCallback(action="cancel_delete", record_id=record_id).pack(),
    )
    builder.adjust(2)
    return builder.as_markup()
