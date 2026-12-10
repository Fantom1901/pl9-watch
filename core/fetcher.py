"""Asynchronous HTTP client for the schedule API.

Responsibilities:

* Fetch the JSON payload with ``aiohttp`` (gzip support and strict timeouts).
* Validate the payload against :class:`~core.models.ScheduleResponse`.
* Compute a stable SHA-256 hash of the lessons list so the caller can skip
  identical responses.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging

import aiohttp
from pydantic import ValidationError

from core.models import Lesson, ScheduleResponse

logger = logging.getLogger(__name__)


class FetchError(RuntimeError):
    """Raised when the schedule API cannot be fetched or parsed."""


class ScheduleFetcher:
    """Thin wrapper around an ``aiohttp.ClientSession``."""

    def __init__(self, api_url: str, timeout: int = 30) -> None:
        self._api_url = api_url
        self._timeout = aiohttp.ClientTimeout(
            total=timeout,
            connect=min(timeout, 10),
        )

    async def fetch(self, session: aiohttp.ClientSession) -> ScheduleResponse:
        """Download and validate the schedule payload.

        Raises:
            FetchError: on any network, HTTP or validation problem.
        """
        headers = {
            "Accept": "application/json",
            # gzip is requested explicitly; the server sends ~35 KB instead of ~450 KB.
            "Accept-Encoding": "gzip, deflate",
            "User-Agent": "pl9-watch-bot/1.0",
        }
        try:
            async with session.get(
                self._api_url,
                headers=headers,
                timeout=self._timeout,
            ) as response:
                response.raise_for_status()
                payload = await response.json(content_type=None)
        except asyncio.TimeoutError as exc:
            raise FetchError("Request to the schedule API timed out") from exc
        except aiohttp.ClientError as exc:
            raise FetchError(f"HTTP error while fetching the schedule: {exc}") from exc
        except (ValueError, json.JSONDecodeError) as exc:
            raise FetchError(f"Invalid JSON received from the schedule API: {exc}") from exc

        try:
            return ScheduleResponse.model_validate(payload)
        except ValidationError as exc:
            raise FetchError(f"Schedule payload failed validation: {exc}") from exc

    @staticmethod
    def compute_hash(lessons: list[Lesson]) -> str:
        """Return a stable SHA-256 hash of the lessons list.

        The lessons are serialised with a deterministic key order and sorted by
        their slot identity so that reordering the JSON array does not change
        the hash.
        """
        serialised = [
            {
                "day": lesson.day,
                "lesson": lesson.lesson,
                "group": lesson.group,
                "subject": lesson.subject,
                "teacher": lesson.teacher,
                "room": lesson.room,
                "subgroup": lesson.subgroup,
                "highlighted": lesson.highlighted,
            }
            for lesson in sorted(
                lessons,
                key=lambda item: (
                    item.group,
                    item.day,
                    item.lesson,
                    item.subgroup,
                    item.subject,
                    item.teacher,
                    item.room,
                ),
            )
        ]
        raw = json.dumps(serialised, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
