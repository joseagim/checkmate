"""Application configuration (requirements, section 11.6)."""

import re
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# An origin as browsers send it: lower case, and with nothing after the host and the port.
ORIGIN = re.compile(
    r"(?P<scheme>https?)://(?:[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?|\[[0-9a-f:.]+\])(?::(?P<port>[0-9]{1,5}))?"
)
DEFAULT_PORTS = {"http": 80, "https": 443}
MAX_PORT = 65535

# Milliseconds. The upper limit catches mistakes, such as a value written in microseconds.
Duration = Annotated[int, Field(ge=1, le=600_000)]


class ApiSettings(BaseModel):
    """Properties under `api`."""

    # A misspelled property stops the start-up instead of being ignored.
    model_config = ConfigDict(extra="forbid")

    docs_enabled: bool = True
    # At most 100 MiB, because a whole body is kept in memory.
    max_body_bytes: Annotated[int, Field(ge=1, le=104_857_600)] = 262_144


class CorsSettings(BaseModel):
    """Properties under `security.cors`."""

    model_config = ConfigDict(extra="forbid")

    allowed_origin: str = "http://localhost:5173"

    @field_validator("allowed_origin")
    @classmethod
    def is_one_origin(cls, value: str) -> str:
        """Reject what a browser would never send as `Origin`, which would block the frontend."""
        match = ORIGIN.fullmatch(value)
        if match is None:
            raise ValueError(
                "must be one origin in lower case: http or https, host and optional port, "
                "without a path or a final slash"
            )
        if match["port"] is not None:
            port = int(match["port"])
            if not 1 <= port <= MAX_PORT:
                raise ValueError(f"the port must be from 1 to {MAX_PORT}")
            if port == DEFAULT_PORTS[match["scheme"]] or match["port"].startswith("0"):
                raise ValueError("browsers leave out the default port and leading zeros")
        return value


class SecuritySettings(BaseModel):
    """Properties under `security`."""

    model_config = ConfigDict(extra="forbid")

    cors: CorsSettings = CorsSettings()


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


class EnginePoolSettings(BaseModel):
    """Properties under `engine.pool`."""

    model_config = ConfigDict(extra="forbid")

    interactive_size: Annotated[int, Field(ge=1, le=64)] = 1
    acquire_timeout_ms: Duration = 5000


class EngineSettings(BaseModel):
    """Properties under `engine`."""

    model_config = ConfigDict(extra="forbid")

    stockfish: StockfishSettings = StockfishSettings()
    pool: EnginePoolSettings = EnginePoolSettings()
    start_timeout_ms: Duration = 15_000
    timeout_margin_ms: Duration = 2000
    retries: Annotated[int, Field(ge=0, le=10)] = 1


class Settings(BaseSettings):
    """Every configuration property, read from environment variables.

    `api.docs-enabled` is read from `API__DOCS_ENABLED`: `__` for each dot and `_` for each hyphen.
    """

    model_config = SettingsConfigDict(env_nested_delimiter="__")

    api: ApiSettings = ApiSettings()
    engine: EngineSettings = EngineSettings()
    security: SecuritySettings = SecuritySettings()
