"""Tests of the test endpoint and the pool with the real Stockfish of the backend image."""

import asyncio
import logging
from collections.abc import AsyncIterator

import chess
import chess.engine
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from checkmate.engine.pool import EnginePool
from checkmate.engine.service import find_best_move
from checkmate.main import create_app

pytestmark = [pytest.mark.stockfish, pytest.mark.anyio]

URL = "/api/test-stockfish"
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
WAIT_S = 60


@pytest.fixture
async def app() -> AsyncIterator[FastAPI]:
    """Run the application as the server does, with the detected Stockfish."""
    app = create_app()
    async with app.router.lifespan_context(app):
        yield app


async def search(app: FastAPI, fen: str, movetime: int) -> tuple[int, dict[str, str | None]]:
    """Call the test endpoint."""
    transport = ASGITransport(app=app)
    async with (
        asyncio.timeout(WAIT_S),
        AsyncClient(transport=transport, base_url="http://test") as c,
    ):
        response = await c.post(URL, json={"fen": fen, "movetime": movetime})
    return response.status_code, response.json()


@pytest.mark.parametrize(
    "fen",
    [
        pytest.param(AFTER_E4, id="normal"),
        pytest.param("4k3/8/8/8/8/8/8/4K2R w K - 150 9999", id="highest-counters"),
        pytest.param("4k3/8/8/8/8/8/8/4K3 w - - 0 1", id="only-kings"),
        pytest.param("8/P3k3/8/8/8/8/8/4K3 w - - 0 1", id="promotion"),
    ],
)
async def test_best_move_is_legal(app: FastAPI, fen: str) -> None:
    """FR-INIT-02, TEST-03, TEST-05: Stockfish answers a legal move, also at the limits."""
    status, body = await search(app, fen, 100)

    assert status == 200
    assert chess.Move.from_uci(str(body["bestmove"])) in chess.Board(fen).legal_moves


async def test_one_process_plays_with_different_options(
    app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    """FR-ENG-01, 05: the options of the levels work, and no search replaces the process."""
    caplog.set_level(logging.INFO, logger="checkmate")
    pool: EnginePool = app.state.interactive_pool
    levels: list[chess.engine.ConfigMapping] = [
        {},
        {"Skill Level": 0},
        {"UCI_LimitStrength": True, "UCI_Elo": 1320},
        {},
    ]
    for options in levels:
        async with asyncio.timeout(WAIT_S):
            assert await find_best_move(pool, chess.Board(AFTER_E4), 100, options) is not None

    assert not [record for record in caplog.records if record.levelno > logging.INFO]
    assert len([text for text in caplog.messages if "started in" in text]) <= 1


async def test_lifespan_stops_stockfish(caplog: pytest.LogCaptureFixture) -> None:
    """FR-ENG-04, 11: Stockfish starts with the application and exits with `quit`."""
    caplog.set_level(logging.INFO, logger="checkmate")
    app = create_app()
    async with app.router.lifespan_context(app):
        assert (await search(app, AFTER_E4, 100))[0] == 200

    assert not [record for record in caplog.records if record.levelno > logging.INFO]
    assert caplog.messages[-1].endswith("ended with code 0")
