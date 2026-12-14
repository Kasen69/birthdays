"""HTML-formatted user-facing message templates with safe escaping."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from html import escape

from birthday_bot.models import Birthday, UpcomingBirthday

START_TEXT = (
    "👋 <b>Привіт! Я бот-нагадувач про дні народження.</b>\n\n"
    "Доступні команди:\n"
    "• /add_bd — додати новий день народження\n"
    "• /birthdays — переглянути, редагувати або видалити список\n"
    "• /cancel — скасувати поточну дію\n"
    "• /id — дізнатися свій Telegram ID"
)

EMPTY_BIRTHDAYS_TEXT = (
    "📭 У вас поки немає збережених днів народження.\nДодайте перший запис за допомогою /add_bd"
)


def format_days_until(days: int) -> str:
    """Format remaining days into a concise human-readable Ukrainian label."""
    if days == 0:
        return "сьогодні 🎉"
    if days == 1:
        return "завтра 🔔"
    return f"через {days} дн."


def format_birthday_list(items: Sequence[UpcomingBirthday]) -> str:
    """Render the sorted list of saved birthdays in HTML."""
    lines = ["📋 <b>Ваші збережені дні народження:</b>", ""]
    for item in items:
        safe_name = escape(item.birthday.name)
        countdown = format_days_until(item.days_until)
        lines.append(f"• <b>{safe_name}</b> — {item.birthday.birth_date} <i>({countdown})</i>")
    return "\n".join(lines)


def format_birthday_saved(birthday: Birthday) -> str:
    """Render confirmation message after adding a birthday."""
    safe_name = escape(birthday.name)
    return (
        "✅ <b>Успішно збережено!</b>\n"
        f"Ім'я: <b>{safe_name}</b>\n"
        f"Дата: <b>{birthday.birth_date}</b>"
    )


def format_birthday_updated(birthday: Birthday) -> str:
    """Render confirmation message after editing a birthday."""
    safe_name = escape(birthday.name)
    return (
        "✅ <b>Дані успішно оновлено!</b>\n"
        f"Ім'я: <b>{safe_name}</b>\n"
        f"Дата: <b>{birthday.birth_date}</b>"
    )


def format_delete_confirmation(birthday: Birthday) -> str:
    """Render a confirmation prompt before deleting a birthday."""
    safe_name = escape(birthday.name)
    return (
        "⚠️ <b>Підтвердіть видалення</b>\n\n"
        f"Ви дійсно хочете видалити запис <b>{safe_name}</b> ({birthday.birth_date})?"
    )


def format_reminder_message(
    birthdays: Sequence[Birthday],
    target_date: date,
    *,
    days_before: int = 1,
) -> str:
    """Render a scheduled reminder notification in HTML."""
    formatted_date = target_date.strftime("%d.%m")
    safe_names = ", ".join(escape(record.name) for record in birthdays)

    if days_before == 0:
        when_label = f"Сьогодні ({formatted_date})"
    elif days_before == 1:
        when_label = f"Завтра ({formatted_date})"
    else:
        when_label = f"Через {days_before} дн. ({formatted_date})"

    return (
        "🔔 <b>Нагадування про дні народження!</b>\n\n"
        f"{when_label} свято у: <b>{safe_names}</b>! 🎂\n"
        "Не забудьте привітати."
    )
