from __future__ import annotations

import html
from datetime import date

from bot.db.repository import (
    BirthdayEntry,
    BotStats,
    ChatRecord,
    ManualBirthdayRecord,
    UserRecord,
)
from bot.services.dates import (
    calculate_turning_age,
    format_age_uk,
    format_birth_date_numeric,
    format_birth_date_uk,
    format_days_until_uk,
    next_birthday,
)

MAX_TELEGRAM_MESSAGE_LEN = 3900

REMINDER_DAY_LABELS = {
    7: "за 7 днів",
    3: "за 3 дні",
    1: "за 1 день",
    0: "у день ДН",
}


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def format_profile_text(user: UserRecord, today: date) -> str:
    lines = ["👤 <b>Ваш профіль</b>", ""]
    lines.append(f"• <b>Ім'я:</b> {esc(user.display_name)}")
    if user.username:
        lines.append(f"• <b>Username:</b> @{esc(user.username)}")

    if user.has_birthday:
        assert user.birth_day is not None and user.birth_month is not None
        date_str = format_birth_date_uk(user.birth_day, user.birth_month, user.birth_year)
        num_str = format_birth_date_numeric(user.birth_day, user.birth_month, user.birth_year)
        bday_date, days_until = next_birthday(user.birth_day, user.birth_month, today)
        age = calculate_turning_age(user.birth_year, bday_date.year)
        age_suffix = f" — виповниться {format_age_uk(age)}" if age else ""
        lines.append(
            f"• <b>Дата народження:</b> {date_str} (<code>{num_str}</code>, "
            f"{format_days_until_uk(days_until)}{age_suffix})"
        )
    else:
        lines.append("• <b>Дата народження:</b> <i>не вказано</i>")

    if user.wishlist:
        lines.append(f"• <b>🎁 Вішліст:</b>\n{esc(user.wishlist)}")
    else:
        lines.append("• <b>🎁 Вішліст:</b> <i>не вказано</i>")

    lines.append("")
    lines.append(
        "<i>Профіль єдиний для всіх ваших чатів. Вішліст автоматично додається "
        "у нагадування іншим учасникам за 7 та 3 дні до ДН.</i>"
    )
    return "\n".join(lines)


def format_reminder_text(
    entry: BirthdayEntry,
    days_before: int,
    celebration_year: int,
    chat_titles: list[str],
) -> str:
    name_html = esc(entry.name)
    username_part = f" (@{esc(entry.username)})" if entry.username else ""

    if days_before == 0:
        header = f"🎉 <b>Сьогодні день народження у {name_html}{username_part}!</b>"
    elif days_before == 1:
        header = f"⏰ <b>Завтра день народження у {name_html}{username_part}!</b>"
    elif days_before == 3:
        header = f"📅 <b>Через 3 дні день народження у {name_html}{username_part}!</b>"
    elif days_before == 7:
        header = f"🗓 <b>Через 7 днів день народження у {name_html}{username_part}!</b>"
    else:
        header = (
            f"🎂 <b>{format_days_until_uk(days_before).capitalize()} день народження "
            f"у {name_html}{username_part}!</b>"
        )

    lines = [header, ""]

    date_uk = format_birth_date_uk(entry.birth_day, entry.birth_month)
    age = calculate_turning_age(entry.birth_year, celebration_year)
    if age is not None:
        verb = "виповнюється" if days_before == 0 else "виповниться"
        lines.append(f"🎂 <b>Дата:</b> {date_uk} ({verb} <b>{format_age_uk(age)}</b>)")
    else:
        lines.append(f"🎂 <b>Дата:</b> {date_uk}")

    unique_titles = list(dict.fromkeys(chat_titles))
    if len(unique_titles) == 1:
        lines.append(f"💬 <b>Чат:</b> {esc(unique_titles[0])}")
    elif len(unique_titles) > 1:
        joined = ", ".join(esc(t) for t in unique_titles)
        lines.append(f"💬 <b>Спільні чати:</b> {joined}")

    if days_before in (7, 3) and entry.wishlist:
        lines.append("")
        lines.append(f"🎁 <b>Вішліст:</b>\n{esc(entry.wishlist)}")

    if days_before == 0:
        lines.append("")
        lines.append("Не забудьте привітати іменинника! 🥳")

    return "\n".join(lines)


def sort_birthday_entries(
    entries: list[BirthdayEntry], today: date
) -> list[tuple[BirthdayEntry, date, int]]:
    enriched: list[tuple[BirthdayEntry, date, int]] = []
    for entry in entries:
        bday_date, days_until = next_birthday(entry.birth_day, entry.birth_month, today)
        enriched.append((entry, bday_date, days_until))
    enriched.sort(
        key=lambda item: (
            item[2],
            item[0].birth_month,
            item[0].birth_day,
            item[0].name.lower(),
        )
    )
    return enriched


