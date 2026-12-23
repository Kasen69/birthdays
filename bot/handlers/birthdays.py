from __future__ import annotations

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.db.repository import Repository
from bot.handlers.onboarding import _ensure_user_and_merge, safe_edit_text
from bot.keyboards.callbacks import MenuCb, UserChatCb
from bot.keyboards.inline import build_birthdays_filter_keyboard, build_main_menu_keyboard
from bot.services.dates import today_in_tz
from bot.services.formatting import esc, format_birthday_list_pages

router = Router(name="birthdays")


async def _build_birthdays_view(
    repo: Repository,
    user_id: int,
    chat_id: int | None = None,
) -> tuple[list[str], object]:
    user_chats = await repo.get_user_chats(user_id)
    if not user_chats:
        return (
            [
                "🎂 <b>Найближчі дні народження</b>\n\n"
                "Ви ще не підключені до жодного чату.\n"
                "Натисніть кнопку під повідомленням <code>/setup</code> у вашій групі."
            ],
            build_main_menu_keyboard(),
        )

    selected_chat = next((c for c in user_chats if c.chat_id == chat_id), None)
    effective_chat_id = selected_chat.chat_id if selected_chat else None

    entries = await repo.get_user_visible_birthdays(
        user_id, chat_id=effective_chat_id
    )
    if selected_chat:
        header = f"🎂 <b>Дні народження — «{esc(selected_chat.title)}»</b>"
        show_chats = False
    else:
        header = "🎂 <b>Найближчі дні народження (усі ваші чати)</b>"
        show_chats = len(user_chats) > 1

    pages = format_birthday_list_pages(
        entries,
        today_in_tz(),
        header=header,
        show_chat_names=show_chats,
        show_manual_badge=False,
    )
    keyboard = build_birthdays_filter_keyboard(user_chats, effective_chat_id)
    return pages, keyboard


@router.message(Command("birthdays"), F.chat.type == ChatType.PRIVATE)
async def cmd_birthdays(
    message: Message, repo: Repository, state: FSMContext
) -> None:
    await state.clear()
    if not message.from_user:
        return
    await _ensure_user_and_merge(message, repo)
    pages, keyboard = await _build_birthdays_view(repo, message.from_user.id)
    for idx, page in enumerate(pages):
        markup = keyboard if idx == len(pages) - 1 else None
        await message.answer(
            page,
            reply_markup=markup,  # type: ignore[arg-type]
            disable_web_page_preview=True,
        )


@router.callback_query(MenuCb.filter(F.action == "birthdays"))
async def cb_birthdays_all(
    callback: CallbackQuery, repo: Repository, state: FSMContext
) -> None:
    await state.clear()
    if not callback.from_user:
        return
    await _ensure_user_and_merge(callback, repo)
    pages, keyboard = await _build_birthdays_view(repo, callback.from_user.id, None)
    await safe_edit_text(callback, pages[0], keyboard if len(pages) == 1 else None)  # type: ignore[arg-type]
    if len(pages) > 1 and callback.message and isinstance(callback.message, Message):
        for idx, page in enumerate(pages[1:], start=1):
            markup = keyboard if idx == len(pages) - 1 else None
            await callback.message.answer(
                page,
                reply_markup=markup,  # type: ignore[arg-type]
                disable_web_page_preview=True,
            )
    await callback.answer()


@router.callback_query(UserChatCb.filter(F.action == "bday_list"))
async def cb_birthdays_for_chat(
    callback: CallbackQuery,
    callback_data: UserChatCb,
    repo: Repository,
    state: FSMContext,
) -> None:
    await state.clear()
    if not callback.from_user:
        return
    pages, keyboard = await _build_birthdays_view(
        repo, callback.from_user.id, callback_data.chat_id
    )
    await safe_edit_text(callback, pages[0], keyboard if len(pages) == 1 else None)  # type: ignore[arg-type]
    if len(pages) > 1 and callback.message and isinstance(callback.message, Message):
        for idx, page in enumerate(pages[1:], start=1):
            markup = keyboard if idx == len(pages) - 1 else None
            await callback.message.answer(
                page,
                reply_markup=markup,  # type: ignore[arg-type]
                disable_web_page_preview=True,
            )
    await callback.answer()
