"""Tests for BirthdayService business logic."""

from __future__ import annotations

from datetime import date

import pytest

from birthday_bot.services.birthday_service import BirthdayService
from birthday_bot.validators import ValidationError


async def test_add_birthday_normalizes_input(service: BirthdayService) -> None:
    record = await service.add_birthday(
        manager_id=10,
        raw_name="  Тарас   Шевченко ",
        raw_date="9.3",
    )

    assert record.name == "Тарас Шевченко"
    assert record.birth_date == "09.03"


async def test_add_birthday_rejects_invalid_date(service: BirthdayService) -> None:
    with pytest.raises(ValidationError):
        await service.add_birthday(manager_id=10, raw_name="Олег", raw_date="31.02")


async def test_list_upcoming_sorts_by_nearest_date_then_name(service: BirthdayService) -> None:
    await service.add_birthday(manager_id=10, raw_name="Дарина", raw_date="25.12")
    await service.add_birthday(manager_id=10, raw_name="Ярослав", raw_date="10.06")
    await service.add_birthday(manager_id=10, raw_name="Анна", raw_date="10.06")
    await service.add_birthday(manager_id=10, raw_name="Віктор", raw_date="01.01")

    items = await service.list_upcoming(manager_id=10, today=date(2026, 6, 9))

    assert [(i.birthday.name, i.days_until) for i in items] == [
        ("Анна", 1),
        ("Ярослав", 1),
        ("Дарина", 199),
        ("Віктор", 206),
    ]


async def test_update_birthday_returns_none_when_missing(service: BirthdayService) -> None:
    result = await service.update_birthday(
        record_id=999,
        manager_id=10,
        raw_name="Нове Ім'я",
        raw_date="05.05",
    )
    assert result is None


async def test_get_reminders_groups_by_manager_and_handles_leap_day(
    service: BirthdayService,
) -> None:
    await service.add_birthday(manager_id=1, raw_name="Ольга", raw_date="28.02")
    await service.add_birthday(manager_id=1, raw_name="Петро", raw_date="29.02")
    await service.add_birthday(manager_id=2, raw_name="Ірина", raw_date="29.02")

    grouped = await service.get_reminders_for_date(date(2026, 2, 28))

    assert set(grouped.keys()) == {1, 2}
    assert [b.name for b in grouped[1]] == ["Ольга", "Петро"]
    assert [b.name for b in grouped[2]] == ["Ірина"]
