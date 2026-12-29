"""Tests of the engine pool, with processes of the fake engine."""

import asyncio
import logging
import os
import sys
import time
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

import chess
import chess.engine
import pytest

from checkmate.common.config import EnginePoolSettings, EngineSettings
from checkmate.engine.pool import EnginePool, EngineUnavailableError
from checkmate.engine.service import find_best_move
from tests.conftest import FakeEngine

pytestmark = pytest.mark.anyio

FakeEngineFactory = Callable[..., FakeEngine]

BOARD = chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1")
E7E5 = chess.Move.from_uci("e7e5")
MOVETIME_MS = 100
# A limit that a test expects to run out.
SHORT_MS = 300
# Upper bound of every wait of a test.
WAIT_S = 20


def is_alive(pid: int) -> bool:
    """Tell whether a process is running."""
    if sys.platform == "win32":
        import ctypes

        synchronize, wait_timeout = 0x100000, 0x102
        handle = ctypes.windll.kernel32.OpenProcess(synchronize, False, pid)
        if not handle:
            return False
        try:
            running: bool = ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == wait_timeout
            return running
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    else:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True


async def wait_until(condition: Callable[[], bool]) -> None:
    """Wait for something that other processes do."""
    async with asyncio.timeout(WAIT_S):
        # Other processes cannot set an event of this one.
        while not condition():  # noqa: ASYNC110
            await asyncio.sleep(0.01)


@asynccontextmanager
async def running_pool(
    command: Sequence[str], settings: EngineSettings, size: int = 1
) -> AsyncIterator[EnginePool]:
    """Start a pool and close it in any case."""
    pool = EnginePool("test", command, size, settings)
    pool.start()
    try:
        yield pool
    finally:
        async with asyncio.timeout(WAIT_S):
            await pool.close()


async def wait_until_ready(pool: EnginePool, size: int = 1) -> None:
    """Wait until the background starts have ended. An engine logs `isready` before that."""
    await wait_until(lambda: pool._free.qsize() == size)


