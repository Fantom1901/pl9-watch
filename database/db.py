"""SQLite initialisation and schema migrations (``aiosqlite``, WAL mode)."""
from __future__ import annotations

import logging

import aiosqlite

logger = logging.getLogger(__name__)

_SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS users (
        user_id         INTEGER PRIMARY KEY,
        group_name      TEXT,
        subgroup        INTEGER NOT NULL DEFAULT 0,
        main_message_id INTEGER,
        view_day        INTEGER NOT NULL DEFAULT 0,
        settings_page   INTEGER NOT NULL DEFAULT 0,
        screen          TEXT    NOT NULL DEFAULT 'schedule',
        created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
        updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS schedule_snapshots (
        date        TEXT    NOT NULL,
        group_name  TEXT    NOT NULL,
        lesson      INTEGER NOT NULL,
        subgroup    INTEGER NOT NULL,
        subject     TEXT    NOT NULL,
        teacher     TEXT    NOT NULL,
        room        TEXT    NOT NULL DEFAULT '',
        highlighted INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (date, group_name, lesson, subgroup)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_snapshots_group_date
        ON schedule_snapshots (group_name, date)
    """,
    """
    CREATE TABLE IF NOT EXISTS bells_cache (
        lesson INTEGER PRIMARY KEY,
        start  TEXT NOT NULL,
        end    TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS groups_cache (
        idx  INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS meta_state (
        key   TEXT PRIMARY KEY,
        value TEXT
    )
    """,
)


class Database:
    """Owns the single ``aiosqlite`` connection and applies the schema."""

    def __init__(self, path: str) -> None:
        self._path = path
        self._conn: aiosqlite.Connection | None = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected; call connect() first")
        return self._conn

    async def connect(self) -> None:
        """Open the connection, enable WAL and create the schema."""
        self._conn = await aiosqlite.connect(self._path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute("PRAGMA synchronous=NORMAL;")
        await self._conn.execute("PRAGMA foreign_keys=ON;")
        await self._migrate()
        logger.info("SQLite database ready at %s", self._path)

    async def _migrate(self) -> None:
        for statement in _SCHEMA_STATEMENTS:
            await self._conn.execute(statement)  # type: ignore[union-attr]
        await self._conn.commit()  # type: ignore[union-attr]

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None
            logger.info("SQLite connection closed")
