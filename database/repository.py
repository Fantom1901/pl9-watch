"""Asynchronous repository over the SQLite schema.

All persistence access from the rest of the application goes through this
class, so no other module has to know SQL or the connection details.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import aiosqlite

from core.models import Bell, LessonSnapshot
from database.db import Database

# meta_state keys
META_LESSONS_HASH = "lessons_hash"
META_LESSONS_COUNT = "lessons_count"
META_LAST_PARSE_AT = "last_parse_at"
META_FILENAME = "filename"
META_WEEK_START = "week_start"


@dataclass(slots=True)
class User:
    """Row of the ``users`` table."""

    user_id: int
    group_name: str | None
    subgroup: int
    main_message_id: int | None
    view_day: int
    settings_page: int
    screen: str


class Repository:
    """High level async data access object."""

    def __init__(self, db: Database) -> None:
        self._db = db

    @property
    def _conn(self) -> aiosqlite.Connection:
        return self._db.conn

    # ------------------------------------------------------------------ users

    async def get_user(self, user_id: int) -> User | None:
        async with self._conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
        return self._row_to_user(row) if row is not None else None

    async def upsert_user(self, user_id: int) -> None:
        await self._conn.execute(
            "INSERT INTO users (user_id) VALUES (?) ON CONFLICT(user_id) DO NOTHING",
            (user_id,),
        )
        await self._conn.commit()

    async def set_group(self, user_id: int, group_name: str | None) -> None:
        await self._touch(user_id, "group_name = ?", (group_name,))

    async def set_subgroup(self, user_id: int, subgroup: int) -> None:
        await self._touch(user_id, "subgroup = ?", (subgroup,))

    async def set_view_day(self, user_id: int, view_day: int) -> None:
        await self._touch(user_id, "view_day = ?", (view_day,))

    async def set_main_message_id(self, user_id: int, message_id: int) -> None:
        await self._touch(user_id, "main_message_id = ?", (message_id,))

    async def set_settings_page(self, user_id: int, page: int) -> None:
        await self._touch(user_id, "settings_page = ?", (page,))

    async def set_screen(self, user_id: int, screen: str) -> None:
        await self._touch(user_id, "screen = ?", (screen,))

    async def get_subscribed_groups(self) -> list[str]:
        async with self._conn.execute(
            "SELECT DISTINCT group_name FROM users "
            "WHERE group_name IS NOT NULL AND group_name <> ''"
        ) as cursor:
            rows = await cursor.fetchall()
        return [row["group_name"] for row in rows]

    async def get_users_by_group(self, group_name: str) -> list[User]:
        async with self._conn.execute(
            "SELECT * FROM users WHERE group_name = ?", (group_name,)
        ) as cursor:
            rows = await cursor.fetchall()
        return [self._row_to_user(row) for row in rows]

    async def _touch(self, user_id: int, assignment: str, params: tuple) -> None:
        await self.upsert_user(user_id)
        await self._conn.execute(
            f"UPDATE users SET {assignment}, updated_at = datetime('now') WHERE user_id = ?",
            (*params, user_id),
        )
        await self._conn.commit()

    @staticmethod
    def _row_to_user(row: aiosqlite.Row) -> User:
        return User(
            user_id=row["user_id"],
            group_name=row["group_name"],
            subgroup=row["subgroup"],
            main_message_id=row["main_message_id"],
            view_day=row["view_day"],
            settings_page=row["settings_page"],
            screen=row["screen"],
        )

    # ----------------------------------------------------------------- groups

    async def replace_groups(self, names: list[str]) -> None:
        ordered = sorted({name for name in names if name})
        await self._conn.execute("DELETE FROM groups_cache")
        await self._conn.executemany(
            "INSERT OR REPLACE INTO groups_cache (idx, name) VALUES (?, ?)",
            [(index, name) for index, name in enumerate(ordered)],
        )
        await self._conn.commit()

    async def get_groups(self) -> list[str]:
        async with self._conn.execute(
            "SELECT name FROM groups_cache ORDER BY idx"
        ) as cursor:
            rows = await cursor.fetchall()
        return [row["name"] for row in rows]

    async def get_group_by_index(self, index: int) -> str | None:
        async with self._conn.execute(
            "SELECT name FROM groups_cache WHERE idx = ?", (index,)
        ) as cursor:
            row = await cursor.fetchone()
        return row["name"] if row is not None else None

    async def find_group(self, query: str) -> str | None:
        """Case-insensitive lookup by exact name, then by substring.

        Matching is done in Python because SQLite's built-in ``lower()`` and
        ``NOCASE`` collation only fold ASCII, while group names are Cyrillic.
        """
        cleaned = query.strip()
        if not cleaned:
            return None
        groups = await self.get_groups()
        needle = cleaned.casefold()

        for name in groups:
            if name.casefold() == needle:
                return name

        matches = [name for name in groups if needle in name.casefold()]
        if matches:
            matches.sort(key=len)
            return matches[0]
        return None

    # ------------------------------------------------------------------ bells

    async def replace_bells(self, bells: list[Bell]) -> None:
        await self._conn.execute("DELETE FROM bells_cache")
        await self._conn.executemany(
            "INSERT OR REPLACE INTO bells_cache (lesson, start, end) VALUES (?, ?, ?)",
            [(bell.lesson, bell.start, bell.end) for bell in bells],
        )
        await self._conn.commit()

    async def get_bells(self) -> list[Bell]:
        async with self._conn.execute(
            "SELECT lesson, start, end FROM bells_cache ORDER BY lesson"
        ) as cursor:
            rows = await cursor.fetchall()
        return [
            Bell(lesson=row["lesson"], start=row["start"], end=row["end"])
            for row in rows
        ]

    async def get_bells_map(self) -> dict[int, Bell]:
        return {bell.lesson: bell for bell in await self.get_bells()}

    # -------------------------------------------------------------- snapshots

    async def replace_snapshots(self, rows: list[tuple]) -> None:
        await self._conn.execute("DELETE FROM schedule_snapshots")
        await self._conn.executemany(
            "INSERT OR REPLACE INTO schedule_snapshots "
            "(date, group_name, lesson, subgroup, subject, teacher, room, highlighted) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        await self._conn.commit()

    async def get_snapshot(self, date_iso: str, group_name: str) -> list[LessonSnapshot]:
        async with self._conn.execute(
            "SELECT lesson, subgroup, subject, teacher, room, highlighted "
            "FROM schedule_snapshots WHERE date = ? AND group_name = ? "
            "ORDER BY lesson, subgroup",
            (date_iso, group_name),
        ) as cursor:
            rows = await cursor.fetchall()
        return [
            LessonSnapshot(
                lesson=row["lesson"],
                subgroup=row["subgroup"],
                subject=row["subject"],
                teacher=row["teacher"],
                room=row["room"],
                highlighted=bool(row["highlighted"]),
            )
            for row in rows
        ]

    # Alias with a UI-friendly name.
    get_lessons = get_snapshot

    # ------------------------------------------------------------------- meta

    async def get_meta(self, key: str) -> str | None:
        async with self._conn.execute(
            "SELECT value FROM meta_state WHERE key = ?", (key,)
        ) as cursor:
            row = await cursor.fetchone()
        return row["value"] if row is not None else None

    async def set_meta(self, key: str, value: str) -> None:
        await self._conn.execute(
            "INSERT INTO meta_state (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        await self._conn.commit()

    async def get_last_parse_at(self) -> datetime | None:
        raw = await self.get_meta(META_LAST_PARSE_AT)
        if not raw:
            return None
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            return None

    async def get_lessons_count(self) -> int:
        raw = await self.get_meta(META_LESSONS_COUNT)
        if raw is None:
            return 0
        try:
            return int(raw)
        except ValueError:
            return 0
