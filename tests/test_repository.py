import pytest
import pytest_asyncio

from bot.db import Database, Repository


@pytest_asyncio.fixture
async def repo() -> Repository:
    db = Database(":memory:")
    await db.connect()
    yield Repository(db)
    await db.close()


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
async def test_sent_reminders_idempotency(repo: Repository) -> None:
    first = await repo.mark_reminder_sent(100, "user:200", 3, 2026)
    second = await repo.mark_reminder_sent(100, "user:200", 3, 2026)
    assert first is True
    assert second is False
    assert await repo.has_reminder_been_sent(100, "user:200", 3, 2026) is True
