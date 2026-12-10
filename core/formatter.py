"""HTML rendering helpers for the day screen and push notifications.

All strings produced here are ready to be sent with ``parse_mode=HTML``.
"""
from __future__ import annotations

import html
from datetime import date, datetime

from core.models import Bell, LessonChange, LessonSnapshot

WEEKDAYS_FULL: tuple[str, ...] = (
    "Понедельник",
    "Вторник",
    "Среда",
    "Четверг",
    "Пятница",
    "Суббота",
    "Воскресенье",
)

WEEKDAYS_SHORT: tuple[str, ...] = (
    "Пн",
    "Вт",
    "Ср",
    "Чт",
    "Пт",
    "Сб",
    "Вс",
)

SUBGROUP_LABELS: dict[int, str] = {
    0: "Все",
    1: "1 подгр.",
    2: "2 подгр.",
}

SUNDAY = 6


def subgroup_label(subgroup: int) -> str:
    """Human readable subgroup label."""
    return SUBGROUP_LABELS.get(subgroup, f"{subgroup} подгр.")


def format_room(room: str) -> str:
    """Render a room, avoiding empty ``()`` for blank rooms."""
    cleaned = room.strip()
    if not cleaned:
        return "🚪 ауд. не указана"
    return f"🚪 ауд. {html.escape(cleaned)}"


def _describe(snapshot: LessonSnapshot) -> str:
    return (
        f"{html.escape(snapshot.subject)} · "
        f"{html.escape(snapshot.teacher)} · "
        f"ауд. {html.escape(snapshot.room) if snapshot.room else 'не указана'}"
    )


def _time_range(bells: dict[int, Bell], lesson: int) -> str | None:
    bell = bells.get(lesson)
    if bell is None:
        return None
    return f"{bell.start}–{bell.end}"


def format_day_screen(
    *,
    group: str,
    subgroup: int,
    day: date,
    lessons: list[LessonSnapshot],
    bells: dict[int, Bell],
    is_today: bool,
    last_parse_at: datetime | None,
) -> str:
    """Render the day schedule screen."""
    header = f"🗓 <b>{WEEKDAYS_FULL[day.weekday()]}, {day.strftime('%d.%m.%Y')}</b>"
    if is_today:
        header += " · (Сегодня)"

    lines: list[str] = [
        header,
        f"👥 Группа: <b>{html.escape(group)}</b> · Подгруппа: <b>{subgroup_label(subgroup)}</b>",
        "",
    ]

    if not lessons:
        if day.weekday() == SUNDAY:
            lines.append("🎉 Выходной — занятий нет.")
        else:
            lines.append("На этот день занятий нет.")
    else:
        for lesson in sorted(lessons, key=lambda item: (item.lesson, item.subgroup)):
            time_range = _time_range(bells, lesson.lesson) or "время не указано"
            subgroup_suffix = "" if lesson.subgroup == 0 else f" · {subgroup_label(lesson.subgroup)}"
            warn = " ⚠️" if lesson.highlighted else ""
            lines.append(f"<b>{lesson.lesson} урок</b> · {time_range}{subgroup_suffix}{warn}")
            lines.append(f"📚 {html.escape(lesson.subject)}")
            lines.append(f"👤 {html.escape(lesson.teacher)}")
            lines.append(format_room(lesson.room))
            lines.append("")

    updated = last_parse_at.strftime("%d.%m.%Y %H:%M") if last_parse_at else "—"
    lines.append(f"🕓 Обновлено: {updated}")
    return "\n".join(lines).rstrip()


def format_change_notification(
    *,
    group: str,
    subgroup: int,
    day: date,
    changes: list[LessonChange],
    bells: dict[int, Bell],
    filename: str,
) -> str:
    """Render a ``Было → Стало`` push notification for a single date."""
    lines: list[str] = [
        "🔔 <b>Изменения в расписании</b>",
        f"👥 <b>{html.escape(group)}</b> · 📅 {WEEKDAYS_SHORT[day.weekday()]}, {day.strftime('%d.%m.%Y')}",
    ]
    if filename:
        lines.append(f"🗂 {html.escape(filename)}")
    lines.append("")

    for change in changes:
        time_range = _time_range(bells, change.lesson)
        time_suffix = f" ({time_range})" if time_range else ""
        subgroup_suffix = "" if change.subgroup == 0 else f" · {subgroup_label(change.subgroup)}"

        if change.kind == "removed":
            lines.append(f"❌ <b>{change.lesson} урок</b>{time_suffix}{subgroup_suffix}")
            if change.old is not None:
                lines.append(f"    Было: {_describe(change.old)}")
        elif change.kind == "added":
            lines.append(f"➕ <b>{change.lesson} урок</b>{time_suffix}{subgroup_suffix}")
            if change.new is not None:
                lines.append(f"    Стало: {_describe(change.new)}")
        else:
            icon = "🚪" if change.changed_fields == ("room",) else "🔄"
            lines.append(f"{icon} <b>{change.lesson} урок</b>{time_suffix}{subgroup_suffix}")
            if change.old is not None:
                lines.append(f"    Было: {_describe(change.old)}")
            if change.new is not None:
                lines.append(f"    Стало: {_describe(change.new)}")
        lines.append("")

    return "\n".join(lines).rstrip()


def format_settings_screen(
    *,
    groups_count: int,
    page: int,
    total_pages: int,
    subgroup: int,
    active_group: str | None,
    error: str | None = None,
) -> str:
    """Render the group / subgroup settings screen."""
    lines: list[str] = ["⚙️ <b>Настройки группы</b>", ""]
    if error:
        lines.append(error)
        lines.append("")

    current = html.escape(active_group) if active_group else "не выбрана"
    lines.append(f"Текущая группа: <b>{current}</b>")
    lines.append(f"Подгруппа: <b>{subgroup_label(subgroup)}</b>")
    lines.append("")
    lines.append(
        "Выберите группу кнопкой ниже или просто напишите её название в чат "
        "(например, <code>ИС 24-01-1</code> — поиск без учёта регистра)."
    )
    lines.append("")
    lines.append(f"Всего групп: {groups_count} · Страница {page + 1}/{total_pages}")
    return "\n".join(lines).rstrip()
