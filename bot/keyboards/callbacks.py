from __future__ import annotations

from aiogram.filters.callback_data import CallbackData


class MenuCb(CallbackData, prefix="m"):
    action: str


class ProfileCb(CallbackData, prefix="p"):
    action: str


class UserChatCb(CallbackData, prefix="uc"):
    action: str
    chat_id: int


class AdminCb(CallbackData, prefix="a"):
    action: str
    chat_id: int


class AdminDayCb(CallbackData, prefix="ad"):
    chat_id: int
    day: int


class AdminHourCb(CallbackData, prefix="ah"):
    chat_id: int
    hour: int


class ManualCb(CallbackData, prefix="mb"):
    action: str
    chat_id: int
    manual_id: int
