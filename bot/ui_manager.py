"""Single Message UI controller.

Every screen is rendered into one "main" message per user. All button presses
edit that message in place; if it can no longer be edited (deleted or older than
48 hours) a fresh message is sent and the old one is removed.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup

from bot import keyboards
from core.diff_engine import filter_for_subgroup
from core.formatter import format_day_screen, format_settings_screen
from database.repository import Repository

logger = logging.getLogger(__name__)


def week_start_of(day: date) -> date:
    """Monday of the week containing ``day``."""
    return day - timedelta(days=day.weekday())


class UIManager:
    """Owns the lifecycle of the single main interface message."""

    def __init__(self, bot: Bot, repo: Repository, timezone: str) -> None:
        self._bot = bot
        self._repo = repo
        self._tz = ZoneInfo(timezone)

    # -------------------------------------------------------------- utilities

    def today(self) -> date:
        """Current date in the configured timezone."""
        return datetime.now(self._tz).date()

    def today_index(self) -> int:
        """Weekday index (0=Monday .. 6=Sunday) of "today"."""
        return self.today().weekday()

    # ------------------------------------------------------- message lifecycle

    async def render(
        self,
        *,
        chat_id: int,
        user_id: int,
        text: str,
        reply_markup: InlineKeyboardMarkup,
    ) -> int:
        """Edit the main message or recreate it, returning its id."""
        user = await self._repo.get_user(user_id)
        message_id = user.main_message_id if user is not None else None

        if message_id is not None:
            try:
                await self._bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=text,
                    reply_markup=reply_markup,
                )
                return message_id
            except TelegramBadRequest as exc:
                if "message is not modified" in str(exc).lower():
                    return message_id
                logger.info("Recreating main message for %s: %s", user_id, exc)
            except TelegramAPIError as exc:
                logger.warning("Failed to edit main message for %s: %s", user_id, exc)

        sent = await self._bot.send_message(
            chat_id=chat_id, text=text, reply_markup=reply_markup
        )
        if message_id is not None and message_id != sent.message_id:
            try:
                await self._bot.delete_message(chat_id=chat_id, message_id=message_id)
            except TelegramAPIError:
                pass
        await self._repo.set_main_message_id(user_id, sent.message_id)
        return sent.message_id

    # ------------------------------------------------------------------ screens

    async def show_schedule(self, *, chat_id: int, user_id: int) -> int:
        """Render the day screen for the user's current group/day."""
        user = await self._repo.get_user(user_id)
        if user is None or not user.group_name:
            # No group yet -> onboarding through the settings screen.
            return await self.show_settings(chat_id=chat_id, user_id=user_id, page=0)

        today = self.today()
        view_date = week_start_of(today) + timedelta(days=user.view_day)
        is_today = view_date == today

        lessons = await self._repo.get_lessons(view_date.isoformat(), user.group_name)
        lessons = filter_for_subgroup(lessons, user.subgroup)
        bells = await self._repo.get_bells_map()
        last_parse_at = await self._repo.get_last_parse_at()

        text = format_day_screen(
            group=user.group_name,
            subgroup=user.subgroup,
            day=view_date,
            lessons=lessons,
            bells=bells,
            is_today=is_today,
            last_parse_at=last_parse_at,
        )
        await self._repo.set_screen(user_id, "schedule")
        return await self.render(
            chat_id=chat_id,
            user_id=user_id,
            text=text,
            reply_markup=keyboards.build_day_keyboard(is_today=is_today),
        )

    async def show_settings(
        self,
        *,
        chat_id: int,
        user_id: int,
        page: int,
        error: str | None = None,
    ) -> int:
        """Render the group/subgroup settings screen."""
        user = await self._repo.get_user(user_id)
        groups = await self._repo.get_groups()
        total_pages = max(1, (len(groups) + keyboards.GROUPS_PER_PAGE - 1) // keyboards.GROUPS_PER_PAGE)
        page = max(0, min(page, total_pages - 1))

        subgroup = user.subgroup if user is not None else 0
        active_group = user.group_name if user is not None else None

        text = format_settings_screen(
            groups_count=len(groups),
            page=page,
            total_pages=total_pages,
            subgroup=subgroup,
            active_group=active_group,
            error=error,
        )
        await self._repo.set_screen(user_id, "settings")
        await self._repo.set_settings_page(user_id, page)
        return await self.render(
            chat_id=chat_id,
            user_id=user_id,
            text=text,
            reply_markup=keyboards.build_settings_keyboard(
                groups=groups,
                page=page,
                total_pages=total_pages,
                subgroup=subgroup,
                active_group=active_group,
            ),
        )
