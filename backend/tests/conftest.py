"""Fixtures shared by every test."""

import pytest


@pytest.fixture
def anyio_backend() -> str:
    """Run the asynchronous tests on asyncio only, as the server does."""
    return "asyncio"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the configuration of the developer's machine out of the tests."""
    # `API` is the same group of properties written as one JSON value.
    monkeypatch.delenv("API", raising=False)
    monkeypatch.delenv("API__DOCS_ENABLED", raising=False)
