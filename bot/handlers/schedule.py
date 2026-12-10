"""Day navigation and the refresh button."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot.callbacks import NavCb
from bot.ui_manager import UIManager
from database.repository import Repository

router = Router(name="schedule")

MAX_DAY_INDEX = 6  # Sunday included for the "informative" empty screen.


async def _rerender(query: CallbackQuery, repo: Repository, ui_manager: UIManager) -> None:
    user_id = query.from_user.id
    await repo.upsert_user(user_id)
    await ui_manager.show_schedule(chat_id=query.message.chat.id, user_id=user_id)


@router.callback_query(NavCb.filter(F.action == "prev"))
async def on_prev(
    query: CallbackQuery,
    callback_data: NavCb,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    user = await repo.get_user(query.from_user.id)
    if user is not None:
        await repo.set_view_day(query.from_user.id, max(0, user.view_day - 1))
    await _rerender(query, repo, ui_manager)
    await query.answer()


@router.callback_query(NavCb.filter(F.action == "next"))
async def on_next(
    query: CallbackQuery,
    callback_data: NavCb,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    user = await repo.get_user(query.from_user.id)
    if user is not None:
        await repo.set_view_day(
            query.from_user.id, min(MAX_DAY_INDEX, user.view_day + 1)
        )
    await _rerender(query, repo, ui_manager)
    await query.answer()


@router.callback_query(NavCb.filter(F.action == "today"))
async def on_today(
    query: CallbackQuery,
    callback_data: NavCb,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    await repo.set_view_day(query.from_user.id, ui_manager.today_index())
    await _rerender(query, repo, ui_manager)
    await query.answer()


@router.callback_query(NavCb.filter(F.action == "refresh"))
async def on_refresh(
    query: CallbackQuery,
    callback_data: NavCb,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    # Reads from the local DB only; never touches the external API.
    await _rerender(query, repo, ui_manager)
    await query.answer("Данные обновлены из локального кэша")
