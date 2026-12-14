"""Handlers for adding, listing, editing, and deleting birthdays."""

from __future__ import annotations

from contextlib import suppress
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from birthday_bot.bot.callbacks import BirthdayCallback
from birthday_bot.bot.keyboards import (
    birthday_list_keyboard,
    cancel_inline_keyboard,
    delete_confirmation_keyboard,
)
from birthday_bot.bot.states import AddBirthdayState, EditBirthdayState
from birthday_bot.bot.texts import (
    EMPTY_BIRTHDAYS_TEXT,
    format_birthday_list,
    format_birthday_saved,
    format_birthday_updated,
    format_delete_confirmation,
)
from birthday_bot.services.birthday_service import BirthdayService
from birthday_bot.validators import ValidationError, validate_birth_date, validate_name

router = Router(name="birthdays")


async def _render_birthday_list_message(
    message: Message,
    manager_id: int,
    birthday_service: BirthdayService,
    *,
    edit: bool,
) -> None:
    """Send or update the birthday list message with inline controls."""
    items = await birthday_service.list_upcoming(manager_id)
    if not items:
        if edit:
            with suppress(TelegramBadRequest):
                await message.edit_text(EMPTY_BIRTHDAYS_TEXT)
        else:
            await message.answer(EMPTY_BIRTHDAYS_TEXT)
        return

    text = format_birthday_list(items)
    keyboard = birthday_list_keyboard(items)
    if edit:
        with suppress(TelegramBadRequest):
            await message.edit_text(text, reply_markup=keyboard)
    else:
        await message.answer(text, reply_markup=keyboard)


@router.message(Command("add_bd"))
async def cmd_add_birthday(message: Message, state: FSMContext) -> None:
    """Start the FSM flow for adding a new birthday."""
    await state.clear()
    await state.set_state(AddBirthdayState.waiting_for_name)
    await message.answer(
        "Введіть <b>ім'я</b> іменинника (наприклад: <i>Олександр</i>):",
        reply_markup=cancel_inline_keyboard(),
    )


@router.message(AddBirthdayState.waiting_for_name)
async def process_birthday_name(message: Message, state: FSMContext) -> None:
    """Validate and store the birthday person's name, then ask for the date."""
    if not message.text:
        await message.answer(
            "❌ Будь ласка, надішліть <b>ім'я текстом</b>:",
            reply_markup=cancel_inline_keyboard(),
        )
        return

    try:
        name = validate_name(message.text)
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}\nСпробуйте ще раз:",
            reply_markup=cancel_inline_keyboard(),
        )
        return

    await state.update_data(name=name)
    await state.set_state(AddBirthdayState.waiting_for_date)
    await message.answer(
        "Тепер введіть дату народження у форматі <b>ДД.ММ</b> (наприклад: <i>10.11</i>):",
        reply_markup=cancel_inline_keyboard(),
    )


@router.message(AddBirthdayState.waiting_for_date)
async def process_birthday_date(
    message: Message,
    state: FSMContext,
    birthday_service: BirthdayService,
) -> None:
    """Validate the birth date and persist the new birthday record."""
    if message.from_user is None:
        return

    if not message.text:
        await message.answer(
            "❌ Будь ласка, надішліть дату текстом у форматі <b>ДД.ММ</b> (наприклад, 10.11):",
            reply_markup=cancel_inline_keyboard(),
        )
        return

    try:
        birth_date = validate_birth_date(message.text)
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}",
            reply_markup=cancel_inline_keyboard(),
        )
        return

    data = await state.get_data()
    name = str(data.get("name", ""))
    birthday = await birthday_service.add_birthday(
        manager_id=message.from_user.id,
        raw_name=name,
        raw_date=birth_date,
    )
    await state.clear()
    await message.answer(format_birthday_saved(birthday))


@router.message(Command("birthdays"))
async def cmd_list_birthdays(
    message: Message,
    birthday_service: BirthdayService,
) -> None:
    """Display the user's birthdays sorted by upcoming date."""
    if message.from_user is None:
        return
    await _render_birthday_list_message(
        message=message,
        manager_id=message.from_user.id,
        birthday_service=birthday_service,
        edit=False,
    )


@router.callback_query(BirthdayCallback.filter(F.action == "ask_delete"))
async def cb_ask_delete(
    callback: CallbackQuery,
    callback_data: BirthdayCallback,
    birthday_service: BirthdayService,
) -> None:
    """Show inline confirmation before deleting a birthday record."""
    record = await birthday_service.get_birthday(
        record_id=callback_data.record_id,
        manager_id=callback.from_user.id,
    )
    if record is None:
        await callback.answer("Запис уже не існує.", show_alert=True)
        if isinstance(callback.message, Message):
            await _render_birthday_list_message(
                message=callback.message,
                manager_id=callback.from_user.id,
                birthday_service=birthday_service,
                edit=True,
            )
        return

    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramBadRequest):
            await callback.message.edit_text(
                format_delete_confirmation(record),
                reply_markup=delete_confirmation_keyboard(record.id),
            )


