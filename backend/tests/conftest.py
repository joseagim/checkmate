"""Fixtures shared by every test."""

import pytest


@pytest.fixture
def anyio_backend() -> str:
    """Run the asynchronous tests on asyncio only, as the server does."""
    return "asyncio"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the configuration of the developer's machine out of the tests."""
    # `API`, `ENGINE` and `ENGINE__STOCKFISH` are groups of properties written as one JSON value.
    for name in (
        "API",
        "API__DOCS_ENABLED",
        "ENGINE",
        "ENGINE__STOCKFISH",
        "ENGINE__STOCKFISH__PATH",
    ):
        monkeypatch.delenv(name, raising=False)
