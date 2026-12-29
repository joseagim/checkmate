"""Tests of the configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from checkmate.common.config import Settings


def test_docs_are_enabled_by_default() -> None:
    """NFR-SEC-15: `api.docs-enabled` is true unless configured (section 11.6)."""
    assert Settings().api.docs_enabled is True


@pytest.mark.parametrize(("value", "expected"), [("true", True), ("false", False)])
def test_docs_enabled_is_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: bool
) -> None:
    """NFR-MNT-04: the property is read from `API__DOCS_ENABLED` (section 11.6)."""
    monkeypatch.setenv("API__DOCS_ENABLED", value)

    assert Settings().api.docs_enabled is expected


@pytest.mark.parametrize("value", ["maybe", ""])
def test_invalid_docs_enabled_is_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    """NFR-SEC-15: a value that is not a boolean stops the start-up, it is not guessed."""
    monkeypatch.setenv("API__DOCS_ENABLED", value)

    with pytest.raises(ValidationError) as error:
        Settings()

    assert [detail["loc"] for detail in error.value.errors()] == [("api", "docs_enabled")]


def test_misspelled_api_property_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """NFR-SEC-15: a misspelled name stops the start-up, it does not leave the docs public."""
    monkeypatch.setenv("API__DOC_ENABLED", "false")

    with pytest.raises(ValidationError) as error:
        Settings()

    assert [detail["loc"] for detail in error.value.errors()] == [("api", "doc_enabled")]


def test_stockfish_path_is_not_set_by_default() -> None:
    """FR-ENG-16: without `engine.stockfish.path` the executable is detected."""
    assert Settings().engine.stockfish.path is None


@pytest.mark.parametrize(
    ("value", "expected"), [("/opt/stockfish", Path("/opt/stockfish")), ("", None)]
)
def test_stockfish_path_is_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: Path | None
) -> None:
    """FR-ENG-16, NFR-MNT-04: `ENGINE__STOCKFISH__PATH` is read, and empty counts as not set."""
    monkeypatch.setenv("ENGINE__STOCKFISH__PATH", value)

    assert Settings().engine.stockfish.path == expected


@pytest.mark.parametrize(
    ("name", "location"),
    [
        ("ENGINE__STOCKFISH__PAHT", ("engine", "stockfish", "paht")),
        ("ENGINE__STOKFISH__PATH", ("engine", "stokfish")),
    ],
)
def test_misspelled_engine_property_is_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str, location: tuple[str, ...]
) -> None:
    """NFR-MNT-04: a misspelled name stops the start-up instead of being ignored."""
    monkeypatch.setenv(name, "/opt/stockfish")

    with pytest.raises(ValidationError) as error:
        Settings()

    assert [detail["loc"] for detail in error.value.errors()] == [location]


def test_defaults_of_the_engine_the_limit_and_cors() -> None:
    """NFR-MNT-04: the defaults are those of section 11.6."""
    settings = Settings()

    assert settings.api.max_body_bytes == 262_144
    assert settings.security.cors.allowed_origin == "http://localhost:5173"
    assert settings.engine.pool.interactive_size == 1
    assert settings.engine.pool.acquire_timeout_ms == 5000
    assert settings.engine.start_timeout_ms == 15_000
    assert settings.engine.timeout_margin_ms == 2000
    assert settings.engine.retries == 1


def test_engine_limit_and_cors_are_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NFR-MNT-04: each property has the variable of section 11.6."""
    monkeypatch.setenv("API__MAX_BODY_BYTES", "1000")
    monkeypatch.setenv("SECURITY__CORS__ALLOWED_ORIGIN", "https://checkmate.example")
    monkeypatch.setenv("ENGINE__POOL__INTERACTIVE_SIZE", "2")
    monkeypatch.setenv("ENGINE__POOL__ACQUIRE_TIMEOUT_MS", "3")
    monkeypatch.setenv("ENGINE__START_TIMEOUT_MS", "4")
    monkeypatch.setenv("ENGINE__TIMEOUT_MARGIN_MS", "5")
    monkeypatch.setenv("ENGINE__RETRIES", "0")

    settings = Settings()

    assert settings.api.max_body_bytes == 1000
    assert settings.security.cors.allowed_origin == "https://checkmate.example"
    assert settings.engine.pool.interactive_size == 2
    assert settings.engine.pool.acquire_timeout_ms == 3
    assert settings.engine.start_timeout_ms == 4
    assert settings.engine.timeout_margin_ms == 5
    assert settings.engine.retries == 0


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("API__MAX_BODY_BYTES", "0"),
        ("ENGINE__POOL__INTERACTIVE_SIZE", "0"),
        ("ENGINE__POOL__ACQUIRE_TIMEOUT_MS", "0"),
        ("ENGINE__START_TIMEOUT_MS", "0"),
        ("ENGINE__TIMEOUT_MARGIN_MS", "-1"),
        ("ENGINE__RETRIES", "-1"),
        ("ENGINE__RETRIES", "1000"),
        ("ENGINE__RETRIES", ""),
    ],
)
def test_numbers_out_of_range_are_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    """NFR-MNT-04: a value without sense stops the start-up."""
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:5173",
        "https://checkmate.example",
        "http://127.0.0.1:8080",
        "http://[::1]:5173",
    ],
)
def test_allowed_origin(monkeypatch: pytest.MonkeyPatch, origin: str) -> None:
    """API-03: scheme, host and optional port."""
    monkeypatch.setenv("SECURITY__CORS__ALLOWED_ORIGIN", origin)

    assert Settings().security.cors.allowed_origin == origin


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "*",
        "null",
        "https://*.example",
        "localhost:5173",
        "ftp://checkmate.example",
        "https://checkmate.example/",
        "https://checkmate.example/app",
        "https://checkmate.example:443",
        "https://CheckMate.example",
        "https://user@checkmate.example",
        "http://localhost:99999",
        "http://localhost:5173,http://localhost:5174",
        "http://localhost:5173\n",
    ],
)
def test_value_that_is_not_one_origin_is_rejected(
    monkeypatch: pytest.MonkeyPatch, origin: str
) -> None:
    """API-03: anything that no browser sends as its origin stops the start-up."""
    monkeypatch.setenv("SECURITY__CORS__ALLOWED_ORIGIN", origin)

    with pytest.raises(ValidationError) as error:
        Settings()

    assert [detail["loc"] for detail in error.value.errors()] == [
        ("security", "cors", "allowed_origin")
    ]
