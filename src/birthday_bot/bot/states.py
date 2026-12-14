"""Finite State Machine (FSM) states for multi-step bot interactions."""

from aiogram.fsm.state import State, StatesGroup


class AddBirthdayState(StatesGroup):
    """States for creating a new birthday record."""

    waiting_for_name = State()
    waiting_for_date = State()


class EditBirthdayState(StatesGroup):
    """States for updating an existing birthday record."""

    waiting_for_new_name = State()
    waiting_for_new_date = State()
