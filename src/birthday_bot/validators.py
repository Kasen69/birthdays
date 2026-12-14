"""Validation and date calculation helpers."""

from __future__ import annotations

import calendar
import re
from datetime import date

MAX_NAME_LENGTH = 100
_DATE_PATTERN = re.compile(r"^(\d{1,2})\.(\d{1,2})$")
_LEAP_REFERENCE_YEAR = 2000


class ValidationError(ValueError):
    """Raised when user-provided input fails domain validation."""


def validate_name(raw_name: str) -> str:
    """Clean and validate a person's name."""
    cleaned = " ".join(raw_name.split())
    if not cleaned:
        raise ValidationError("Ім'я не може бути порожнім.")
    if len(cleaned) > MAX_NAME_LENGTH:
        raise ValidationError(f"Ім'я занадто довге (максимум {MAX_NAME_LENGTH} символів).")
    return cleaned


def parse_birth_date(raw_date: str) -> tuple[int, int]:
    """Parse and validate a calendar date in DD.MM format, returning (day, month)."""
    cleaned = raw_date.strip()
    match = _DATE_PATTERN.match(cleaned)
    if not match:
        raise ValidationError("Невірний формат. Введіть дату у форматі ДД.ММ (наприклад, 10.11).")

    day = int(match.group(1))
    month = int(match.group(2))

    try:
        date(_LEAP_REFERENCE_YEAR, month, day)
    except ValueError as exc:
        raise ValidationError(
            "Такої дати не існує в календарі. Перевірте день і місяць (наприклад, 10.11)."
        ) from exc

    return day, month


def validate_birth_date(raw_date: str) -> str:
    """Validate and normalize a birth date string to zero-padded DD.MM format."""
    day, month = parse_birth_date(raw_date)
    return f"{day:02d}.{month:02d}"


def _celebration_date_for_year(day: int, month: int, year: int) -> date:
    """Return celebration date for a year (Feb 29 falls back to Feb 28 in non-leap years)."""
    if month == 2 and day == 29 and not calendar.isleap(year):
        return date(year, 2, 28)
    return date(year, month, day)


def days_until_birthday(birth_date: str, today: date) -> int:
    """Calculate the number of days from `today` until the next occurrence of `birth_date`."""
    day, month = parse_birth_date(birth_date)
    candidate = _celebration_date_for_year(day, month, today.year)
    if candidate < today:
        candidate = _celebration_date_for_year(day, month, today.year + 1)
    return (candidate - today).days


def matching_birth_dates_for_day(target_date: date) -> list[str]:
    """Return stored DD.MM strings that should be celebrated on `target_date`.

    On February 28 of non-leap years, people born on February 29 are also included
    so their birthday reminder is never silently skipped.
    """
    formatted = target_date.strftime("%d.%m")
    if target_date.month == 2 and target_date.day == 28 and not calendar.isleap(target_date.year):
        return [formatted, "29.02"]
    return [formatted]
