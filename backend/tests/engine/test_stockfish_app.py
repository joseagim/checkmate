"""Tests of the whole application with the real Stockfish: section 14.2, recovery and shutdown."""

import asyncio
import logging
import os
import socket
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import chess
import pytest
from httpx import ASGITransport, AsyncClient, TransportError

from checkmate.common.config import EngineSettings, Settings, StockfishSettings
from checkmate.engine.stockfish import detect_executable
from checkmate.main import create_app

pytestmark = [pytest.mark.stockfish, pytest.mark.anyio]

URL = "/api/test-stockfish"
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
MATE = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"
STALEMATE = "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"
WAIT_S = 60


@asynccontextmanager
async def running(settings: Settings | None = None) -> AsyncIterator[AsyncClient]:
    """Run the application with its lifespan and give a client of it."""
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://test", timeout=WAIT_S) as client,
    ):
        yield client


def engines_of(parent: int) -> list[int]:
    """Give the live Stockfish processes started by a process (Linux)."""
    found = []
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            text = stat.read_text()
        except OSError:
            continue
        name = text[text.index("(") + 1 : text.rindex(")")]
        state, ppid = text[text.rindex(")") + 2 :].split()[:2]
        if name.startswith("stockfish") and int(ppid) == parent and state != "Z":
            found.append(int(stat.parent.name))
    return found


async def wait_for_engines(parent: int, count: int) -> list[int]:
    """Wait until a process has that many live engines."""
    async with asyncio.timeout(WAIT_S):
        while len(found := engines_of(parent)) != count:  # noqa: ASYNC110
            await asyncio.sleep(0.01)
    return found


def assert_legal(fen: str, status: int, bestmove: str) -> None:
    """Check a 200 answer with a move that is legal in the position."""
    assert status == 200
    assert chess.Move.from_uci(bestmove) in chess.Board(fen).legal_moves


@pytest.mark.parametrize(
    ("fen", "movetime"),
    [
        pytest.param(AFTER_E4, 100, id="minimum-movetime"),
        pytest.param(AFTER_E4, 5000, id="maximum-movetime"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w - - 150 1", 100, id="highest-clock"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w K - 0 9999", 100, id="highest-number"),
        # As many legal moves as a position that passes the validation can have.
        pytest.param("R6R/3Q4/1Q4Q1/4Q3/2Q4Q/Q4Q2/pp1Q4/kBNN1KB1 w - - 0 1", 100, id="218-moves"),
    ],
)
async def test_valid_cases(fen: str, movetime: int) -> None:
    """Section 14.2, TEST-03, TEST-04, TEST-05: a legal move, and the engine does not exit."""
    async with running() as client:
        response = await client.post(URL, json={"fen": fen, "movetime": movetime})
        (first,) = await wait_for_engines(os.getpid(), 1)
        after = await client.post(URL, json={"fen": AFTER_E4, "movetime": 100})

        assert engines_of(os.getpid()) == [first]

    assert_legal(fen, response.status_code, response.json()["bestmove"])
    assert after.status_code == 200
    assert engines_of(os.getpid()) == []


@pytest.mark.parametrize("fen", [MATE, STALEMATE], ids=["mate", "stalemate"])
async def test_finished_game(fen: str) -> None:
    """Section 14.2, FR-ENG-13: the best move is null."""
    async with running() as client:
        response = await client.post(URL, json={"fen": fen})

    assert (response.status_code, response.json()) == (200, {"bestmove": None})


async def test_requests_in_a_row_and_at_once(caplog: pytest.LogCaptureFixture) -> None:
    """FR-ENG-01, 06, 14: one process serves them all, in turn."""
    caplog.set_level(logging.INFO, logger="checkmate")
    body = {"fen": AFTER_E4, "movetime": 100}
    async with running() as client:
        responses = [await client.post(URL, json=body) for _ in range(10)]
        responses += await asyncio.gather(*(client.post(URL, json=body) for _ in range(10)))

    for response in responses:
        assert_legal(AFTER_E4, response.status_code, response.json()["bestmove"])
    assert len([text for text in caplog.messages if "started in" in text]) == 1
    assert not [record for record in caplog.records if record.levelno > logging.INFO]


@pytest.mark.parametrize("moment", ["while-free", "while-searching"])
async def test_process_killed_from_outside(moment: str) -> None:
    """FR-ENG-09, 18: the next answer comes from a new process."""
    body = {"fen": AFTER_E4, "movetime": 2000}
    async with running() as client:
        assert (await client.post(URL, json={**body, "movetime": 100})).status_code == 200
        (first,) = await wait_for_engines(os.getpid(), 1)
        if moment == "while-free":
            os.kill(first, 9)
            response = await client.post(URL, json=body)
        else:
            request = asyncio.create_task(client.post(URL, json=body))
            # Any moment of the request is good: the answer must be the same.
            await asyncio.sleep(0.5)
            os.kill(first, 9)
            response = await request
        (second,) = await wait_for_engines(os.getpid(), 1)

    assert_legal(AFTER_E4, response.status_code, response.json()["bestmove"])
    assert second != first


async def test_executable_that_appears_is_used_without_a_restart(tmp_path: Path) -> None:
    """FR-ENG-18, section 14.2: 503 while it is missing, healthy, and 200 once it is there."""
    path = tmp_path / "stockfish"
    settings = Settings(engine=EngineSettings(stockfish=StockfishSettings(path=path)))
    body = {"fen": AFTER_E4, "movetime": 100}
    async with running(settings) as client:
        missing = await client.post(URL, json=body)
        health = await client.get("/api/health")
        path.symlink_to(detect_executable())
        present = await client.post(URL, json=body)

    assert (missing.status_code, missing.json()) == (
        503,
        {"error": "Engine unavailable", "code": "ENGINE_UNAVAILABLE"},
    )
    assert health.status_code == 200
    assert_legal(AFTER_E4, present.status_code, present.json()["bestmove"])


@pytest.mark.parametrize("searching", [False, True], ids=["idle", "searching"])
async def test_server_stopped_with_sigterm_leaves_no_engine(searching: bool) -> None:
    """FR-ENG-11: `docker compose stop` sends SIGTERM; no Stockfish survives the server."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = await asyncio.create_subprocess_exec(
        sys.executable,
        *("-m", "uvicorn", "checkmate.main:create_app", "--factory"),
        *("--host", "127.0.0.1", "--port", str(port)),
    )
    body = {"fen": AFTER_E4, "movetime": 100}
    try:
        async with (
            asyncio.timeout(WAIT_S),
            AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=WAIT_S) as client,
        ):
            while True:
                try:
                    await client.get("/api/health")
                    break
                except TransportError:
                    await asyncio.sleep(0.05)
            assert (await client.post(URL, json=body)).status_code == 200
            (engine,) = await wait_for_engines(server.pid, 1)
            request = None
            if searching:
                request = asyncio.create_task(client.post(URL, json={**body, "movetime": 3000}))
                await asyncio.sleep(0.5)
            server.terminate()
            if request is not None:
                response = await request
                assert_legal(AFTER_E4, response.status_code, response.json()["bestmove"])
            await server.wait()
            while Path(f"/proc/{engine}").exists():  # noqa: ASYNC110, ASYNC240
                await asyncio.sleep(0.01)
    finally:
        if server.returncode is None:
            server.kill()
            await server.wait()
