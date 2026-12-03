"""Application settings, read from environment variables.

pydantic-settings looks for each field in this order:
  1. a real environment variable (e.g. APP_ENV=production)
  2. a line in the .env file
  3. the default written below

Field names map to UPPER_CASE variables: `app_env` <- `APP_ENV`.
Never hard-code secrets or URLs anywhere else. Add them here as settings.
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Look for .env in the current folder and in the repo root, so it works
        # whether you start the app from backend/ or from the project root.
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        # .env will hold settings for other services too (e.g. Postgres);
        # ignore the ones this class doesn't define instead of failing.
        extra="ignore",
        # Treat `APP_ENV=` (empty, as copied from .env.example) as "not set",
        # so the default is used instead of failing validation.
        env_ignore_empty=True,
    )

    app_name: str = "OpsPilot AI"
    app_env: Literal["development", "test", "production"] = "development"


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and reused (cached)."""
    return Settings()
