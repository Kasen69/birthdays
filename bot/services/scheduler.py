from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardMarkup

from bot.db.repository import ALLOWED_REMINDER_DAYS, BirthdayEntry, Repository
from bot.keyboards.inline import build_greeting_keyboard
from bot.services.dates import get_zoneinfo, next_birthday
from bot.services.formatting import format_reminder_text

logger = logging.getLogger(__name__)


@dataclass
class _ReminderCandidate:
    recipient_id: int
    target_key: str
    days_before: int
    sent_year: int
    entry: BirthdayEntry
    chat_titles: list[str] = field(default_factory=list)
    due: bool = False


class ReminderScheduler:
    """
    Background scheduler that sends DM-only birthday reminders.
    - Respects per-chat timezone, reminder_hour, and enabled intervals (7, 3, 1, 0).
    - Never reminds a user about their own birthday.
    - Deduplicates and groups multiple shared chats into one message.
    - Includes wishlist only on 7-day and 3-day reminders.
    - Adds '💌 Написати привітання' button on day 0 when username or user_id is available.
    - Guarantees idempotency across container restarts via `sent_reminders`.
    """

    def __init__(
        self,
        bot: Bot,
        repo: Repository,
        *,
        poll_seconds: int = 60,
    ) -> None:
        self.bot = bot
        self.repo = repo
        self.poll_seconds = max(10, poll_seconds)
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="birthday-reminder-scheduler")
        logger.info("Reminder scheduler started (poll interval: %ss)", self.poll_seconds)

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("Reminder scheduler stopped")

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                sent = await self.run_once()
                if sent:
                    logger.info("Reminder tick completed: sent %d reminder(s)", sent)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Unexpected error during reminder scheduler tick")

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_seconds)
            except asyncio.TimeoutError:
                continue

    async def run_once(self, now_utc: datetime | None = None) -> int:
        current_utc = now_utc or datetime.now(timezone.utc)
        active_chats = await self.repo.get_active_chats()
        if not active_chats:
            return 0

        candidates: dict[tuple[int, str, int, int], _ReminderCandidate] = {}

        for chat in active_chats:
            local_now = current_utc.astimezone(get_zoneinfo(chat.timezone))
            local_today = local_now.date()
            chat_is_due = local_now.hour >= chat.reminder_hour
            enabled_days = set(chat.reminder_days_list)

            subscribers = await self.repo.get_chat_subscribers(chat.chat_id)
            if not subscribers:
                continue

            entries = await self.repo.get_chat_birthdays(chat.chat_id)
            if not entries:
                continue

            for subscriber in subscribers:
                sub_username_lower = (
                    subscriber.username.lower() if subscriber.username else None
                )
                for entry in entries:
                    # Celebrant never receives reminders about their own birthday
                    if entry.user_id is not None and entry.user_id == subscriber.user_id:
                        continue
                    if (
                        entry.username
                        and sub_username_lower
                        and entry.username.lower() == sub_username_lower
                    ):
                        continue

                    bday_date, days_until = next_birthday(
                        entry.birth_day, entry.birth_month, local_today
                    )
                    if days_until not in ALLOWED_REMINDER_DAYS:
                        continue

                    sent_year = bday_date.year
                    key = (subscriber.user_id, entry.target_key, days_until, sent_year)
                    is_chat_triggering = chat_is_due and (days_until in enabled_days)

                    candidate = candidates.get(key)
                    if candidate is None:
                        candidates[key] = _ReminderCandidate(
                            recipient_id=subscriber.user_id,
                            target_key=entry.target_key,
                            days_before=days_until,
                            sent_year=sent_year,
                            entry=entry,
                            chat_titles=[chat.title],
                            due=is_chat_triggering,
                        )
                    else:
                        if chat.title not in candidate.chat_titles:
                            candidate.chat_titles.append(chat.title)
                        if is_chat_triggering:
                            candidate.due = True
                        # Prefer richer metadata if merging manual entries across chats
                        if candidate.entry.is_manual and not entry.is_manual:
                            candidate.entry = entry
                        else:
                            if not candidate.entry.wishlist and entry.wishlist:
                                candidate.entry.wishlist = entry.wishlist
                            if candidate.entry.birth_year is None and entry.birth_year is not None:
                                candidate.entry.birth_year = entry.birth_year
                            if not candidate.entry.username and entry.username:
                                candidate.entry.username = entry.username

        due_candidates = [c for c in candidates.values() if c.due]
        if not due_candidates:
            return 0

        years = {c.sent_year for c in due_candidates}
        already_sent = await self.repo.get_sent_reminders_for_years(years)

        sent_count = 0
        for candidate in due_candidates:
            dedup_key = (
                candidate.recipient_id,
                candidate.target_key,
                candidate.days_before,
                candidate.sent_year,
            )
            if dedup_key in already_sent:
                continue

            text = format_reminder_text(
                entry=candidate.entry,
                days_before=candidate.days_before,
                celebration_year=candidate.sent_year,
                chat_titles=candidate.chat_titles,
            )
            reply_markup = (
                build_greeting_keyboard(
                    username=candidate.entry.username,
                    user_id=candidate.entry.user_id,
                )
                if candidate.days_before == 0
                else None
            )

            delivered = await self._send_dm(
                recipient_id=candidate.recipient_id,
                text=text,
                reply_markup=reply_markup,
            )
            if delivered:
                await self.repo.mark_reminder_sent(
                    recipient_id=candidate.recipient_id,
                    target_key=candidate.target_key,
                    days_before=candidate.days_before,
                    sent_year=candidate.sent_year,
                )
                already_sent.add(dedup_key)
                sent_count += 1

        return sent_count

    async def _send_dm(
        self,
        *,
        recipient_id: int,
        text: str,
        reply_markup: InlineKeyboardMarkup | None,
    ) -> bool:
        try:
            await self.bot.send_message(
                chat_id=recipient_id,
                text=text,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
            return True
        except TelegramForbiddenError:
            logger.info(
                "User %s blocked the bot or deactivated account; marking is_blocked=1",
                recipient_id,
            )
            await self.repo.set_user_blocked(recipient_id, True)
            return False
        except TelegramBadRequest as exc:
            # Handle privacy-restricted tg://user?id=... inline button gracefully
            if reply_markup is not None and "BUTTON_USER_PRIVACY_RESTRICTED" in str(exc):
                try:
                    await self.bot.send_message(
                        chat_id=recipient_id,
                        text=text,
                        disable_web_page_preview=True,
                    )
                    return True
                except TelegramForbiddenError:
                    await self.repo.set_user_blocked(recipient_id, True)
                    return False
                except TelegramAPIError as retry_exc:
                    logger.warning(
                        "Failed retry without greeting button for user %s: %s",
                        recipient_id,
                        retry_exc,
                    )
                    return False
            logger.warning(
                "TelegramBadRequest while sending reminder to user %s: %s",
                recipient_id,
                exc,
            )
            return False
        except TelegramAPIError as exc:
            logger.warning(
                "Transient TelegramAPIError while sending reminder to user %s: %s",
                recipient_id,
                exc,
            )
            return False
