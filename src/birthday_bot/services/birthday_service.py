"""Domain service orchestrating birthday management and reminder lookup."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from zoneinfo import ZoneInfo

from birthday_bot.models import Birthday, UpcomingBirthday
from birthday_bot.repositories.birthday_repo import BirthdayRepository
from birthday_bot.validators import (
    days_until_birthday,
    matching_birth_dates_for_day,
    validate_birth_date,
    validate_name,
)


class BirthdayService:
    """Provides validated CRUD operations and upcoming birthday queries."""

    def __init__(
        self,
        repository: BirthdayRepository,
        tzinfo: ZoneInfo | None = None,
    ) -> None:
        self._repository = repository
        self._tzinfo = tzinfo or ZoneInfo("Europe/Kyiv")

    async def init(self) -> None:
        """Initialize the underlying persistence layer."""
        await self._repository.init()

    async def add_birthday(self, manager_id: int, raw_name: str, raw_date: str) -> Birthday:
        """Validate input and store a new birthday record."""
        name = validate_name(raw_name)
        birth_date = validate_birth_date(raw_date)
        return await self._repository.add(manager_id=manager_id, name=name, birth_date=birth_date)

    async def get_birthday(self, record_id: int, manager_id: int) -> Birthday | None:
        """Retrieve a single birthday owned by `manager_id`."""
        return await self._repository.get_by_id(record_id=record_id, manager_id=manager_id)

    async def list_upcoming(
        self,
        manager_id: int,
        *,
        today: date | None = None,
    ) -> list[UpcomingBirthday]:
        """Return a manager's birthdays sorted by nearest upcoming celebration."""
        reference_date = today or datetime.now(tz=self._tzinfo).date()
        records = await self._repository.list_by_manager(manager_id)
        upcoming = [
            UpcomingBirthday(
                birthday=record,
                days_until=days_until_birthday(record.birth_date, reference_date),
            )
            for record in records
        ]
        upcoming.sort(key=lambda item: (item.days_until, item.birthday.name.casefold()))
        return upcoming

    async def update_birthday(
        self,
        record_id: int,
        manager_id: int,
        raw_name: str,
        raw_date: str,
    ) -> Birthday | None:
        """Validate input and update an existing birthday. Returns None if not found."""
        name = validate_name(raw_name)
        birth_date = validate_birth_date(raw_date)
        updated = await self._repository.update(
            record_id=record_id,
            manager_id=manager_id,
            name=name,
            birth_date=birth_date,
        )
        if not updated:
            return None
        return Birthday(id=record_id, manager_id=manager_id, name=name, birth_date=birth_date)

    async def delete_birthday(self, record_id: int, manager_id: int) -> bool:
        """Delete a birthday owned by `manager_id`. Returns True if it existed."""
        return await self._repository.delete(record_id=record_id, manager_id=manager_id)

    async def get_reminders_for_date(self, target_date: date) -> dict[int, list[Birthday]]:
        """Group all birthdays celebrated on `target_date` by their owner's Telegram ID."""
        matching_dates = matching_birth_dates_for_day(target_date)
        records = await self._repository.find_by_dates(matching_dates)

        grouped: dict[int, list[Birthday]] = defaultdict(list)
        for record in records:
            grouped[record.manager_id].append(record)
        return dict(grouped)
