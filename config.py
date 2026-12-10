"""Application configuration loaded from environment variables / ``.env``."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly typed application settings.

    Every field can be overridden through an environment variable of the same
    name (case-insensitive) or through a ``.env`` file placed next to the
    ``main.py`` entry point.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    bot_token: str
    allowed_user_ids: list[int] = Field(default_factory=list)
    api_url: str = "https://rasp.pl9.ru/api/schedule"
    timezone: str = "Asia/Krasnoyarsk"
    db_path: str = "rasp_bot.db"
    parse_interval_hours: int = 2
    fetch_timeout: int = 30
    lessons_drop_threshold: float = 0.8
    log_level: str = "INFO"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached :class:`Settings` instance."""
    return Settings()  # type: ignore[call-arg]
