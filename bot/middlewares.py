from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User

logger = logging.getLogger(__name__)


class AllowListMiddleware(BaseMiddleware):
    """Пропускает события только от пользователей из allowed_user_ids."""

    def __init__(self, allowed_user_ids: list[int]) -> None:
        self.allowed_ids: set[int] = set(allowed_user_ids)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        # Если список пуст — ограничение отключено
        if not self.allowed_ids:
            return await handler(event, data)

        user: User | None = data.get("event_from_user")
        if user is None or user.id not in self.allowed_ids:
            logger.warning(
                "Отклонён доступ для неавторизованного пользователя: id=%s",
                user.id if user else "unknown",
            )
            return None

        return await handler(event, data)
