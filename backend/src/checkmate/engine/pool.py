"""Pools of long-lived engine processes (requirements, section 5.2, and D-47)."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from contextvars import Context
from dataclasses import dataclass

import chess.engine

from checkmate.common.config import EngineSettings
from checkmate.common.errors import ApiError, ErrorCode

logger = logging.getLogger(__name__)

# Fixed for every engine process (FR-ENG-04).
PROCESS_OPTIONS = {"Threads": 1, "Hash": 64}
# How long a process has to exit after `quit`, and then after being killed (FR-ENG-11).
EXIT_TIMEOUT_S = 2.0


class EngineUnavailableError(ApiError):
    """No engine could do the work: 503 `ENGINE_UNAVAILABLE`."""

    def __init__(self) -> None:
        super().__init__(ErrorCode.ENGINE_UNAVAILABLE)


class EngineStartError(Exception):
    """An engine process could not be started."""


# What makes an attempt fail (FR-ENG-09): the process did not start, it closed or gave a wrong
# answer, its pipes broke, or it did not answer in time. `TimeoutError` is a kind of `OSError`, and
# is named to make that last case visible. Anything else is an error of this application.
ATTEMPT_FAILURES = (EngineStartError, chess.engine.EngineError, OSError, TimeoutError)


@dataclass(eq=False)
class EngineProcess:
    """A running engine."""

    transport: asyncio.SubprocessTransport
    protocol: chess.engine.UciProtocol

    @property
    def pid(self) -> int | None:
        """Identifier of the process, for the log."""
        return self.transport.get_pid()

    @property
    def has_exited(self) -> bool:
        """Tell whether the process has ended by itself."""
        return self.transport.get_returncode() is not None

    def kill(self) -> None:
        """Kill the process if it is still running, without waiting."""
        self.transport.close()

    async def quit(self) -> None:
        """Shut the process down with `quit`, and kill it if it does not exit in time."""
        try:
            async with asyncio.timeout(EXIT_TIMEOUT_S):
                await self.protocol.quit()
        except TimeoutError:
            logger.warning("Engine process %s did not exit after quit: killed", self.pid)
        finally:
            self.kill()

    async def wait_until_gone(self) -> None:
        """Wait for the end of a process that has been told to exit or killed."""
        await asyncio.wait([self.protocol.returncode], timeout=EXIT_TIMEOUT_S)


@dataclass(eq=False)
class Place:
    """A place of a pool. It is empty until a start ends well, and again after a failure."""

    engine: EngineProcess | None = None


def describe(error: BaseException) -> str:
    """Describe a failure for the log."""
    if isinstance(error, NotImplementedError):
        return (
            "this event loop cannot start processes, which happens on Windows when Uvicorn runs "
            "with --reload; run the backend in Docker, or without --reload"
        )
    if isinstance(error, TimeoutError):
        return "it did not answer in time"
    return f"{type(error).__name__}: {error}"


class EnginePool:
    """A fixed number of places, each with an engine process that is reused between requests.

    A request takes a place, uses its engine and gives the place back. The engine stays in the
    place only after a use that ended well; after any other end the process is killed and the place
    goes back empty, to be filled by the next request that takes it.
    """

    def __init__(
        self, name: str, command: Sequence[str], size: int, settings: EngineSettings
    ) -> None:
        self._name = name
        self._command = list(command)
        self._acquire_timeout_s = settings.pool.acquire_timeout_ms / 1000
        self._start_timeout_s = settings.start_timeout_ms / 1000
        self._margin_s = settings.timeout_margin_ms / 1000
        self._attempts = 1 + settings.retries
        self._places = [Place() for _ in range(size)]
        self._free: asyncio.Queue[Place] = asyncio.Queue()
        self._warm_ups: list[asyncio.Task[None]] = []
        # Starts in progress: the time limit of each one, and the event that tells its end.
        self._starts: dict[asyncio.Timeout, asyncio.Event] = {}
        # Every process that has done the UCI handshake and has not ended yet, also those already
        # killed. If the handshake fails or is cancelled, `popen_uci` kills the process itself and
        # gives no reference to it, so it is never here.
        self._processes: set[EngineProcess] = set()
        self._closed = False

    def start(self) -> None:
        """Start the engines in the background (FR-ENG-18). Each place is free once it ends."""
        self._warm_ups = [asyncio.create_task(self._warm_up(place)) for place in self._places]

    async def run[T](
        self, use: Callable[[chess.engine.UciProtocol], Awaitable[T]], search_s: float
    ) -> T:
        """Run `use` with an engine of the pool, and repeat it with a new one if it fails.

        `use` receives a ready engine, and has `search_s` plus the margin to end (FR-ENG-08).
        Raise `EngineUnavailableError` if no place is free in time or every attempt fails.
        """
        place = await self._acquire()
        try:
            for attempt in range(1, self._attempts + 1):
                try:
                    return await self._attempt(place, use, search_s + self._margin_s)
                except ATTEMPT_FAILURES as error:
                    if self._closed:
                        break
                    logger.warning(
                        "Engine attempt %d of %d failed in pool %s: %s",
                        attempt,
                        self._attempts,
                        self._name,
                        error if isinstance(error, EngineStartError) else describe(error),
                    )
            if not self._closed:
                logger.error("Engine unavailable in pool %s: every attempt failed", self._name)
            raise EngineUnavailableError
        finally:
            self._release(place)

    async def close(self) -> None:
        """Refuse new uses and end every process (FR-ENG-11).

        Wait until the processes that did the UCI handshake are gone. One that is still in it is
        killed at once by `popen_uci`, but nobody waits for its end.
        """
        self._closed = True
        # Requests that wait for a place stop waiting.
        self._free.shutdown(immediate=True)
        for warm_up in self._warm_ups:
            warm_up.cancel()
        await asyncio.gather(*self._warm_ups, return_exceptions=True)
        # The starts that remain belong to requests: they end now as if their time were over.
        starts = list(self._starts.items())
        for limit, _ in starts:
            if not limit.expired():
                limit.reschedule(asyncio.get_running_loop().time())
        await asyncio.gather(*(ended.wait() for _, ended in starts))
        await asyncio.gather(*(self._stop(engine) for engine in list(self._processes)))

    async def _warm_up(self, place: Place) -> None:
        """Start the engine of a place, and make the place free in any case."""
        try:
            place.engine = await self._start_engine()
        except EngineStartError as error:
            logger.warning(
                "Pool %s has a place without an engine, and the next request will start it: %s",
                self._name,
                error,
            )
        finally:
            self._release(place)

    async def _acquire(self) -> Place:
        """Take a place, waiting for a free one if necessary (FR-ENG-14)."""
        try:
            async with asyncio.timeout(self._acquire_timeout_s):
                return await self._free.get()
        except TimeoutError:
            logger.warning("Engine unavailable in pool %s: no place was free in time", self._name)
            raise EngineUnavailableError from None
        except asyncio.QueueShutDown:
            raise EngineUnavailableError from None

    def _release(self, place: Place) -> None:
        """Give a place back. After the close nobody takes it, and `close` ends its engine."""
        if not self._closed:
            self._free.put_nowait(place)

    async def _attempt[T](
        self,
        place: Place,
        use: Callable[[chess.engine.UciProtocol], Awaitable[T]],
        limit_s: float,
    ) -> T:
        """Do the work once, and keep the engine in the place only if it ends well."""
        if place.engine is not None and place.engine.has_exited:
            # It died while it was free. The place counts as empty, not as a failed attempt.
            logger.warning("Engine process %s of pool %s had exited", place.engine.pid, self._name)
            self._discard(place)
        if place.engine is None:
            place.engine = await self._start_engine()
        ended_well = False
        try:
            async with asyncio.timeout(limit_s):
                result = await use(place.engine.protocol)
            ended_well = True
            return result
        finally:
            # Also after a cancellation: that engine may still be searching.
            if not ended_well:
                self._discard(place)

    def _discard(self, place: Place) -> None:
        """Kill the engine of a place and leave the place empty."""
        engine, place.engine = place.engine, None
        if engine is not None:
            logger.info("Engine process %s of pool %s discarded", engine.pid, self._name)
            engine.kill()

    async def _start_engine(self) -> EngineProcess:
        """Start a process and wait until it is ready (FR-ENG-04, FR-ENG-18)."""
        if self._closed:
            raise EngineStartError("the pool is closed")
        started_at = time.monotonic()
        ended = asyncio.Event()
        engine: EngineProcess | None = None
        try:
            async with asyncio.timeout(self._start_timeout_s) as limit:
                self._starts[limit] = ended
                try:
                    # Its own process group: a Ctrl+C in the console does not reach the engine.
                    # What python-chess logs about the output of this process, such as its
                    # standard error, always carries the identifier of the request that starts it,
                    # also during later requests. The pid in those lines tells the process.
                    transport, protocol = await chess.engine.popen_uci(self._command, setpgrp=True)
                    engine = self._register(EngineProcess(transport, protocol))
                    await protocol.configure(PROCESS_OPTIONS)
                    await protocol.ping()
                except BaseException:
                    # `popen_uci` cleans up its own failures, but not those of the next steps.
                    if engine is not None:
                        engine.kill()
                    raise
                finally:
                    del self._starts[limit]
                    ended.set()
        except Exception as error:
            raise EngineStartError(f"the engine did not start: {describe(error)}") from error
        logger.info(
            "Engine process %s of pool %s started in %d ms",
            engine.pid,
            self._name,
            (time.monotonic() - started_at) * 1000,
        )
        return engine

    def _register(self, engine: EngineProcess) -> EngineProcess:
        """Remember a process until it ends, by itself or not, and log that end."""

        def forget(returncode: asyncio.Future[int]) -> None:
            logger.info(
                "Engine process %s of pool %s ended with code %d",
                engine.pid,
                self._name,
                returncode.result(),
            )
            self._processes.discard(engine)
            # Frees the transport of a process that ended by itself.
            engine.transport.close()

        self._processes.add(engine)
        # In an empty context: the request that started the process may be long gone.
        engine.protocol.returncode.add_done_callback(forget, context=Context())
        return engine

    async def _stop(self, engine: EngineProcess) -> None:
        """End a process and wait until it is gone, whatever its state."""
        if not engine.transport.is_closing():
            try:
                await engine.quit()
            except Exception:
                logger.exception("Engine process %s could not quit: killed", engine.pid)
        await engine.wait_until_gone()
