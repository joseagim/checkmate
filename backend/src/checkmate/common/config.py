"""Application configuration (requirements, section 11.6)."""

from pydantic import BaseModel, ConfigDict
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseModel):
    """Properties under `api`."""

    # A misspelled property stops the start-up instead of being ignored.
    model_config = ConfigDict(extra="forbid")

    docs_enabled: bool = True


class Settings(BaseSettings):
    """Every configuration property, read from environment variables.

    `api.docs-enabled` is read from `API__DOCS_ENABLED`: `__` for each dot and `_` for each hyphen.
    """

    model_config = SettingsConfigDict(env_nested_delimiter="__")

    api: ApiSettings = ApiSettings()
