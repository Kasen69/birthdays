"""Common command handlers (/start, /help, /id, /cancel)."""

from __future__ import annotations

from contextlib import suppress

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from birthday_bot.bot.callbacks import ActionCallback
from birthday_bot.bot.texts import START_TEXT

router = Router(name="common")


@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    """Display welcome message and reset any active FSM state."""
    await state.clear()
    await message.answer(START_TEXT)


@router.message(Command("id"))
async def cmd_get_my_id(message: Message) -> None:
    """Show the user's Telegram numeric ID."""
    if message.from_user is None:
        return
    await message.answer(f"🆔 Ваш Telegram ID: <code>{message.from_user.id}</code>")


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    """Cancel the current multi-step action if one is active."""
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("ℹ️ Немає активної дії для скасування.")
        return

    await state.clear()
    await message.answer("❌ Дію скасовано.")


@router.callback_query(ActionCallback.filter(F.action == "cancel_fsm"))
async def cb_cancel_fsm(callback: CallbackQuery, state: FSMContext) -> None:
    """Cancel an active FSM flow via inline button."""
    await state.clear()
    await callback.answer("Дію скасовано")
    if isinstance(callback.message, Message):
        with suppress(TelegramBadRequest):
            await callback.message.edit_text("❌ Дію скасовано.")
