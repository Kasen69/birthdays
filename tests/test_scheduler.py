from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import pytest
import pytest_asyncio
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

from bot.db import Database, Repository
from bot.services.scheduler import ReminderScheduler


@dataclass
class SentMessage:
    chat_id: int
    text: str
    reply_markup: Any


class FakeBot:
    def __init__(self, blocked_users: set[int] | None = None) -> None:
        self.sent: list[SentMessage] = []
        self.blocked_users = blocked_users or set()

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: Any = None,
        disable_web_page_preview: bool = False,
    ) -> None:
        if chat_id in self.blocked_users:
            raise TelegramForbiddenError(
                method=SendMessage(chat_id=chat_id, text=text),
                message="Forbidden: bot was blocked by the user",
            )
        self.sent.append(SentMessage(chat_id=chat_id, text=text, reply_markup=reply_markup))


@pytest_asyncio.fixture
async def repo() -> Repository:
    db = Database(":memory:")
    await db.connect()
    yield Repository(db)
    await db.close()


@pytest.mark.asyncio
async def test_grouping_shared_chats_self_exclusion_wishlist_and_idempotency(
    repo: Repository,
) -> None:
    # Two chats sharing recipient (1) and celebrant (2)
    await repo.upsert_chat(-1001, "Робота", reminder_days="7,3,1,0", reminder_hour=9)
    await repo.upsert_chat(-1002, "Друзі", reminder_days="7,3,1,0", reminder_hour=9)

    await repo.upsert_user(1, "recipient", "Іван")
    await repo.upsert_user(2, "birthday_girl", "Олена")
    await repo.update_user_birthday(2, 10, 5, 1995)
    await repo.update_user_wishlist(2, "Кавоварка або сертифікат")

    for chat_id in (-1001, -1002):
        await repo.add_chat_member(chat_id, 1)
        await repo.add_chat_member(chat_id, 2)

    bot = FakeBot()
    scheduler = ReminderScheduler(bot=bot, repo=repo)  # type: ignore[arg-type]

    # 7 days before May 10 = May 3, 2026 at 08:30 Kyiv (05:30 UTC in summer/EEST UTC+3) -> before 09:00
    before_hour = datetime(2026, 5, 3, 5, 30, tzinfo=timezone.utc)
    assert await scheduler.run_once(now_utc=before_hour) == 0
    assert len(bot.sent) == 0

    # May 3, 2026 at 09:05 Kyiv (06:05 UTC) -> due!
    at_hour = datetime(2026, 5, 3, 6, 5, tzinfo=timezone.utc)
    sent_count = await scheduler.run_once(now_utc=at_hour)
    assert sent_count == 1
    assert len(bot.sent) == 1

    msg = bot.sent[0]
    assert msg.chat_id == 1  # Celebrant (2) did NOT receive self-reminder
    assert "Олена" in msg.text
    assert "31 рік" in msg.text
    assert "Робота" in msg.text and "Друзі" in msg.text  # Grouped into 1 message
    assert "Кавоварка або сертифікат" in msg.text  # Wishlist included on day 7
    assert msg.reply_markup is None  # Greeting button only on day 0

    # Second run (simulating container restart) -> idempotent, zero duplicates!
    assert await scheduler.run_once(now_utc=at_hour) == 0
    assert len(bot.sent) == 1


@pytest.mark.asyncio
async def test_day_0_greeting_button_and_no_wishlist(repo: Repository) -> None:
    await repo.upsert_chat(-1001, "Команда", reminder_days="0", reminder_hour=9)
    await repo.upsert_user(1, "alice", "Аліса")
    await repo.upsert_user(2, "bob_ua", "Боб")
    await repo.update_user_birthday(2, 10, 5, 2004)
    await repo.update_user_wishlist(2, "Секретний вішліст")

    await repo.add_chat_member(-1001, 1)
    await repo.add_chat_member(-1001, 2)

    bot = FakeBot()
    scheduler = ReminderScheduler(bot=bot, repo=repo)  # type: ignore[arg-type]

    # Day 0: May 10, 2026 at 09:00 Kyiv (06:00 UTC)
    sent_count = await scheduler.run_once(
        now_utc=datetime(2026, 5, 10, 6, 0, tzinfo=timezone.utc)
    )
    assert sent_count == 1
    msg = bot.sent[0]
    assert "22 роки" in msg.text
    assert "Секретний вішліст" not in msg.text  # Wishlist only for 7 and 3 days
    assert msg.reply_markup is not None
    btn = msg.reply_markup.inline_keyboard[0][0]
    assert btn.text == "💌 Написати привітання"
    assert btn.url == "https://t.me/bob_ua"


@pytest.mark.asyncio
async def test_day_0_greeting_button_fallback_to_user_id(repo: Repository) -> None:
    await repo.upsert_chat(-1001, "Сім'я", reminder_days="0", reminder_hour=9)
    await repo.upsert_user(1, "recipient", "Мама")
    await repo.upsert_user(2, None, "Тарас")  # No @username, only user_id
    await repo.update_user_birthday(2, 10, 5, None)
    await repo.add_chat_member(-1001, 1)
    await repo.add_chat_member(-1001, 2)

    bot = FakeBot()
    scheduler = ReminderScheduler(bot=bot, repo=repo)  # type: ignore[arg-type]

    sent_count = await scheduler.run_once(
        now_utc=datetime(2026, 5, 10, 6, 0, tzinfo=timezone.utc)
    )
    assert sent_count == 1
    btn = bot.sent[0].reply_markup.inline_keyboard[0][0]
    assert btn.url == "tg://user?id=2"


@pytest.mark.asyncio
async def test_blocked_user_marked_is_blocked(repo: Repository) -> None:
    await repo.upsert_chat(-1001, "Чат", reminder_days="1", reminder_hour=9)
    await repo.upsert_user(1, "blocked_user", "Блокований")
    await repo.upsert_user(2, "celebrant", "Іменинник")
    await repo.update_user_birthday(2, 10, 5, None)
    await repo.add_chat_member(-1001, 1)
    await repo.add_chat_member(-1001, 2)

    bot = FakeBot(blocked_users={1})
    scheduler = ReminderScheduler(bot=bot, repo=repo)  # type: ignore[arg-type]

    sent_count = await scheduler.run_once(
        now_utc=datetime(2026, 5, 9, 6, 0, tzinfo=timezone.utc)
    )
    assert sent_count == 0
    user1 = await repo.get_user(1)
    assert user1 is not None and user1.is_blocked is True
