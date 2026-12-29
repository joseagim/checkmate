"""Tests of the test endpoint, with the fake engine."""

import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from checkmate import main
from checkmate.common.config import (
    EnginePoolSettings,
    EngineSettings,
    Settings,
    StockfishSettings,
)
from checkmate.engine.pool import EnginePool
from checkmate.engine.router import get_interactive_pool
from checkmate.main import create_app
from tests.conftest import FakeEngine
from tests.engine.test_pool import is_alive, spawned_processes, wait_until

pytestmark = pytest.mark.anyio

FakeEngineFactory = Callable[..., FakeEngine]

URL = "/api/test-stockfish"
FEN = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
ENGINE_UNAVAILABLE = {"error": "Engine unavailable", "code": "ENGINE_UNAVAILABLE"}


def client_of(app: FastAPI) -> AsyncClient:
    """Build a client that calls the application without a network."""
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@asynccontextmanager
async def client_with(engine: FakeEngine, settings: EngineSettings) -> AsyncIterator[AsyncClient]:
    """Run the application with a pool of the fake engine."""
    app = create_app()
    pool = EnginePool("test", engine.command, 1, settings)
    app.dependency_overrides[get_interactive_pool] = lambda: pool
    pool.start()
    try:
        # Closing in the middle of a launch would leave the process to a closed loop.
        await wait_until(lambda: pool._free.qsize() == 1)
        async with client_of(app) as client:
            yield client
    finally:
        await pool.close()


@pytest.mark.parametrize(
    ("movetime", "expected"),
    [
        pytest.param({}, 1000, id="default"),
        pytest.param({"movetime": 100}, 100, id="minimum"),
        pytest.param({"movetime": 5000}, 5000, id="maximum"),
    ],
)
async def test_best_move(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    movetime: dict[str, int],
    expected: int,
) -> None:
    """FR-INIT-02, TEST-01, TEST-04, TEST-05: the engine searches the position for that time."""
    engine = fake_engine("ok")
    async with client_with(engine, engine_settings) as client:
        response = await client.post(URL, json={"fen": FEN, **movetime})

    assert (response.status_code, response.json()) == (200, {"bestmove": "e7e5"})
    assert engine.received[-3:-1] == [f"position fen {FEN}", f"go movetime {expected}"]


@pytest.mark.parametrize(
    "fen",
    [
        pytest.param("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3", id="mate"),
        pytest.param("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", id="stalemate"),
    ],
)
async def test_no_legal_moves(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings, fen: str
) -> None:
    """TEST-05: the best move is null when the game has ended."""
    async with client_with(fake_engine("exit-at-start"), engine_settings) as client:
        response = await client.post(URL, json={"fen": fen})

    assert (response.status_code, response.json()) == (200, {"bestmove": None})


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        pytest.param({}, {"fen": "REQUIRED"}, id="fen-missing"),
        pytest.param({"fen": f"{FEN}\nquit"}, {"fen": "INVALID"}, id="line-break"),
        pytest.param({"fen": "8/8/8/8/8/8/8/8 w - - 0"}, {"fen": "INVALID"}, id="five-fields"),
        pytest.param({"fen": "8" * 101}, {"fen": "INVALID"}, id="too-long"),
        pytest.param({"fen": "8/8/8/8/8/8/8/4K3 w - - 0 1"}, {"fen": "INVALID"}, id="illegal"),
        pytest.param({"fen": FEN, "movetime": 99}, {"movetime": "OUT_OF_RANGE"}, id="too-short"),
        pytest.param({"fen": FEN, "movetime": 5001}, {"movetime": "OUT_OF_RANGE"}, id="too-much"),
        pytest.param(
            {"movetime": 0}, {"fen": "REQUIRED", "movetime": "OUT_OF_RANGE"}, id="both-fields"
        ),
    ],
)
async def test_broken_rules(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    body: dict[str, object],
    fields: dict[str, str],
) -> None:
    """TEST-06, NFR-SEC-01: a broken rule answers 400 and nothing of it reaches the engine."""
    engine = fake_engine("ok")
    async with client_with(engine, engine_settings) as client:
        response = await client.post(URL, json=body)

    assert response.status_code == 400
    assert response.json() == {
        "error": "Invalid fields",
        "code": "VALIDATION_ERROR",
        "fields": fields,
    }
    assert not [line for line in engine.received if line.startswith(("position", "go"))]


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"{", id="not-json"),
        pytest.param(b"[]", id="list"),
        pytest.param(b"null", id="null"),
        pytest.param(b'{"fen": 1}', id="fen-number"),
        pytest.param(b'{"fen": "\xff"}', id="not-utf-8"),
        pytest.param(b'{"fen": "%s", "movetime": "fast"}' % FEN.encode(), id="movetime-text"),
        pytest.param(b'{"fen": "%s", "movetime": "500"}' % FEN.encode(), id="movetime-digits"),
        pytest.param(b'{"fen": "%s", "movetime": 1.5}' % FEN.encode(), id="movetime-decimal"),
        pytest.param(b'{"fen": "%s", "movetime": 500.0}' % FEN.encode(), id="movetime-float"),
        pytest.param(b'{"fen": "%s", "movetime": true}' % FEN.encode(), id="movetime-boolean"),
        pytest.param(b'{"fen": "%s", "movetime": null}' % FEN.encode(), id="movetime-null"),
        pytest.param(b'{"movetime": "fast"}', id="wrong-type-and-broken-rule"),
        pytest.param(b'{"fen": %s}' % (b"9" * 5000), id="huge-integer"),
        pytest.param(b"[" * 100_000, id="deep-nesting"),
    ],
)
async def test_malformed_requests(body: bytes) -> None:
    """TEST-06, section 7.2: an unreadable body or a wrong type answers `MALFORMED_REQUEST`."""
    app = create_app()
    app.dependency_overrides[get_interactive_pool] = lambda: None
    async with client_of(app) as client:
        response = await client.post(
            URL, content=body, headers={"Content-Type": "application/json"}
        )

    assert response.status_code == 400
    assert response.json() == {"error": "Malformed request", "code": "MALFORMED_REQUEST"}


