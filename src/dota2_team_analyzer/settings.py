"""Environment-backed application settings."""

from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PositiveTimeout = Annotated[float, Field(gt=0.0, le=120.0)]
HistoryLimit = Annotated[int, Field(ge=20, le=100)]


class Settings(BaseSettings):
    """Load credentials and bounded network settings from ``.env`` or the environment."""

    model_config = SettingsConfigDict(
        env_file=Path(".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    stratz_api_token: SecretStr
    stratz_connect_timeout_seconds: PositiveTimeout = 10.0
    stratz_read_timeout_seconds: PositiveTimeout = 45.0
    stratz_history_limit: HistoryLimit = 100
