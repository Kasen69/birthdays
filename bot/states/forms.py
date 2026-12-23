from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class ProfileForm(StatesGroup):
    waiting_name = State()
    waiting_birthday = State()
    waiting_wishlist = State()
    wizard_birthday = State()
    wizard_wishlist = State()


class ManualBirthdayForm(StatesGroup):
    add_name = State()
    add_birthday = State()
    add_username = State()
    add_wishlist = State()
    edit_name = State()
    edit_birthday = State()
    edit_username = State()
    edit_wishlist = State()
