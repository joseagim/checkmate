"""Tests of the application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from checkmate import main
from checkmate.common.config import ApiSettings, EngineSettings, Settings, StockfishSettings
from checkmate.engine.stockfish import detect_executable
from checkmate.main import create_app

DOCUMENTATION_PATHS = ["/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"]


async def get_status(app: FastAPI, path: str) -> int:
    """Request a path from an application and return the status of the answer."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return (await client.get(path)).status_code


@pytest.mark.anyio
@pytest.mark.parametrize("path", DOCUMENTATION_PATHS)
@pytest.mark.parametrize(("docs_enabled", "expected"), [(True, 200), (False, 404)])
async def test_documentation_follows_the_given_settings(
    path: str, docs_enabled: bool, expected: int
) -> None:
    """NFR-SEC-15: the documentation pages exist only when `api.docs-enabled` is true."""
    app = create_app(Settings(api=ApiSettings(docs_enabled=docs_enabled)))

    assert await get_status(app, path) == expected


@pytest.mark.anyio
@pytest.mark.parametrize("path", DOCUMENTATION_PATHS)
@pytest.mark.parametrize(("value", "expected"), [(None, 200), ("false", 404)])
async def test_documentation_follows_the_environment(
    monkeypatch: pytest.MonkeyPatch, path: str, value: str | None, expected: int
) -> None:
    """NFR-SEC-15: the factory the server calls, with no arguments, reads `API__DOCS_ENABLED`."""
    if value is not None:
        monkeypatch.setenv("API__DOCS_ENABLED", value)

    assert await get_status(create_app(), path) == expected


def test_every_endpoint_is_under_api() -> None:
    """API-01: every path of the contract starts with `/api`."""
    paths = list(create_app().openapi()["paths"])

    assert "/api/health" in paths
    assert [path for path in paths if not path.startswith("/api/")] == []


@pytest.mark.anyio
async def test_lifespan_starts_and_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    """NFR-MNT-03: the application runs the lifespan of `main.py` (section 11.7)."""
    events: list[str] = []
    real_lifespan = main.lifespan

    @asynccontextmanager
    async def recording_lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with real_lifespan(app):
            events.append("start")
            yield
        events.append("stop")

    monkeypatch.setattr(main, "lifespan", recording_lifespan)
    app = create_app()

    # ASGITransport does not run the lifespan, so the test enters it itself.
    async with app.router.lifespan_context(app):
        assert events == ["start"]

    assert events == ["start", "stop"]


@pytest.mark.anyio
async def test_missing_stockfish_is_logged_and_the_application_starts(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """FR-ENG-16: without the executable, the backend logs an error and still starts."""
    missing = tmp_path / "stockfish"
    app = create_app(Settings(engine=EngineSettings(stockfish=StockfishSettings(path=missing))))

    async with app.router.lifespan_context(app):
        assert await get_status(app, "/api/health") == 200

    errors = [record.getMessage() for record in caplog.records if record.levelname == "ERROR"]
    assert errors == [f"The Stockfish executable does not exist: {missing}"]


@pytest.mark.anyio
async def test_empty_stockfish_path_is_detected_at_start_up(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """FR-ENG-16: started with an empty `ENGINE__STOCKFISH__PATH`, the backend detects."""
    monkeypatch.setenv("ENGINE__STOCKFISH__PATH", "")
    app = create_app()

    async with app.router.lifespan_context(app):
        pass

    assert f"Stockfish executable: {detect_executable()} (detected)" in caplog.messages


def test_application_messages_are_shown_from_info(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """FR-ENG-16: the server shows the INFO messages of the application, once each."""
    # Without the handlers of pytest, the root logger is as Uvicorn leaves it. They are put back
    # inside the test, because pytest removes them when it ends.
    with monkeypatch.context() as patch:
        patch.setattr(logging.getLogger(), "handlers", [])
        create_app()
        logging.getLogger("checkmate.engine").info("from the application")
        logging.getLogger("library").info("from a library")

    output = capsys.readouterr().err
    assert output.count("from the application") == 1
    assert "from a library" not in output
