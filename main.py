#!/usr/bin/env -S .venv/bin/python
"""Entry point.

Startup sequence:

1. Load settings and configure logging.
2. Open the SQLite database (WAL) and build the repository.
3. Create the bot, dispatcher, UI manager and notifier; register routers.
4. Start the ``AsyncIOScheduler`` with a 2-hour interval job.
5. Run an initial warm-up parse so the cache is populated before polling.
6. Start HTTP health-check server (for Render Web Service) and long polling.
"""
from __future__ import annotations

import asyncio
import logging
import os

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from bot.handlers import schedule as schedule_handlers
from bot.handlers import settings as settings_handlers
from bot.handlers import start as start_handlers
from bot.middlewares import AllowListMiddleware
from bot.notifier import Notifier
from bot.ui_manager import UIManager
from config import get_settings
from database.db import Database
from database.repository import Repository
from scheduler.jobs import run_parse_cycle

logger = logging.getLogger(__name__)


async def start_dummy_server() -> web.AppRunner:
    """Bind to PORT so Render Web Service does not time out."""
    app = web.Application()
    app.router.add_get("/", lambda _: web.Response(text="OK"))
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("Dummy HTTP server listening on port %d.", port)
    return runner


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    db = Database(settings.db_path)
    await db.connect()
    repo = Repository(db)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.update.outer_middleware(AllowListMiddleware(settings.allowed_user_ids))

    ui_manager = UIManager(bot, repo, timezone=settings.timezone)
    notifier = Notifier(bot)

    # Router order matters: commands are matched before the settings text input.
    dispatcher.include_router(start_handlers.router)
    dispatcher.include_router(settings_handlers.router)
    dispatcher.include_router(schedule_handlers.router)

    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    scheduler.add_job(
        run_parse_cycle,
        trigger="interval",
        hours=settings.parse_interval_hours,
        kwargs={
            "repo": repo,
            "ui_manager": ui_manager,
            "notifier": notifier,
            "settings": settings,
        },
        id="parse_schedule",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info(
        "Scheduler started: parse every %d hour(s).", settings.parse_interval_hours
    )

    # Initial warm-up so users see data immediately after /start.
    try:
        await run_parse_cycle(
            repo=repo,
            ui_manager=ui_manager,
            notifier=notifier,
            settings=settings,
        )
    except Exception as exc:  # noqa: BLE001 - warm-up must never crash startup
        logger.warning("Initial warm-up failed: %s", exc)

    runner = await start_dummy_server()

    try:
        await dispatcher.start_polling(
            bot,
            repo=repo,
            ui_manager=ui_manager,
            notifier=notifier,
            settings=settings,
        )
    finally:
        await runner.cleanup()
        scheduler.shutdown(wait=False)
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
