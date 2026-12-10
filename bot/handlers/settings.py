"""Settings screen: group pagination, group/subgroup selection and text search."""
from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.callbacks import GroupPageCb, NavCb, SelectGroupCb, SubgroupCb
from bot.states import SettingsStates
from bot.ui_manager import UIManager
from database.repository import Repository

router = Router(name="settings")


@router.callback_query(NavCb.filter(F.action == "settings"))
async def on_open_settings(
    query: CallbackQuery,
    callback_data: NavCb,
    state: FSMContext,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    user_id = query.from_user.id
    await repo.upsert_user(user_id)
    user = await repo.get_user(user_id)
    await state.set_state(SettingsStates.waiting_group)
    await ui_manager.show_settings(
        chat_id=query.message.chat.id,
        user_id=user_id,
        page=user.settings_page if user is not None else 0,
    )
    await query.answer()


@router.callback_query(NavCb.filter(F.action == "schedule"))
async def on_back_to_schedule(
    query: CallbackQuery,
    callback_data: NavCb,
    state: FSMContext,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    await state.clear()
    await repo.upsert_user(query.from_user.id)
    await ui_manager.show_schedule(
        chat_id=query.message.chat.id, user_id=query.from_user.id
    )
    await query.answer()


@router.callback_query(GroupPageCb.filter())
async def on_group_page(
    query: CallbackQuery,
    callback_data: GroupPageCb,
    state: FSMContext,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    await state.set_state(SettingsStates.waiting_group)
    await ui_manager.show_settings(
        chat_id=query.message.chat.id,
        user_id=query.from_user.id,
        page=callback_data.page,
    )
    await query.answer()


@router.callback_query(SelectGroupCb.filter())
async def on_select_group(
    query: CallbackQuery,
    callback_data: SelectGroupCb,
    state: FSMContext,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    group = await repo.get_group_by_index(callback_data.idx)
    if group is None:
        await query.answer("Группа недоступна, обновите список", show_alert=True)
        return
    await repo.set_group(query.from_user.id, group)
    await state.clear()
    await ui_manager.show_schedule(
        chat_id=query.message.chat.id, user_id=query.from_user.id
    )
    await query.answer(f"Группа: {group}")


@router.callback_query(SubgroupCb.filter())
async def on_select_subgroup(
    query: CallbackQuery,
    callback_data: SubgroupCb,
    state: FSMContext,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    user_id = query.from_user.id
    await repo.set_subgroup(user_id, callback_data.value)
    user = await repo.get_user(user_id)
    await state.set_state(SettingsStates.waiting_group)
    await ui_manager.show_settings(
        chat_id=query.message.chat.id,
        user_id=user_id,
        page=user.settings_page if user is not None else 0,
    )
    await query.answer("Подгруппа обновлена")


@router.message(SettingsStates.waiting_group, F.text)
async def on_group_text(
    message: Message,
    state: FSMContext,
    repo: Repository,
    ui_manager: UIManager,
) -> None:
    """Handle a free-form group name typed while the settings screen is open."""
    user_id = message.from_user.id
    query_text = (message.text or "").strip()

    # Keep the chat clean: remove the user's own message.
    try:
        await message.delete()
    except TelegramAPIError:
        pass

    if not query_text or query_text.startswith("/"):
        return

    group = await repo.find_group(query_text)
    if group is None:
        user = await repo.get_user(user_id)
        await ui_manager.show_settings(
            chat_id=message.chat.id,
            user_id=user_id,
            page=user.settings_page if user is not None else 0,
            error=f"❌ Группа «{html.escape(query_text)}» не найдена. Попробуйте ещё раз.",
        )
        return

    await repo.set_group(user_id, group)
    await state.clear()
    await ui_manager.show_schedule(chat_id=message.chat.id, user_id=user_id)
