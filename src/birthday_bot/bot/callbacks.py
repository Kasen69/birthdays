"""Typed callback data factories for inline keyboards."""

from aiogram.filters.callback_data import CallbackData


class BirthdayCallback(CallbackData, prefix="bd"):
    """Callback payload for actions on a specific birthday record."""

    action: str
    record_id: int


class ActionCallback(CallbackData, prefix="act"):
    """Callback payload for general UI actions such as cancelling an FSM flow."""

    action: str
