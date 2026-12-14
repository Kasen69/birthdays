"""Integration tests for the SQLite BirthdayRepository."""

from __future__ import annotations

from birthday_bot.repositories.birthday_repo import BirthdayRepository


async def test_add_get_and_list(repository: BirthdayRepository) -> None:
    created = await repository.add(manager_id=101, name="Олена", birth_date="12.03")

    assert created.id > 0
    assert created.manager_id == 101
    assert created.name == "Олена"
    assert created.birth_date == "12.03"

    fetched = await repository.get_by_id(created.id, manager_id=101)
    assert fetched == created

    # Other managers cannot access someone else's record
    assert await repository.get_by_id(created.id, manager_id=202) is None

    records = await repository.list_by_manager(101)
    assert records == [created]


async def test_update_respects_ownership(repository: BirthdayRepository) -> None:
    created = await repository.add(manager_id=101, name="Іван", birth_date="01.05")

    assert not await repository.update(created.id, manager_id=999, name="Хакер", birth_date="02.05")
    assert await repository.update(
        created.id,
        manager_id=101,
        name="Іван Петренко",
        birth_date="02.05",
    )

    updated = await repository.get_by_id(created.id, manager_id=101)
    assert updated is not None
    assert updated.name == "Іван Петренко"
    assert updated.birth_date == "02.05"


async def test_delete_respects_ownership(repository: BirthdayRepository) -> None:
    created = await repository.add(manager_id=101, name="Марія", birth_date="20.08")

    assert not await repository.delete(created.id, manager_id=999)
    assert await repository.delete(created.id, manager_id=101)
    assert not await repository.delete(created.id, manager_id=101)
    assert await repository.list_by_manager(101) == []


async def test_find_by_dates(repository: BirthdayRepository) -> None:
    await repository.add(manager_id=1, name="Богдан", birth_date="28.02")
    await repository.add(manager_id=2, name="Анна", birth_date="29.02")
    await repository.add(manager_id=1, name="Сергій", birth_date="15.07")

    found = await repository.find_by_dates(["28.02", "29.02"])

    assert [item.name for item in found] == ["Анна", "Богдан"]
    assert await repository.find_by_dates([]) == []
