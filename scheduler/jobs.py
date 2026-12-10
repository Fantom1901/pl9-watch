"""Background parsing orchestrator.

One cycle is: ``fetch -> validate -> hash -> diff -> notify -> persist ->
refresh open screens``.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import aiohttp

from bot.notifier import Notifier
from bot.ui_manager import UIManager, week_start_of
from config import Settings
from core.diff_engine import DiffEngine
from core.fetcher import FetchError, ScheduleFetcher
from core.formatter import format_change_notification
from core.models import Bell, Lesson, LessonSnapshot
from database.repository import (
    META_FILENAME,
    META_LAST_PARSE_AT,
    META_LESSONS_COUNT,
    META_LESSONS_HASH,
    META_WEEK_START,
    Repository,
)

logger = logging.getLogger(__name__)


def _to_snapshot(lesson: Lesson) -> LessonSnapshot:
    return LessonSnapshot(
        lesson=lesson.lesson,
        subgroup=lesson.subgroup,
        subject=lesson.subject,
        teacher=lesson.teacher,
        room=lesson.room,
        highlighted=lesson.highlighted,
    )


def _build_snapshot_rows(
    lessons: list[Lesson], week_start: date
) -> list[tuple]:
    rows: list[tuple] = []
    for lesson in lessons:
        lesson_date = week_start + timedelta(days=lesson.day)
        rows.append(
            (
                lesson_date.isoformat(),
                lesson.group,
                lesson.lesson,
                lesson.subgroup,
                lesson.subject,
                lesson.teacher,
                lesson.room,
                int(lesson.highlighted),
            )
        )
    return rows


async def _has_baseline(repo: Repository, today: date) -> bool:
    """Whether the stored snapshot week already covers ``today``."""
    raw = await repo.get_meta(META_WEEK_START)
    if not raw:
        return False
    try:
        previous_week = date.fromisoformat(raw)
    except ValueError:
        return False
    return previous_week <= today <= previous_week + timedelta(days=6)


async def run_parse_cycle(
    *,
    repo: Repository,
    ui_manager: UIManager,
    notifier: Notifier,
    settings: Settings,
) -> None:
    """Execute a single parse/diff/notify/save cycle."""
    fetcher = ScheduleFetcher(settings.api_url, settings.fetch_timeout)

    try:
        async with aiohttp.ClientSession() as session:
            response = await fetcher.fetch(session)
    except FetchError as exc:
        logger.warning("Schedule fetch failed: %s", exc)
        return

    # --- sanity checks against a broken college-side parser -----------------
    if response.is_example:
        logger.warning("Received an example schedule (isExample=True); skipping cycle.")
        return

    if not response.lessons:
        logger.warning("Received an empty lessons list; skipping cycle.")
        return

    new_count = len(response.lessons)
    previous_count = await repo.get_lessons_count()
    if previous_count and new_count < previous_count * (1 - settings.lessons_drop_threshold):
        logger.warning(
            "Lessons count dropped from %d to %d (>%.0f%%); skipping cycle.",
            previous_count,
            new_count,
            settings.lessons_drop_threshold * 100,
        )
        return

    tz = ZoneInfo(settings.timezone)
    now = datetime.now(tz)
    today = now.date()
    today_iso = today.isoformat()
    try:
        week_start = date.fromisoformat(response.week_start)
    except ValueError:
        logger.warning("Invalid weekStart %r; skipping cycle.", response.week_start)
        return

    # Record freshness even when the content did not change, so the UI's
    # "Обновлено" timestamp reflects the latest successful poll.
    await repo.set_meta(META_LAST_PARSE_AT, now.isoformat())
    await repo.set_meta(META_FILENAME, response.filename)

    # --- deduplication by hash ---------------------------------------------
    new_hash = fetcher.compute_hash(response.lessons)
    if new_hash == await repo.get_meta(META_LESSONS_HASH):
        logger.info("Schedule is unchanged (hash match); skipping cycle.")
        return

    # A diff only makes sense when we already hold a snapshot for the week that
    # contains "today". On the very first run, or right after a week rollover,
    # every lesson would look newly added; in that case we silently establish
    # the baseline without spamming notifications.
    baseline = await _has_baseline(repo, today)

    subscribed_groups = await repo.get_subscribed_groups()

    if baseline:
        # --- collect old snapshots for today (before overwriting) -----------
        old_today: dict[str, list[LessonSnapshot]] = {}
        for group in subscribed_groups:
            old_today[group] = await repo.get_snapshot(today_iso, group)

        # --- build new snapshots for today ----------------------------------
        new_today: dict[str, list[LessonSnapshot]] = {}
        for lesson in response.lessons:
            if week_start + timedelta(days=lesson.day) == today:
                new_today.setdefault(lesson.group, []).append(_to_snapshot(lesson))

        bells_map: dict[int, Bell] = {bell.lesson: bell for bell in response.bells}

        # --- diff + notify per user ----------------------------------------
        for group in subscribed_groups:
            users = await repo.get_users_by_group(group)
            old_lessons = old_today.get(group, [])
            new_lessons = new_today.get(group, [])
            for user in users:
                changes = DiffEngine.diff(old_lessons, new_lessons, user.subgroup)
                if not changes:
                    continue
                text = format_change_notification(
                    group=group,
                    subgroup=user.subgroup,
                    day=today,
                    changes=changes,
                    bells=bells_map,
                    filename=response.filename,
                )
                await notifier.send(user_id=user.user_id, text=text)
    else:
        logger.info(
            "No baseline snapshot for %s yet; establishing it silently.", today_iso
        )

    # --- persist the new state ---------------------------------------------
    await repo.replace_bells(response.bells)
    await repo.replace_groups(response.groups)
    await repo.replace_snapshots(_build_snapshot_rows(response.lessons, week_start))
    await repo.set_meta(META_LESSONS_HASH, new_hash)
    await repo.set_meta(META_LESSONS_COUNT, str(new_count))
    await repo.set_meta(META_WEEK_START, week_start.isoformat())
    logger.info(
        "Schedule saved: %d lessons, %d groups, %d bells.",
        new_count,
        len(response.groups),
        len(response.bells),
    )

    # --- refresh the open screens that show today ---------------------------
    for group in subscribed_groups:
        users = await repo.get_users_by_group(group)
        for user in users:
            if user.screen != "schedule":
                continue
            view_date = week_start_of(today) + timedelta(days=user.view_day)
            if view_date != today:
                continue
            try:
                await ui_manager.show_schedule(chat_id=user.user_id, user_id=user.user_id)
            except Exception as exc:  # noqa: BLE001 - never let one user break the loop
                logger.warning("Failed to refresh the screen for %s: %s", user.user_id, exc)
