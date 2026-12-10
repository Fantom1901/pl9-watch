"""FSM states."""
from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class SettingsStates(StatesGroup):
    """While in this state any text message is treated as a group search."""

    waiting_group = State()
