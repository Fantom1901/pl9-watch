"""``/start`` and onboarding."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from bot.states import SettingsStates
from bot.ui_manager import UIManager
from database.repository import Repository

router = Router(name="start")


@router.message(CommandStart())
async def handle_start(
    message: Message,
    state: FSMContext,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    """Register the user and show their schedule (or onboarding)."""
    await state.clear()
    user_id = message.from_user.id
    await repo.upsert_user(user_id)
    await repo.set_view_day(user_id, ui_manager.today_index())
    await _arm_text_search_if_onboarding(user_id, state, repo)
    await ui_manager.show_schedule(chat_id=message.chat.id, user_id=user_id)


@router.message(Command("schedule"))
async def handle_schedule(
    message: Message,
    state: FSMContext,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    """Show the schedule screen again."""
    await state.clear()
    user_id = message.from_user.id
    await repo.upsert_user(user_id)
    await repo.set_view_day(user_id, ui_manager.today_index())
    await _arm_text_search_if_onboarding(user_id, state, repo)
    await ui_manager.show_schedule(chat_id=message.chat.id, user_id=user_id)


async def _arm_text_search_if_onboarding(
    user_id: int, state: FSMContext, repo: Repository
) -> None:
    """Arm the text-search state when the user still has no group.

    The onboarding screen *is* the settings screen, so typing a group name
    should work right away without an extra button press.
    """
    user = await repo.get_user(user_id)
    if user is None or not user.group_name:
        await state.set_state(SettingsStates.waiting_group)


@router.message(Command("settings", "group"))
async def handle_settings(
    message: Message,
    state: FSMContext,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    """Open the settings screen and arm the text-input state."""
    user_id = message.from_user.id
    await repo.upsert_user(user_id)
    user = await repo.get_user(user_id)
    await state.set_state(SettingsStates.waiting_group)
    await ui_manager.show_settings(
        chat_id=message.chat.id,
        user_id=user_id,
        page=user.settings_page if user is not None else 0,
    )
