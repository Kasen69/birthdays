import pytest

from bot.db import BotStats, Repository
from bot.services.formatting import format_bot_stats_text


@pytest.mark.asyncio
async def test_chat_settings_toggle_and_hour(repo: Repository) -> None:
    chat = await repo.upsert_chat(-1001, "Команда")
    assert chat.reminder_days == "7,3,1,0"
    assert chat.reminder_hour == 9
    assert chat.timezone == "Europe/Kyiv"

    updated = await repo.toggle_chat_reminder_day(-1001, 7)
    assert updated is not None
    assert updated.reminder_days == "3,1,0"

    updated = await repo.toggle_chat_reminder_day(-1001, 7)
    assert updated is not None
    assert updated.reminder_days == "7,3,1,0"

    updated = await repo.update_chat_reminder_hour(-1001, 11)
    assert updated is not None
    assert updated.reminder_hour == 11


@pytest.mark.asyncio
async def test_manual_birthday_auto_merge_on_user_join(repo: Repository) -> None:
    await repo.upsert_chat(-1001, "Робота")
    await repo.upsert_chat(-1002, "Друзі")

    manual1 = await repo.create_manual_birthday(
        chat_id=-1001,
        name="Олександр",
        username="@Alex_Dev",
        birth_day=12,
        birth_month=4,
        birth_year=1995,
        wishlist="Книга по Python",
        created_by=1,
    )
    await repo.create_manual_birthday(
        chat_id=-1002,
        name="Саша",
        username="alex_dev",
        birth_day=12,
        birth_month=4,
        birth_year=1995,
        wishlist=None,
        created_by=2,
    )
    # Record a sent reminder against the old manual username key
    await repo.mark_reminder_sent(999, "username:alex_dev", 7, 2026)

    # Now Alex starts the bot under @alex_dev
    await repo.upsert_user(user_id=500, username="Alex_Dev", default_display_name="Alex")
    merged = await repo.merge_manual_birthdays_for_user(500, "Alex_Dev")
    assert len(merged) == 2
    assert merged[0].id == manual1.id

    # Manual entries removed -> zero duplicates
    assert await repo.list_manual_birthdays(-1001) == []
    assert await repo.list_manual_birthdays(-1002) == []

    # User profile populated with birthday and wishlist
    user = await repo.get_user(500)
    assert user is not None
    assert (user.birth_day, user.birth_month, user.birth_year) == (12, 4, 1995)
    assert user.wishlist == "Книга по Python"

    # User automatically linked to both chats
    user_chats = await repo.get_user_chats(500)
    assert {c.chat_id for c in user_chats} == {-1001, -1002}

    # Sent reminder key migrated to user:500
    assert await repo.has_reminder_been_sent(999, "user:500", 7, 2026) is True
    assert await repo.has_reminder_been_sent(999, "username:alex_dev", 7, 2026) is False


@pytest.mark.asyncio
async def test_member_leave_unsubscribes(repo: Repository) -> None:
    await repo.upsert_chat(-1001, "Чат")
    await repo.upsert_user(10, "user10", "Юзер")
    await repo.add_chat_member(-1001, 10)
    assert len(await repo.get_user_chats(10)) == 1

    removed = await repo.remove_chat_member(-1001, 10)
    assert removed is True
    assert await repo.get_user_chats(10) == []


@pytest.mark.asyncio
async def test_sent_reminders_idempotency_and_year_query(repo: Repository) -> None:
    first = await repo.mark_reminder_sent(100, "user:200", 3, 2026)
    second = await repo.mark_reminder_sent(100, "user:200", 3, 2026)
    assert first is True
    assert second is False
    assert await repo.has_reminder_been_sent(100, "user:200", 3, 2026) is True

    await repo.mark_reminder_sent(100, "user:200", 7, 2027)
    sent = await repo.get_sent_reminders_for_years({2026, 2027})
    assert (100, "user:200", 3, 2026) in sent
    assert (100, "user:200", 7, 2027) in sent


