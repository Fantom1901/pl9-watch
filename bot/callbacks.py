"""``CallbackData`` factories.

Only numeric values (never Cyrillic group names) are packed into callback data
so that the 64-byte Telegram limit is never exceeded.
"""
from __future__ import annotations

from aiogram.filters.callback_data import CallbackData


class NavCb(CallbackData, prefix="nav"):
    """Day navigation and screen switching.

    ``action`` is one of ``prev`` | ``next`` | ``today`` | ``refresh`` |
    ``settings`` | ``schedule``.
    """

    action: str


class GroupPageCb(CallbackData, prefix="gp"):
    """Group list pagination."""

    page: int


class SelectGroupCb(CallbackData, prefix="sg"):
    """Select a group by its numeric index in the sorted list."""

    idx: int


class SubgroupCb(CallbackData, prefix="sub"):
    """Select the active subgroup (0 = all, 1, 2)."""

    value: int
