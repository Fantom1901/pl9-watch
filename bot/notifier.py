"""Push notification delivery."""
from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

logger = logging.getLogger(__name__)


class Notifier:
    """Sends diff notifications to subscribed users."""

    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    async def send(self, *, user_id: int, text: str) -> None:
        """Send a single notification, swallowing delivery errors."""
        try:
            await self._bot.send_message(chat_id=user_id, text=text)
        except TelegramAPIError as exc:
            logger.warning("Failed to send notification to %s: %s", user_id, exc)
