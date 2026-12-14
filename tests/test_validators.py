"""Tests for name/date validation and upcoming birthday calculations."""

from __future__ import annotations

from datetime import date

import pytest

from birthday_bot.validators import (
    MAX_NAME_LENGTH,
    ValidationError,
    days_until_birthday,
    matching_birth_dates_for_day,
    validate_birth_date,
    validate_name,
)


@pytest.mark.parametrize(
    ("raw_name", "expected"),
    [
        ("Олександр", "Олександр"),
        ("  Марія   Іванова  ", "Марія Іванова"),
        ("A&B <Team>", "A&B <Team>"),
    ],
)
def test_validate_name_valid(raw_name: str, expected: str) -> None:
    assert validate_name(raw_name) == expected


@pytest.mark.parametrize(
    "raw_name",
    [
        "",
        "   ",
        "\t\n",
        "А" * (MAX_NAME_LENGTH + 1),
    ],
)
def test_validate_name_invalid(raw_name: str) -> None:
    with pytest.raises(ValidationError):
        validate_name(raw_name)


@pytest.mark.parametrize(
    ("raw_date", "expected"),
    [
        ("10.11", "10.11"),
        (" 5.9 ", "05.09"),
        ("01.01", "01.01"),
        ("29.02", "29.02"),
        ("31.12", "31.12"),
    ],
)
def test_validate_birth_date_valid(raw_date: str, expected: str) -> None:
    assert validate_birth_date(raw_date) == expected


@pytest.mark.parametrize(
    "raw_date",
    [
        "",
        "10/11",
        "10.11.1995",
        "ab.cd",
        "00.05",
        "32.01",
        "31.02",
        "31.04",
        "15.13",
        "99.99",
    ],
)
def test_validate_birth_date_invalid(raw_date: str) -> None:
    with pytest.raises(ValidationError):
        validate_birth_date(raw_date)


@pytest.mark.parametrize(
    ("birth_date", "today", "expected_days"),
    [
        ("15.06", date(2026, 6, 15), 0),
        ("16.06", date(2026, 6, 15), 1),
        ("01.01", date(2026, 12, 31), 1),
        ("14.06", date(2026, 6, 15), 364),
        # Feb 29 falls back to Feb 28 in non-leap year 2026
        ("29.02", date(2026, 2, 27), 1),
        ("29.02", date(2026, 2, 28), 0),
        # In leap year 2028, Feb 29 is celebrated on Feb 29
        ("29.02", date(2028, 2, 28), 1),
    ],
)
def test_days_until_birthday(birth_date: str, today: date, expected_days: int) -> None:
    assert days_until_birthday(birth_date, today) == expected_days


def test_matching_birth_dates_normal_day() -> None:
    assert matching_birth_dates_for_day(date(2026, 5, 10)) == ["10.05"]


def test_matching_birth_dates_non_leap_feb_28_includes_feb_29() -> None:
    assert matching_birth_dates_for_day(date(2026, 2, 28)) == ["28.02", "29.02"]


def test_matching_birth_dates_leap_feb_28_excludes_feb_29() -> None:
    assert matching_birth_dates_for_day(date(2028, 2, 28)) == ["28.02"]
