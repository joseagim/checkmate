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
