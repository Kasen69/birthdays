"""Tests for HTML text formatting and XSS/HTML escaping safety."""

from __future__ import annotations

from datetime import date

from birthday_bot.bot.texts import (
    format_birthday_list,
    format_birthday_saved,
    format_days_until,
    format_delete_confirmation,
    format_reminder_message,
)
from birthday_bot.models import Birthday, UpcomingBirthday


def test_format_days_until_labels() -> None:
    assert format_days_until(0) == "сьогодні 🎉"
    assert format_days_until(1) == "завтра 🔔"
    assert format_days_until(7) == "через 7 дн."


def test_html_escaping_prevents_broken_markup() -> None:
    birthday = Birthday(id=1, manager_id=42, name='<script> & "test"', birth_date="05.09")

    saved_text = format_birthday_saved(birthday)
    delete_text = format_delete_confirmation(birthday)
    list_text = format_birthday_list([UpcomingBirthday(birthday=birthday, days_until=3)])

    for rendered in (saved_text, delete_text, list_text):
        assert "&lt;script&gt; &amp; &quot;test&quot;" in rendered
        assert "<script>" not in rendered


def test_format_reminder_message_supports_custom_days_before() -> None:
    birthdays = [Birthday(id=1, manager_id=1, name="Олена", birth_date="01.07")]

    same_day = format_reminder_message(birthdays, date(2026, 7, 1), days_before=0)
    tomorrow = format_reminder_message(birthdays, date(2026, 7, 1), days_before=1)
    three_days = format_reminder_message(birthdays, date(2026, 7, 1), days_before=3)

    assert "Сьогодні (01.07)" in same_day
    assert "Завтра (01.07)" in tomorrow
    assert "Через 3 дн. (01.07)" in three_days
