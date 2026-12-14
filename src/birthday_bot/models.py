"""Domain models for the birthday reminder bot."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Birthday:
    """Represents a stored birthday entry belonging to a Telegram user."""

    id: int
    manager_id: int
    name: str
    birth_date: str  # Normalized DD.MM format


@dataclass(frozen=True, slots=True)
class UpcomingBirthday:
    """Birthday entry enriched with days remaining until the next celebration."""

    birthday: Birthday
    days_until: int