async def test_escaped_surrogate() -> None:
    """TEST-02: JSON can hold half a character, which is a string and not a FEN."""
    app = create_app()
    app.dependency_overrides[get_interactive_pool] = lambda: None
    async with client_of(app) as client:
        response = await client.post(
            URL, content=b'{"fen": "\\ud800"}', headers={"Content-Type": "application/json"}
        )

    assert (response.status_code, response.json()["fields"]) == (400, {"fen": "INVALID"})


async def test_body_that_is_not_declared_as_json() -> None:
    """Section 7.2: a text body is not a JSON object."""
    app = create_app()
    app.dependency_overrides[get_interactive_pool] = lambda: None
    async with client_of(app) as client:
        response = await client.post(URL, content="{}", headers={"Content-Type": "text/plain"})

    assert (response.status_code, response.json()["code"]) == (400, "MALFORMED_REQUEST")


async def test_missing_executable(tmp_path: Path) -> None:
    """FR-ENG-18, TEST-07: with the real lifespan and no executable, 503 and healthy."""
    settings = Settings(
        engine=EngineSettings(stockfish=StockfishSettings(path=tmp_path / "missing"))
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app), client_of(app) as client:
        health = await client.get("/api/health")
        response = await client.post(URL, json={"fen": FEN})

    assert health.status_code == 200
    assert (response.status_code, response.json()) == (503, ENGINE_UNAVAILABLE)


async def test_post_with_a_final_slash_is_an_unknown_path() -> None:
    """Section 7.2: `POST /api/test-stockfish/` is 404 and is not redirected."""
    async with client_of(create_app()) as client:
        response = await client.post(f"{URL}/", json={"fen": FEN})

    assert (response.status_code, response.json()) == (
        404,
        {"error": "Not found", "code": "NOT_FOUND"},
    )
    assert "location" not in response.headers


@pytest.mark.parametrize(
    "fen",
    [
        pytest.param("4k3/8/8/8/8/8/8/4K2R w - - 151 200", id="halfmove-clock"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w - - 0 10000", id="fullmove-number"),
    ],
)
async def test_counters_too_high(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings, fen: str
) -> None:
    """TEST-03, TEST-06: the rows of section 14.2 for the FEN counters."""
    engine = fake_engine("ok")
    async with client_with(engine, engine_settings) as client:
        response = await client.post(URL, json={"fen": fen})

    assert (response.status_code, response.json()) == (
        400,
        {"error": "Invalid fields", "code": "VALIDATION_ERROR", "fields": {"fen": "INVALID"}},
    )
    assert not [line for line in engine.received if line.startswith(("position", "go"))]


async def test_broken_engine(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """TEST-07, API-03, NFR-REL-04: 503 after the retry, readable and logged; the rest works."""
    origin = "http://localhost:5173"
    engine = fake_engine("exit-on-go")
    async with client_with(engine, engine_settings) as client:
        response = await client.post(URL, json={"fen": FEN}, headers={"Origin": origin})
        health = await client.get("/api/health")

    assert (response.status_code, response.json()) == (503, ENGINE_UNAVAILABLE)
    assert response.headers["access-control-allow-origin"] == origin
    assert "Engine unavailable in pool test: every attempt failed" in caplog.messages
    assert len(engine.pids) == 2
    assert health.status_code == 200


@pytest.mark.parametrize("size", [1, 2])
async def test_start_up_does_not_wait_for_the_engines(
    fake_engine: FakeEngineFactory, monkeypatch: pytest.MonkeyPatch, size: int
) -> None:
    """FR-ENG-02, 11, 18, D-47: with hanging engines the API answers, and they end with it."""
    engine = fake_engine("hang-at-start")

    class FakePool(EnginePool):
        def __init__(
            self, name: str, command: Sequence[str], size: int, settings: EngineSettings
        ) -> None:
            super().__init__(name, engine.command, size, settings)

    monkeypatch.setattr(main, "EnginePool", FakePool)
    settings = Settings(
        engine=EngineSettings(
            # Longer than the test: an application that waited for the engines would fail it.
            start_timeout_ms=600_000,
            pool=EnginePoolSettings(interactive_size=size),
        )
    )
    app = create_app(settings)
    async with asyncio.timeout(20), spawned_processes(monkeypatch):
        async with app.router.lifespan_context(app), client_of(app) as client:
            assert (await client.get("/api/health")).status_code == 200
            # One process for each place of the configured size.
            while len(engine.pids) < size:  # noqa: ASYNC110
                await asyncio.sleep(0.01)
        while any(is_alive(pid) for pid in engine.pids):  # noqa: ASYNC110
            await asyncio.sleep(0.01)

    assert len(engine.pids) == size