@router.callback_query(BirthdayCallback.filter(F.action == "cancel_delete"))
async def cb_cancel_delete(
    callback: CallbackQuery,
    birthday_service: BirthdayService,
) -> None:
    """Return to the birthday list when deletion is cancelled."""
    await callback.answer("Видалення скасовано")
    if isinstance(callback.message, Message):
        await _render_birthday_list_message(
            message=callback.message,
            manager_id=callback.from_user.id,
            birthday_service=birthday_service,
            edit=True,
        )


@router.callback_query(BirthdayCallback.filter(F.action == "confirm_delete"))
async def cb_confirm_delete(
    callback: CallbackQuery,
    callback_data: BirthdayCallback,
    birthday_service: BirthdayService,
) -> None:
    """Delete the confirmed birthday record and refresh the list in place."""
    deleted = await birthday_service.delete_birthday(
        record_id=callback_data.record_id,
        manager_id=callback.from_user.id,
    )
    if deleted:
        await callback.answer("✅ Запис успішно видалено!")
    else:
        await callback.answer("Запис уже було видалено.", show_alert=True)

    if isinstance(callback.message, Message):
        await _render_birthday_list_message(
            message=callback.message,
            manager_id=callback.from_user.id,
            birthday_service=birthday_service,
            edit=True,
        )


@router.callback_query(BirthdayCallback.filter(F.action == "edit"))
async def cb_start_edit(
    callback: CallbackQuery,
    callback_data: BirthdayCallback,
    state: FSMContext,
    birthday_service: BirthdayService,
) -> None:
    """Begin editing an existing birthday record."""
    record = await birthday_service.get_birthday(
        record_id=callback_data.record_id,
        manager_id=callback.from_user.id,
    )
    if record is None:
        await callback.answer("Запис не знайдено.", show_alert=True)
        return

    await state.clear()
    await state.update_data(edit_record_id=record.id)
    await state.set_state(EditBirthdayState.waiting_for_new_name)
    await callback.answer()

    if isinstance(callback.message, Message):
        safe_name = escape(record.name)
        await callback.message.answer(
            f"✏️ Редагування запису <b>{safe_name}</b> ({record.birth_date}).\n"
            "Введіть <b>нове ім'я</b>:",
            reply_markup=cancel_inline_keyboard(),
        )


@router.message(EditBirthdayState.waiting_for_new_name)
async def process_new_name(message: Message, state: FSMContext) -> None:
    """Validate the updated name and prompt for the new date."""
    if not message.text:
        await message.answer(
            "❌ Будь ласка, надішліть <b>нове ім'я текстом</b>:",
            reply_markup=cancel_inline_keyboard(),
        )
        return

    try:
        new_name = validate_name(message.text)
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}\nСпробуйте ще раз:",
            reply_markup=cancel_inline_keyboard(),
        )
        return

    await state.update_data(new_name=new_name)
    await state.set_state(EditBirthdayState.waiting_for_new_date)
    await message.answer(
        "Тепер введіть <b>нову дату</b> народження у форматі <b>ДД.ММ</b> "
        "(наприклад: <i>15.06</i>):",
        reply_markup=cancel_inline_keyboard(),
    )


@router.message(EditBirthdayState.waiting_for_new_date)
async def process_new_date(
    message: Message,
    state: FSMContext,
    birthday_service: BirthdayService,
) -> None:
    """Validate the updated date and persist changes."""
    if message.from_user is None:
        return

    if not message.text:
        await message.answer(
            "❌ Будь ласка, надішліть дату текстом у форматі <b>ДД.ММ</b> (наприклад, 15.06):",
            reply_markup=cancel_inline_keyboard(),
        )
        return

    try:
        birth_date = validate_birth_date(message.text)
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}",
            reply_markup=cancel_inline_keyboard(),
        )
        return

    data = await state.get_data()
    record_id = data.get("edit_record_id")
    new_name = str(data.get("new_name", ""))
    await state.clear()

    if not isinstance(record_id, int):
        await message.answer("❌ Не вдалося визначити запис для редагування. Спробуйте ще раз.")
        return

    updated = await birthday_service.update_birthday(
        record_id=record_id,
        manager_id=message.from_user.id,
        raw_name=new_name,
        raw_date=birth_date,
    )
    if updated is None:
        await message.answer("❌ Запис не знайдено або його вже було видалено.")
        return

    await message.answer(format_birthday_updated(updated))
