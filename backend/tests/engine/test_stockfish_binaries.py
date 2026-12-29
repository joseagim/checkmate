"""Tests of the two real Stockfish builds of the backend image.

They run the executables of the fixed paths, only through python-chess. A missing executable fails
them: only the AVX2 build is skipped, and only on a processor without AVX2.
"""

import asyncio
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import chess
import chess.engine
import pytest

from checkmate.engine.stockfish import AVX2_EXECUTABLE, BASELINE_EXECUTABLE, choose_executable

pytestmark = [pytest.mark.stockfish, pytest.mark.anyio]

# Upper bound of every wait, so that a silent engine fails the test instead of hanging it.
WAIT_SECONDS = 30
SEARCH = chess.engine.Limit(time=0.1)

BUILDS = [
    pytest.param(AVX2_EXECUTABLE, id="x86-64-avx2"),
    pytest.param(BASELINE_EXECUTABLE, id="x86-64"),
]


def processor_lacks_avx2() -> bool:
    """Tell whether the processor is known to lack AVX2, without using the code under test."""
    try:
        cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8")
    except OSError:
        return False
    flags = re.search(r"^flags\s*:(.*)$", cpuinfo, re.MULTILINE)
    return flags is not None and "avx2" not in flags.group(1).split()


@asynccontextmanager
async def running_engine(executable: Path) -> AsyncIterator[chess.engine.UciProtocol]:
    """Start an engine and close it in any case."""
    async with asyncio.timeout(WAIT_SECONDS):
        transport, engine = await chess.engine.popen_uci(str(executable))
    try:
        yield engine
    finally:
        try:
            async with asyncio.timeout(WAIT_SECONDS):
                await engine.quit()
        finally:
            # Kills the process if it is still running.
            transport.close()


@pytest.fixture(params=BUILDS)
def build(request: pytest.FixtureRequest) -> Path:
    """Give each build of the image, and fail if it is not installed."""
    executable: Path = request.param
    assert os.path.isfile(executable), f"Stockfish is not installed: {executable}"
    if executable == AVX2_EXECUTABLE and processor_lacks_avx2():
        pytest.skip("the processor has no AVX2")
    return executable


async def test_starts_identifies_itself_and_quits(build: Path) -> None:
    """NFR-DEP-02, FR-ENG-16: each build is Stockfish 19, and ends cleanly with `quit`."""
    async with running_engine(build) as engine:
        assert engine.id["name"] == "Stockfish 19"

        async with asyncio.timeout(WAIT_SECONDS):
            await engine.quit()
            assert await engine.returncode == 0


async def test_offers_the_options_of_checkmate(build: Path) -> None:
    """UCI-02, FR-ENG-16: each build offers every option that the backend sets."""
    async with running_engine(build) as engine:
        options = engine.options
        for name in ("Threads", "Hash", "Skill Level", "UCI_LimitStrength", "UCI_Elo"):
            assert name in options
        assert (options["UCI_Elo"].min, options["UCI_Elo"].max) == (1320, 3190)


async def test_returns_a_legal_move(build: Path) -> None:
    """FR-ENG-16: each build searches a normal position and answers with a legal move."""
    board = chess.Board()
    board.push_uci("e2e4")

    async with running_engine(build) as engine:
        async with asyncio.timeout(WAIT_SECONDS):
            result = await engine.play(board, SEARCH)

    assert result.move is not None
    assert result.move in board.legal_moves


async def test_finds_a_mate_in_one(build: Path) -> None:
    """FR-ENG-16: each build evaluates positions, so it has its neural network."""
    board = chess.Board("6k1/5ppp/8/8/8/8/8/R3K3 w Q - 0 1")

    async with running_engine(build) as engine:
        async with asyncio.timeout(WAIT_SECONDS):
            result = await engine.play(board, SEARCH)

    assert result.move == chess.Move.from_uci("a1a8")


def test_the_two_builds_are_different_executables() -> None:
    """FR-ENG-16: the image contains two builds, not the same one twice."""
    assert AVX2_EXECUTABLE.read_bytes() != BASELINE_EXECUTABLE.read_bytes()


async def test_the_detected_build_exists_and_answers() -> None:
    """FR-ENG-16: on this processor, detection chooses an installed build that runs."""
    executable = choose_executable(None)

    expected = BASELINE_EXECUTABLE if processor_lacks_avx2() else AVX2_EXECUTABLE
    assert executable == expected
    async with running_engine(executable) as engine:
        async with asyncio.timeout(WAIT_SECONDS):
            await engine.ping()
