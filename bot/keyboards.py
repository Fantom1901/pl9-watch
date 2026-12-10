"""Inline keyboard builders."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.callbacks import GroupPageCb, NavCb, SelectGroupCb, SubgroupCb
from core.formatter import subgroup_label

GROUPS_PER_PAGE = 10
GROUPS_PER_ROW = 2


def build_day_keyboard(*, is_today: bool) -> InlineKeyboardMarkup:
    """Keyboard for the day schedule screen."""
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text="◀️ Пред. день", callback_data=NavCb(action="prev").pack()),
            InlineKeyboardButton(text="🔄 Обновить", callback_data=NavCb(action="refresh").pack()),
            InlineKeyboardButton(text="След. день ▶️", callback_data=NavCb(action="next").pack()),
        ]
    ]
    if not is_today:
        rows.append(
            [
                InlineKeyboardButton(
                    text="📍 Сегодня", callback_data=NavCb(action="today").pack()
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="⚙️ Группа / Подгруппа",
                callback_data=NavCb(action="settings").pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_settings_keyboard(
    *,
    groups: list[str],
    page: int,
    total_pages: int,
    subgroup: int,
    active_group: str | None,
) -> InlineKeyboardMarkup:
    """Keyboard for the settings screen: paginated group grid + subgroup row."""
    rows: list[list[InlineKeyboardButton]] = []

    start = page * GROUPS_PER_PAGE
    page_groups = groups[start : start + GROUPS_PER_PAGE]
    for row_start in range(0, len(page_groups), GROUPS_PER_ROW):
        row: list[InlineKeyboardButton] = []
        for offset, name in enumerate(page_groups[row_start : row_start + GROUPS_PER_ROW]):
            index = start + row_start + offset
            mark = "✅ " if name == active_group else ""
            row.append(
                InlineKeyboardButton(
                    text=f"{mark}{name}",
                    callback_data=SelectGroupCb(idx=index).pack(),
                )
            )
        rows.append(row)

    if total_pages > 1:
        rows.append(
            [
                InlineKeyboardButton(
                    text="⬅️",
                    callback_data=GroupPageCb(page=(page - 1) % total_pages).pack(),
                ),
                InlineKeyboardButton(
                    text=f"Стр. {page + 1}/{total_pages}",
                    callback_data=GroupPageCb(page=page).pack(),
                ),
                InlineKeyboardButton(
                    text="➡️",
                    callback_data=GroupPageCb(page=(page + 1) % total_pages).pack(),
                ),
            ]
        )

    subgroup_row: list[InlineKeyboardButton] = []
    for value in (0, 1, 2):
        mark = "✅ " if subgroup == value else ""
        subgroup_row.append(
            InlineKeyboardButton(
                text=f"{mark}{subgroup_label(value)}",
                callback_data=SubgroupCb(value=value).pack(),
            )
        )
    rows.append(subgroup_row)

    rows.append(
        [
            InlineKeyboardButton(
                text="⬅️ К расписанию", callback_data=NavCb(action="schedule").pack()
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)