@pytest.mark.asyncio
async def test_bigint_ids_and_notifications_toggle(repo: Repository) -> None:
    big_chat_id = -1002345678901
    big_user_id = 6123456789

    await repo.upsert_chat(big_chat_id, "Великий Суперчат")
    await repo.upsert_user(big_user_id, "big_user", "Великий ID")
    await repo.add_chat_member(big_chat_id, big_user_id)

    toggled_off = await repo.toggle_member_notifications(big_chat_id, big_user_id)
    assert toggled_off is False
    assert await repo.get_chat_subscribers(big_chat_id) == []

    toggled_on = await repo.toggle_member_notifications(big_chat_id, big_user_id)
    assert toggled_on is True
    subscribers = await repo.get_chat_subscribers(big_chat_id)
    assert len(subscribers) == 1
    assert subscribers[0].user_id == big_user_id


@pytest.mark.asyncio
async def test_manual_crud_and_duplicate_username_check(repo: Repository) -> None:
    chat_id = -1009999999999
    await repo.upsert_chat(chat_id, "Коворкінг")

    created = await repo.create_manual_birthday(
        chat_id=chat_id,
        name="Марія",
        username="@Maria_K",
        birth_day=29,
        birth_month=2,
        birth_year=2000,
        wishlist="Квіти",
        created_by=5000000001,
    )
    assert created.username == "maria_k"
    assert (created.birth_day, created.birth_month, created.birth_year) == (29, 2, 2000)

    # Duplicate detected for another record, ignored when excluding itself
    assert await repo.find_duplicate_username_in_chat(chat_id, "MARIA_K") is not None
    assert (
        await repo.find_duplicate_username_in_chat(
            chat_id, "MARIA_K", exclude_manual_id=created.id
        )
        is None
    )

    updated = await repo.update_manual_birthday(
        created.id,
        name="Марія К.",
        wishlist=None,
    )
    assert updated is not None
    assert updated.name == "Марія К."
    assert updated.wishlist is None

    assert await repo.delete_manual_birthday(created.id) is True
    assert await repo.delete_manual_birthday(created.id) is False


@pytest.mark.asyncio
async def test_bot_stats_single_query(repo: Repository) -> None:
    empty_stats = await repo.get_bot_stats()
    assert empty_stats == BotStats(
        active_chats=0,
        total_users=0,
        users_with_birthday=0,
        manual_birthdays=0,
        sent_reminders=0,
    )

    # 2 active chats + 1 inactive chat
    await repo.upsert_chat(-1001000000001, "Активний 1")
    await repo.upsert_chat(-1001000000002, "Активний 2")
    await repo.upsert_chat(-1001000000003, "Неактивний")
    await repo.set_chat_active(-1001000000003, False)

    # 3 unique users: 2 with birthday, 1 without
    await repo.upsert_user(5000000001, "u1", "Юзер 1")
    await repo.update_user_birthday(5000000001, 15, 3, 1995)

    await repo.upsert_user(5000000002, "u2", "Юзер 2")
    await repo.update_user_birthday(5000000002, 29, 2, None)

    await repo.upsert_user(5000000003, "u3", "Юзер 3")

    # 1 manual birthday
    await repo.create_manual_birthday(
        chat_id=-1001000000001,
        name="Колега",
        username=None,
        birth_day=10,
        birth_month=10,
        birth_year=None,
        wishlist=None,
        created_by=5000000001,
    )

    # 2 unique sent reminders (+ 1 duplicate that must not double-count)
    await repo.mark_reminder_sent(5000000001, "user:5000000002", 7, 2026)
    await repo.mark_reminder_sent(5000000001, "user:5000000002", 7, 2026)
    await repo.mark_reminder_sent(5000000001, "user:5000000002", 0, 2026)

    stats = await repo.get_bot_stats()
    assert stats == BotStats(
        active_chats=2,
        total_users=3,
        users_with_birthday=2,
        manual_birthdays=1,
        sent_reminders=2,
    )

    rendered = format_bot_stats_text(stats, backend_name=repo.backend_name)
    assert "Активні чати:</b> 2" in rendered
    assert "Унікальні користувачі:</b> 3" in rendered
    assert "Із заповненою датою ДН:</b> 2 (67%)" in rendered
    assert "Надіслано нагадувань:</b> 2" in rendered