@asynccontextmanager
async def spawned_processes(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[list[int]]:
    """Record every process python-chess starts, also one killed before it could log.

    On leaving, wait until the event loop has seen each of them end. python-chess does not wait for
    a process cancelled during the handshake, and a loop closed at once would warn that it is still
    running.
    """
    pids: list[int] = []
    transports: list[asyncio.SubprocessTransport] = []
    real = chess.engine.UciProtocol.connection_made

    def connection_made(
        protocol: chess.engine.UciProtocol, transport: asyncio.SubprocessTransport
    ) -> None:
        pid = transport.get_pid()
        assert pid is not None
        pids.append(pid)
        transports.append(transport)
        real(protocol, transport)

    with monkeypatch.context() as patch:
        patch.setattr(chess.engine.UciProtocol, "connection_made", connection_made)
        yield pids
    # The transport, not `protocol.returncode`, which is never set for a process cancelled
    # while it was being launched.
    await wait_until(lambda: all(each.get_returncode() is not None for each in transports))
    # A moment for the loop to close the pipes.
    await asyncio.sleep(0.1)


@asynccontextmanager
async def late_answers_tolerated() -> AsyncIterator[None]:
    """Ignore an error inside python-chess, for tests that cancel at moments chosen blindly.

    If the answer to a cancelled `uci` or `isready` is already on its way, python-chess sets the
    result of a cancelled future, and the event loop reports the `InvalidStateError`. The process
    is killed in any case.
    """
    loop = asyncio.get_running_loop()
    previous = loop.get_exception_handler()

    def handle(loop: asyncio.AbstractEventLoop, context: dict[str, object]) -> None:
        if isinstance(context.get("exception"), asyncio.InvalidStateError):
            return
        if previous is None:
            loop.default_exception_handler(context)
        else:
            previous(loop, context)

    loop.set_exception_handler(handle)
    try:
        yield
    finally:
        loop.set_exception_handler(previous)


async def search(pool: EnginePool) -> chess.Move | None:
    """Search the position of the tests."""
    async with asyncio.timeout(WAIT_S):
        return await find_best_move(pool, BOARD, MOVETIME_MS)


async def test_one_process_serves_every_request(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-01, 04, 06, 07: one process, prepared once, receives each search as a new game."""
    engine = fake_engine("ok")
    async with running_pool(engine.command, engine_settings) as pool:
        assert await search(pool) == E7E5
        assert await search(pool) == E7E5

    searching = ["ucinewgame", "isready", f"position fen {BOARD.fen()}", "go movetime 100"]
    assert engine.received == [
        "uci",
        "setoption name Threads value 1",
        "setoption name Hash value 64",
        "isready",
        *searching,
        *searching,
        "quit",
    ]
    assert len(engine.pids) == 1


@pytest.mark.parametrize(
    "mode", ["illegal-move", "null-move", "no-move", "exit-on-go", "hang-on-go"]
)
async def test_failed_search_is_repeated_with_a_new_process(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    caplog: pytest.LogCaptureFixture,
    mode: str,
) -> None:
    """FR-ENG-08, 09, NFR-REL-04: the process is replaced, the search repeated, and it is logged."""
    engine = fake_engine(mode, "ok")
    async with running_pool(engine.command, engine_settings) as pool:
        assert await search(pool) == E7E5
        first, second = engine.pids
        await wait_until(lambda: not is_alive(first))
        assert is_alive(second)
        assert await search(pool) == E7E5

    assert len(engine.pids) == 2
    assert [text for text in caplog.messages if "attempt 1 of 2 failed" in text]


@pytest.mark.parametrize("retries", [0, 1, 2])
async def test_retries_are_limited(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    caplog: pytest.LogCaptureFixture,
    retries: int,
) -> None:
    """FR-ENG-09: after `engine.retries` repetitions the engine is unavailable."""
    engine = fake_engine("exit-on-go")
    settings = engine_settings.model_copy(update={"retries": retries})
    async with running_pool(engine.command, settings) as pool:
        with pytest.raises(EngineUnavailableError):
            await search(pool)

    assert len(engine.pids) == 1 + retries
    errors = [record.getMessage() for record in caplog.records if record.levelname == "ERROR"]
    assert errors == ["Engine unavailable in pool test: every attempt failed"]


@pytest.mark.parametrize("mode", ["exit-at-start", "hang-at-start", "hang-on-ready"])
async def test_failed_start_leaves_a_place_that_recovers(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings, mode: str
) -> None:
    """FR-ENG-18: a failed start leaves no process, and the next request fills the place."""
    engine = fake_engine(mode, "ok")
    settings = engine_settings.model_copy(update={"start_timeout_ms": 3000})
    async with running_pool(engine.command, settings) as pool:
        await wait_until_ready(pool)
        # The short limit is only for the engine that hangs; the good one gets all the time.
        pool._start_timeout_s = WAIT_S
        assert await search(pool) == E7E5
        first, _ = engine.pids
        await wait_until(lambda: not is_alive(first))


async def test_missing_executable_recovers_without_a_restart(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings, tmp_path: Path
) -> None:
    """FR-ENG-18: the backend recovers when the engine appears."""
    engine = fake_engine("ok")
    script = Path(engine.command[3])
    installed = tmp_path / "engine.py"
    content = script.read_bytes()  # noqa: ASYNC240  # nothing else runs yet
    command = [str(installed) if part == str(script) else part for part in engine.command]
    async with running_pool(command, engine_settings) as pool:
        with pytest.raises(EngineUnavailableError):
            await search(pool)
        installed.write_bytes(content)
        assert await search(pool) == E7E5


async def test_executable_that_does_not_exist_is_unavailable(
    engine_settings: EngineSettings, tmp_path: Path
) -> None:
    """FR-ENG-18: without the executable the engine is unavailable."""
    async with running_pool([str(tmp_path / "missing")], engine_settings) as pool:
        with pytest.raises(EngineUnavailableError):
            await search(pool)


async def test_process_that_died_while_free_is_not_a_failed_attempt(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-18: a place whose process has died is filled, even without retries."""
    engine = fake_engine("exit-after-move", "ok")
    settings = engine_settings.model_copy(update={"retries": 0})
    async with running_pool(engine.command, settings) as pool:
        assert await search(pool) == E7E5
        # The event loop learns of the exit a moment after the process ends.
        await wait_until(lambda: not pool._processes)
        assert await search(pool) == E7E5


async def test_busy_pool_answers_after_the_wait(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-14: a request without a free place waits up to the limit, and the place survives."""
    release = asyncio.Event()

    async def hold(engine: chess.engine.UciProtocol) -> None:
        await release.wait()

    engine = fake_engine("ok")
    settings = engine_settings.model_copy(
        update={"pool": EnginePoolSettings(acquire_timeout_ms=SHORT_MS)}
    )
    async with running_pool(engine.command, settings) as pool:
        await wait_until_ready(pool)
        # It keeps the only place until the test says so.
        busy = asyncio.create_task(pool.run(hold, WAIT_S))
        await wait_until(lambda: pool._free.empty())
        started_at = time.monotonic()
        with pytest.raises(EngineUnavailableError):
            await search(pool)
        assert SHORT_MS / 1000 * 0.9 <= time.monotonic() - started_at
        assert not busy.done()
        release.set()
        await busy

        assert await search(pool) == E7E5


async def test_places_work_at_the_same_time(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-02, 03: two places are two processes, each with one thread."""
    engine = fake_engine("ok")
    async with running_pool(engine.command, engine_settings, size=2) as pool:
        await wait_until(lambda: engine.received.count("isready") == 2)
        moves = await asyncio.gather(*(search(pool) for _ in range(6)))

    assert moves == [E7E5] * 6
    assert len(set(engine.pids)) == 2
    assert engine.received.count("setoption name Threads value 1") == 2


async def test_close_quits_and_waits(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-11: every process receives `quit` and is gone when the close ends."""
    engine = fake_engine("ok")
    async with running_pool(engine.command, engine_settings, size=2) as pool:
        await wait_until_ready(pool, size=2)

    assert engine.received.count("quit") == 2
    assert not any(is_alive(pid) for pid in engine.pids)


async def test_close_kills_an_engine_that_ignores_quit(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-11: a process that does not exit in 2 s is killed."""
    engine = fake_engine("hang-on-quit")
    async with running_pool(engine.command, engine_settings) as pool:
        await search(pool)
        started_at = time.monotonic()

    assert 1.9 <= time.monotonic() - started_at < 6
    await wait_until(lambda: not is_alive(engine.pids[0]))


@pytest.mark.parametrize("mode", ["hang-at-start", "hang-on-ready"])
async def test_close_during_the_background_start(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """FR-ENG-11, 18: the close does not wait for a start, and leaves no process."""
    engine = fake_engine(mode)
    async with spawned_processes(monkeypatch):
        async with running_pool(engine.command, engine_settings):
            await wait_until(lambda: len(engine.pids) == 1)
            started_at = time.monotonic()

        assert time.monotonic() - started_at < 5
        await wait_until(lambda: not is_alive(engine.pids[0]))


@pytest.mark.parametrize(
    ("modes", "command"),
    [
        pytest.param(("hang-on-go",), "go movetime 100", id="search"),
        pytest.param(("exit-at-start", "hang-on-ready"), "isready", id="start"),
    ],
)
async def test_close_ends_the_requests_in_progress(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    modes: tuple[str, ...],
    command: str,
) -> None:
    """FR-ENG-11: the request with a place and the one that waits end, without a new process."""
    engine = fake_engine(*modes)
    # Limits far longer than the test: only the close can end the start or the search.
    settings = engine_settings.model_copy(
        update={"timeout_margin_ms": 600_000, "start_timeout_ms": 600_000}
    )
    async with running_pool(engine.command, settings) as pool:
        requests = [asyncio.create_task(search(pool)) for _ in range(2)]
        await wait_until(lambda: command in engine.received)

    async with asyncio.timeout(1):
        results = await asyncio.gather(*requests, return_exceptions=True)
    assert [type(result) for result in results] == [EngineUnavailableError] * 2
    assert len(engine.pids) == len(modes)
    await wait_until(lambda: not any(is_alive(pid) for pid in engine.pids))
    with pytest.raises(EngineUnavailableError):
        await search(pool)


async def test_close_tolerates_an_engine_that_already_died(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-11: a dead process does not stop the close."""
    engine = fake_engine("exit-after-move")
    async with running_pool(engine.command, engine_settings) as pool:
        await search(pool)
        await wait_until(lambda: not is_alive(engine.pids[0]))


async def test_error_of_the_application_does_not_keep_the_engine(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-09: any end but a good one discards the process, and is not hidden as a 503."""

    async def broken_use(engine: chess.engine.UciProtocol) -> None:
        raise LookupError

    engine = fake_engine("ok")
    async with running_pool(engine.command, engine_settings) as pool:
        with pytest.raises(LookupError):
            await pool.run(broken_use, 1)
        assert await search(pool) == E7E5

    assert len(engine.pids) == 2


async def test_event_loop_without_processes_is_explained(
    monkeypatch: pytest.MonkeyPatch,
    engine_settings: EngineSettings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Section 2.4: with `--reload` on Windows the log gives the cause and the solution."""

    async def not_implemented(*args: object, **kwargs: object) -> None:
        # What asyncio's SelectorEventLoop raises on Windows.
        raise NotImplementedError

    monkeypatch.setattr(chess.engine, "popen_uci", not_implemented)
    async with running_pool(["engine"], engine_settings) as pool:
        with pytest.raises(EngineUnavailableError):
            await search(pool)

    assert [text for text in caplog.messages if "--reload" in text and "Docker" in text]


async def test_life_of_a_process_is_logged(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """NFR-REL-04: the log shows the start and the stop of each process."""
    caplog.set_level(logging.INFO, logger="checkmate")
    async with running_pool(fake_engine("ok").command, engine_settings) as pool:
        await search(pool)

    started, ended = caplog.messages
    assert "started in" in started
    assert ended.endswith("ended with code 0")


@pytest.mark.parametrize(
    "options",
    [
        pytest.param({"Skill Level": 3}, id="skill"),
        pytest.param({"UCI_LimitStrength": True, "UCI_Elo": 1500}, id="elo"),
    ],
)
async def test_every_option_of_a_use_is_restored(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    options: dict[str, int | bool],
) -> None:
    """FR-ENG-05: after a use with options the engine has its defaults again."""
    engine = fake_engine("ok")
    async with running_pool(engine.command, engine_settings) as pool:
        await find_best_move(pool, BOARD, MOVETIME_MS, options)
        await search(pool)

    defaults = {"Skill Level": "20", "UCI_LimitStrength": "false", "UCI_Elo": "1320"}
    second_search = len(engine.received) - 1 - engine.received[::-1].index("ucinewgame")
    for name, value in options.items():
        prefix = f"setoption name {name} value "
        sent = [line for line in engine.received if line.startswith(prefix)]
        assert sent == [prefix + str(value).lower(), prefix + defaults[name]]
        # Restored before the second search starts.
        assert engine.received.index(sent[-1]) < second_search


@pytest.mark.parametrize(
    "fen",
    [
        pytest.param("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3", id="mate"),
        pytest.param("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", id="stalemate"),
    ],
)
async def test_finished_position_sends_nothing_to_a_ready_engine(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings, fen: str
) -> None:
    """FR-ENG-13: neither `position` nor `go` is sent when there are no legal moves."""
    engine = fake_engine("ok")
    async with running_pool(engine.command, engine_settings) as pool:
        await wait_until_ready(pool)
        assert await find_best_move(pool, chess.Board(fen), MOVETIME_MS) is None

    assert not [line for line in engine.received if line.startswith(("position", "go"))]


async def test_search_has_the_movetime_and_the_margin(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-08: an answer later than the margin, but within movetime plus margin, is good."""
    engine = fake_engine("slow-move")
    settings = engine_settings.model_copy(update={"timeout_margin_ms": 500, "retries": 0})
    async with running_pool(engine.command, settings) as pool:
        async with asyncio.timeout(WAIT_S):
            assert await find_best_move(pool, BOARD, 3000) == E7E5


async def test_silent_search_is_given_up_after_movetime_and_margin(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-08: the wait is neither shorter than movetime plus margin nor endless."""
    engine = fake_engine("hang-on-go")
    settings = engine_settings.model_copy(update={"timeout_margin_ms": 500, "retries": 0})
    async with running_pool(engine.command, settings) as pool:
        await wait_until(lambda: "isready" in engine.received)
        started_at = time.monotonic()
        with pytest.raises(EngineUnavailableError):
            async with asyncio.timeout(WAIT_S):
                await find_best_move(pool, BOARD, 1500)
        elapsed = time.monotonic() - started_at

    assert 1.9 <= elapsed < 10


async def test_standard_error_is_always_read(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """FR-ENG-10: 200 KB on standard error at start and in each search block nothing."""
    caplog.set_level(logging.CRITICAL, logger="chess.engine")
    engine = fake_engine("noisy-stderr")
    settings = engine_settings.model_copy(update={"retries": 0})
    async with running_pool(engine.command, settings) as pool:
        assert await search(pool) == E7E5
        assert await search(pool) == E7E5

    assert len(engine.pids) == 1


@pytest.mark.parametrize("retries", [0, 2])
async def test_start_that_always_fails_is_tried_a_limited_number_of_times(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings, retries: int
) -> None:
    """FR-ENG-09, 18: one background start, then 1 + retries per request, and no loop."""
    engine = fake_engine("exit-at-start")
    settings = engine_settings.model_copy(update={"retries": retries})
    async with running_pool(engine.command, settings) as pool:
        with pytest.raises(EngineUnavailableError):
            await search(pool)
        assert len(engine.pids) == 2 + retries
        # Nothing retries in the background.
        await asyncio.sleep(0.5)
        assert len(engine.pids) == 2 + retries
        with pytest.raises(EngineUnavailableError):
            await search(pool)

    assert len(engine.pids) == 3 + 2 * retries


async def test_requests_in_line_are_all_served(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-14: with one place, waiting requests get it one at a time when it is free."""
    release = asyncio.Event()
    inside = 0
    most_inside = 0

    async def use(engine: chess.engine.UciProtocol) -> str:
        nonlocal inside, most_inside
        inside += 1
        most_inside = max(most_inside, inside)
        await release.wait()
        inside -= 1
        return "done"

    engine = fake_engine("ok")
    async with running_pool(engine.command, engine_settings) as pool:
        async with asyncio.timeout(WAIT_S):
            requests = [asyncio.create_task(pool.run(use, 10)) for _ in range(5)]
            await wait_until(lambda: inside == 1)
            assert not any(request.done() for request in requests)
            release.set()
            assert await asyncio.gather(*requests) == ["done"] * 5

    assert most_inside == 1
    assert len(engine.pids) == 1


async def test_two_places_search_in_parallel(
    fake_engine: FakeEngineFactory, engine_settings: EngineSettings
) -> None:
    """FR-ENG-02, 03: two searches are inside two engines at the same moment."""
    engine = fake_engine("hang-on-go")
    settings = engine_settings.model_copy(update={"timeout_margin_ms": 60_000})
    async with running_pool(engine.command, settings, size=2) as pool:
        requests = [asyncio.create_task(search(pool)) for _ in range(2)]
        # Neither engine ever answers, so both `go` can only arrive if both work at once.
        await wait_until(lambda: engine.received.count("go movetime 100") == 2)
        assert not any(request.done() for request in requests)
        for request in requests:
            request.cancel()
        await asyncio.gather(*requests, return_exceptions=True)


@pytest.mark.parametrize("cancelled", [(0,), (1,), (0, 1)], ids=["first", "last", "both"])
async def test_cancelled_waiter_does_not_lose_the_place(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    cancelled: tuple[int, ...],
) -> None:
    """FR-ENG-09, 14: cancelling a request that waits for a place leaves the pool whole."""
    release = asyncio.Event()
    holding = asyncio.Event()

    async def hold(engine: chess.engine.UciProtocol) -> None:
        holding.set()
        await release.wait()

    engine = fake_engine("ok")
    async with running_pool(engine.command, engine_settings) as pool:
        async with asyncio.timeout(WAIT_S):
            holder = asyncio.create_task(pool.run(hold, 10))
            await holding.wait()
            waiters = [asyncio.create_task(search(pool)) for _ in range(2)]
            # One turn of the loop takes each of them to the queue.
            await asyncio.sleep(0.05)
            for index in cancelled:
                waiters[index].cancel()
            release.set()
            await holder
            results = await asyncio.gather(*waiters, return_exceptions=True)
            assert await search(pool) == E7E5

    for index, result in enumerate(results):
        if index in cancelled:
            assert isinstance(result, asyncio.CancelledError)
        else:
            assert result == E7E5
    assert len(engine.pids) == 1


@pytest.mark.parametrize("others", [0, 1], ids=["only-waiter", "another-behind"])
async def test_waiter_cancelled_just_as_the_place_is_freed(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    monkeypatch: pytest.MonkeyPatch,
    others: int,
) -> None:
    """FR-ENG-09, 14: a waiter already woken and then cancelled passes the place on."""
    release = asyncio.Event()
    holding = asyncio.Event()

    async def hold(engine: chess.engine.UciProtocol) -> None:
        holding.set()
        await release.wait()

    engine = fake_engine("ok")
    async with running_pool(engine.command, engine_settings) as pool:
        async with asyncio.timeout(WAIT_S):
            holder = asyncio.create_task(pool.run(hold, 10))
            await holding.wait()
            waiters = [asyncio.create_task(search(pool)) for _ in range(1 + others)]
            await asyncio.sleep(0.05)
            real_release = pool._release
            cancellations: list[bool] = []

            def release_and_cancel(*args: object) -> None:
                monkeypatch.setattr(pool, "_release", real_release)
                real_release(*args)  # type: ignore[arg-type]
                cancellations.append(waiters[0].cancel())

            monkeypatch.setattr(pool, "_release", release_and_cancel)
            release.set()
            await holder
            results = await asyncio.gather(*waiters, return_exceptions=True)
            assert await search(pool) == E7E5

    assert cancellations == [True]
    assert isinstance(results[0], asyncio.CancelledError)
    assert results[1:] == [E7E5] * others


@pytest.mark.parametrize(
    ("modes", "command", "count"),
    [
        pytest.param(("exit-at-start", "hang-on-go", "ok"), "go movetime 100", 1, id="search"),
        pytest.param(("exit-at-start", "hang-on-ready", "ok"), "isready", 1, id="start"),
        pytest.param(("exit-at-start", "hang-at-start", "ok"), "uci", 0, id="handshake"),
        pytest.param(("exit-on-go", "hang-on-go", "ok"), "go movetime 100", 2, id="retry-search"),
        pytest.param(("exit-on-go", "hang-at-start", "ok"), "uci", 1, id="retry-handshake"),
        pytest.param(("exit-on-go", "hang-on-ready", "ok"), "isready", 3, id="retry-ready"),
    ],
)
async def test_cancellation_during_a_start_or_a_retry(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    monkeypatch: pytest.MonkeyPatch,
    modes: tuple[str, ...],
    command: str,
    count: int,
) -> None:
    """FR-ENG-09: a cancellation at any stage kills the process, propagates and keeps the place."""
    engine = fake_engine(*modes)
    settings = engine_settings.model_copy(update={"timeout_margin_ms": 60_000})
    async with spawned_processes(monkeypatch), running_pool(engine.command, settings) as pool:
        request = asyncio.create_task(search(pool))
        await wait_until(lambda: len(engine.pids) == 2 and engine.received.count(command) == count)
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            async with asyncio.timeout(WAIT_S):
                await request

        await wait_until(lambda: not any(is_alive(pid) for pid in engine.pids))
        assert await search(pool) == E7E5


async def test_cancellation_at_any_moment_leaves_no_process(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-ENG-09, 11: whenever the cancel arrives, the pool keeps its place and no orphan."""

    async def fail(uci: chess.engine.UciProtocol) -> None:
        raise LookupError

    engine = fake_engine("ok")
    # Turns of the loop first, which fall inside the launch of the process, and then seconds.
    delays: list[float] = [*range(12), 0.01, 0.02, 0.05, 0.1, 0.2]
    async with spawned_processes(monkeypatch) as pids, late_answers_tolerated():
        async with running_pool(engine.command, engine_settings) as pool:
            for delay in delays:
                # Leaves the place empty, so that the next request starts a process.
                with pytest.raises(LookupError):
                    async with asyncio.timeout(WAIT_S):
                        await pool.run(fail, 10)
                request = asyncio.create_task(search(pool))
                if isinstance(delay, int):
                    for _ in range(delay):
                        await asyncio.sleep(0)
                else:
                    await asyncio.sleep(delay)
                request.cancel()
                await asyncio.gather(request, return_exceptions=True)
            assert await search(pool) == E7E5

        await wait_until(lambda: not any(is_alive(pid) for pid in pids))
    assert len(pids) > 1


@pytest.mark.parametrize(
    "delay", [0, 1, 3, 8, 0.02, 0.1], ids=["0", "1-turn", "3-turns", "8-turns", "20ms", "100ms"]
)
async def test_close_at_any_moment_of_the_start_leaves_no_process(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    monkeypatch: pytest.MonkeyPatch,
    delay: float,
) -> None:
    """FR-ENG-11, 18: the close ends the background starts, whenever it arrives."""
    engine = fake_engine("ok")
    async with spawned_processes(monkeypatch) as pids, late_answers_tolerated():
        async with running_pool(engine.command, engine_settings, size=3):
            if isinstance(delay, int):
                for _ in range(delay):
                    await asyncio.sleep(0)
            else:
                await asyncio.sleep(delay)

        await wait_until(lambda: not any(is_alive(pid) for pid in pids))


async def test_close_does_not_wait_for_the_handshake_of_a_request(
    fake_engine: FakeEngineFactory,
    engine_settings: EngineSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-ENG-11, 18: a handshake made by a request ends with the close, not with its limit."""
    engine = fake_engine("exit-at-start", "hang-at-start")
    # Far longer than the test, so that only the close can end the start.
    settings = engine_settings.model_copy(update={"start_timeout_ms": 600_000})
    async with spawned_processes(monkeypatch):
        async with running_pool(engine.command, settings) as pool:
            request = asyncio.create_task(search(pool))
            await wait_until(lambda: len(engine.pids) == 2)

        with pytest.raises(EngineUnavailableError):
            async with asyncio.timeout(WAIT_S):
                await request
        await wait_until(lambda: not any(is_alive(pid) for pid in engine.pids))
