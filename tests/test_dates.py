from datetime import date

import pytest

from bot.services.dates import (
    calculate_turning_age,
    celebration_date_in_year,
    format_age_uk,
    next_birthday,
    parse_birth_date,
    pluralize_years_uk,
)


def test_parse_birth_date_dd_mm_and_dd_mm_yyyy() -> None:
    d1 = parse_birth_date("05.03", today=date(2026, 5, 1))
    assert (d1.day, d1.month, d1.year) == (5, 3, None)

    d2 = parse_birth_date("15.08.1995", today=date(2026, 5, 1))
    assert (d2.day, d2.month, d2.year) == (15, 8, 1995)

    # 29 Feb without year is valid
    d3 = parse_birth_date("29.02", today=date(2026, 5, 1))
    assert (d3.day, d3.month, d3.year) == (29, 2, None)

    # 29 Feb on leap year is valid
    d4 = parse_birth_date("29.02.2000", today=date(2026, 5, 1))
    assert (d4.day, d4.month, d4.year) == (29, 2, 2000)


@pytest.mark.parametrize(
    "raw",
    [
        "32.01",
        "29.02.2001",
        "15/03/1995",
        "2026-05-01",
        "01.01.1850",
        "01.06.2026",  # in the future relative to 2026-05-01
    ],
)
def test_parse_birth_date_invalid(raw: str) -> None:
    with pytest.raises(ValueError):
        parse_birth_date(raw, today=date(2026, 5, 1))


def test_leap_year_celebration_date() -> None:
    assert celebration_date_in_year(29, 2, 2024) == date(2024, 2, 29)
    assert celebration_date_in_year(29, 2, 2025) == date(2025, 2, 28)


def test_next_birthday_across_year_boundary() -> None:
    # Dec 28 -> Jan 4 next year is 7 days away
    bday, days = next_birthday(4, 1, date(2026, 12, 28))
    assert bday == date(2027, 1, 4)
    assert days == 7

    # Same day
    bday_same, days_same = next_birthday(15, 3, date(2026, 3, 15))
    assert bday_same == date(2026, 3, 15)
    assert days_same == 0


@pytest.mark.parametrize(
    ("age", "expected"),
    [
        (1, "1 рік"),
        (2, "2 роки"),
        (4, "4 роки"),
        (5, "5 років"),
        (11, "11 років"),
        (12, "12 років"),
        (14, "14 років"),
        (21, "21 рік"),
        (22, "22 роки"),
        (25, "25 років"),
        (31, "31 рік"),
        (34, "34 роки"),
        (40, "40 років"),
        (111, "111 років"),
        (121, "121 рік"),
    ],
)
def test_ukrainian_age_pluralization(age: int, expected: str) -> None:
    assert format_age_uk(age) == expected
    assert pluralize_years_uk(age) == expected.split()[1]


def test_calculate_turning_age() -> None:
    assert calculate_turning_age(2000, 2026) == 26
    assert calculate_turning_age(None, 2026) is None
