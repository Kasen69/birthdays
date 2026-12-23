from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DATE_PATTERN = re.compile(r"^(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?$")

UK_MONTHS_GENITIVE = {
    1: "січня",
    2: "лютого",
    3: "березня",
    4: "квітня",
    5: "травня",
    6: "червня",
    7: "липня",
    8: "серпня",
    9: "вересня",
    10: "жовтня",
    11: "листопада",
    12: "грудня",
}


@dataclass(frozen=True)
class ParsedBirthDate:
    day: int
    month: int
    year: int | None


def get_zoneinfo(tz_name: str | None) -> ZoneInfo:
    if tz_name:
        try:
            return ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            pass
    try:
        return ZoneInfo("Europe/Kyiv")
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def today_in_tz(tz_name: str = "Europe/Kyiv", now_utc: datetime | None = None) -> date:
    current = now_utc or datetime.now(timezone.utc)
    return current.astimezone(get_zoneinfo(tz_name)).date()


def parse_birth_date(raw: str, *, today: date | None = None) -> ParsedBirthDate:
    """
    Parse DD.MM or DD.MM.YYYY into a validated ParsedBirthDate.
    Raises ValueError with a user-friendly Ukrainian error message if invalid.
    """
    text = raw.strip()
    match = DATE_PATTERN.match(text)
    if not match:
        raise ValueError(
            "Неправильний формат дати. Введіть у форматі <b>ДД.ММ</b> або <b>ДД.ММ.РРРР</b> "
            "(наприклад, <code>15.03</code> або <code>15.03.1995</code>)."
        )

    day = int(match.group(1))
    month = int(match.group(2))
    year = int(match.group(3)) if match.group(3) else None

    ref_today = today or today_in_tz()

    if year is not None:
        if year < 1900 or year > ref_today.year:
            raise ValueError(
                f"Рік народження має бути між 1900 та {ref_today.year}."
            )
        try:
            parsed = date(year, month, day)
        except ValueError as exc:
            raise ValueError(
                "Такої календарної дати не існує. Перевірте день, місяць і рік."
            ) from exc
        if parsed > ref_today:
            raise ValueError("Дата народження не може бути в майбутньому.")
    else:
        # Validate against a leap year (2000) so 29.02 is accepted without a year.
        try:
            date(2000, month, day)
        except ValueError as exc:
            raise ValueError(
                "Такої календарної дати не існує. Перевірте день і місяць."
            ) from exc

    return ParsedBirthDate(day=day, month=month, year=year)


def celebration_date_in_year(birth_day: int, birth_month: int, year: int) -> date:
    """
    Returns the date on which a birthday is celebrated in a given calendar year.
    February 29 is celebrated on February 28 in non-leap years.
    """
    if birth_month == 2 and birth_day == 29 and not calendar.isleap(year):
        return date(year, 2, 28)
    return date(year, birth_month, birth_day)


def next_birthday(birth_day: int, birth_month: int, today: date) -> tuple[date, int]:
    """
    Returns (next_celebration_date, days_until).
    If today is the birthday, returns (today, 0).
    """
    candidate = celebration_date_in_year(birth_day, birth_month, today.year)
    if candidate < today:
        candidate = celebration_date_in_year(birth_day, birth_month, today.year + 1)
    days_until = (candidate - today).days
    return candidate, days_until


def calculate_turning_age(birth_year: int | None, celebration_year: int) -> int | None:
    if birth_year is None:
        return None
    age = celebration_year - birth_year
    return age if age > 0 else None


def pluralize_years_uk(age: int) -> str:
    n = abs(age)
    last_two = n % 100
    last_one = n % 10
    if 11 <= last_two <= 14:
        return "років"
    if last_one == 1:
        return "рік"
    if 2 <= last_one <= 4:
        return "роки"
    return "років"


def format_age_uk(age: int) -> str:
    return f"{age} {pluralize_years_uk(age)}"


def pluralize_days_uk(days: int) -> str:
    n = abs(days)
    last_two = n % 100
    last_one = n % 10
    if 11 <= last_two <= 14:
        return "днів"
    if last_one == 1:
        return "день"
    if 2 <= last_one <= 4:
        return "дні"
    return "днів"


def format_days_until_uk(days: int) -> str:
    if days == 0:
        return "сьогодні 🎉"
    if days == 1:
        return "завтра"
    return f"через {days} {pluralize_days_uk(days)}"


def format_birth_date_numeric(day: int, month: int, year: int | None = None) -> str:
    base = f"{day:02d}.{month:02d}"
    return f"{base}.{year}" if year is not None else base


def format_birth_date_uk(day: int, month: int, year: int | None = None) -> str:
    month_name = UK_MONTHS_GENITIVE.get(month, str(month))
    base = f"{day} {month_name}"
    return f"{base} {year}" if year is not None else base