def format_birthday_list_pages(
    entries: list[BirthdayEntry],
    today: date,
    *,
    header: str,
    show_chat_names: bool = False,
    show_manual_badge: bool = False,
) -> list[str]:
    if not entries:
        return [f"{header}\n\n<i>Поки що немає доданих днів народження.</i>"]

    sorted_items = sort_birthday_entries(entries, today)
    blocks: list[str] = []

    for entry, bday_date, days_until in sorted_items:
        date_str = format_birth_date_numeric(entry.birth_day, entry.birth_month)
        age = calculate_turning_age(entry.birth_year, bday_date.year)
        age_str = f" · {format_age_uk(age)}" if age is not None else ""
        username_str = f" (@{esc(entry.username)})" if entry.username else ""
        manual_str = " <i>[вручну]</i>" if (show_manual_badge and entry.is_manual) else ""

        item_lines = [
            f"🎂 <b>{esc(entry.name)}</b>{username_str}{manual_str}",
            f"   📅 {date_str} ({format_days_until_uk(days_until)}{age_str})",
        ]
        if show_chat_names and entry.chat_titles:
            chats_str = ", ".join(esc(t) for t in dict.fromkeys(entry.chat_titles))
            item_lines.append(f"   💬 {chats_str}")
        if entry.wishlist:
            item_lines.append(f"   🎁 {esc(entry.wishlist)}")
        blocks.append("\n".join(item_lines))

    pages: list[str] = []
    current_lines: list[str] = [header, ""]
    current_len = len(header) + 2

    for block in blocks:
        addition_len = len(block) + 2
        if current_len + addition_len > MAX_TELEGRAM_MESSAGE_LEN and len(current_lines) > 2:
            pages.append("\n".join(current_lines).rstrip())
            current_lines = [f"{header} (продовження)", ""]
            current_len = len(current_lines[0]) + 2
        current_lines.append(block)
        current_lines.append("")
        current_len += addition_len

    pages.append("\n".join(current_lines).rstrip())
    return pages


def format_chat_settings_text(chat: ChatRecord) -> str:
    days = chat.reminder_days_list
    if days:
        days_text = ", ".join(REMINDER_DAY_LABELS.get(d, f"за {d} дн.") for d in days)
    else:
        days_text = "<i>усі інтервали вимкнено</i>"

    return (
        f"⚙️ <b>Налаштування чату «{esc(chat.title)}»</b>\n\n"
        f"• <b>Інтервали нагадувань:</b> {days_text}\n"
        f"• <b>Година розсилки:</b> <code>{chat.reminder_hour:02d}:00</code> "
        f"({esc(chat.timezone)})\n\n"
        "<i>Нагадування надсилаються лише в особисті повідомлення учасникам чату. "
        "Іменинник ніколи не отримує нагадувань про власний ДН.</i>"
    )


def format_bot_stats_text(stats: BotStats, *, backend_name: str) -> str:
    if stats.total_users > 0:
        fill_pct = round(stats.users_with_birthday / stats.total_users * 100)
        bday_line = f"{stats.users_with_birthday} ({fill_pct}%)"
    else:
        bday_line = "0"

    return (
        "📊 <b>Статистика бота</b>\n\n"
        f"• <b>Активні чати:</b> {stats.active_chats}\n"
        f"• <b>Унікальні користувачі:</b> {stats.total_users}\n"
        f"• <b>Із заповненою датою ДН:</b> {bday_line}\n"
        f"• <b>Ручні записи ДН:</b> {stats.manual_birthdays}\n"
        f"• <b>Надіслано нагадувань:</b> {stats.sent_reminders}\n"
        f"• <b>Сховище БД:</b> <code>{esc(backend_name)}</code>"
    )


def format_manual_entry_text(record: ManualBirthdayRecord) -> str:
    date_str = format_birth_date_numeric(
        record.birth_day, record.birth_month, record.birth_year
    )
    username_str = f"@{esc(record.username)}" if record.username else "<i>не вказано</i>"
    wishlist_str = esc(record.wishlist) if record.wishlist else "<i>не вказано</i>"

    return (
        f"📝 <b>Ручний запис</b>\n\n"
        f"• <b>Ім'я:</b> {esc(record.name)}\n"
        f"• <b>Дата народження:</b> <code>{date_str}</code>\n"
        f"• <b>Username:</b> {username_str}\n"
        f"• <b>🎁 Вішліст / нотатка:</b> {wishlist_str}\n\n"
        "<i>Якщо людина пізніше зайде в бота під цим самим @username, "
        "запис автоматично об'єднається з її профілем без дублювання.</i>"
    )
