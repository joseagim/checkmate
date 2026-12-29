"""Application configuration (requirements, section 11.6)."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseModel):
    """Properties under `api`."""

    # A misspelled property stops the start-up instead of being ignored.
    model_config = ConfigDict(extra="forbid")

    docs_enabled: bool = True


class StockfishSettings(BaseModel):
    """Properties under `engine.stockfish`."""

    model_config = ConfigDict(extra="forbid")

    # None: the executable is detected at start-up (FR-ENG-16).
    path: Path | None = None

    @field_validator("path", mode="before")
    @classmethod
    def empty_path_is_not_set(cls, value: object) -> object:
        """Read an empty path as not set, because `Path("")` would be the current folder."""
        return None if value == "" else value


class EngineSettings(BaseModel):
    """Properties under `engine`."""

    model_config = ConfigDict(extra="forbid")

    stockfish: StockfishSettings = StockfishSettings()


class Settings(BaseSettings):
    """Every configuration property, read from environment variables.

    `api.docs-enabled` is read from `API__DOCS_ENABLED`: `__` for each dot and `_` for each hyphen.
    """

    model_config = SettingsConfigDict(env_nested_delimiter="__")

    api: ApiSettings = ApiSettings()
    engine: EngineSettings = EngineSettings()
