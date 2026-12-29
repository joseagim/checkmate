"""Fake UCI engine with scripted behaviour. It runs as a process and uses only the standard library.

Usage: python fake_engine.py LOGS MODE [MODE...]

The first process started with a LOGS folder uses the first mode, the second one the second mode,
and so on; the last mode is repeated. Each process writes its own file in LOGS (`0.log`, `1.log`...)
with the line `start <pid> <mode>` and one line for each command received (`> <command>`).

To add a mode, write a function in the last section and add it to `MODES`.
"""

import os
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

DEFAULT_MOVE = "e7e5"
# The options of Stockfish. `Threads` has another default, because python-chess does not send an
# option that already has its value, and the tests check that the backend sets it.
HANDSHAKE = """id name Fake
option name Threads type spin default 2 min 1 max 1024
option name Hash type spin default 16 min 1 max 1024
option name MultiPV type spin default 1 min 1 max 256
option name Skill Level type spin default 20 min 0 max 20
option name UCI_LimitStrength type check default false
option name UCI_Elo type spin default 1320 min 1320 max 3190
uciok"""

LOGS = Path(sys.argv[1])


def claim_number() -> int:
    """Return the number of this process, from 0, and create its log file."""
    number = 0
    while True:
        try:
            # Only one process can create each file, also when several start at once.
            (LOGS / f"{number}.log").open("x").close()
        except FileExistsError:
            number += 1
        else:
            return number


NUMBER = claim_number()


def write_log(line: str) -> None:
    """Add a line to the log file of this process."""
    with (LOGS / f"{NUMBER}.log").open("a", encoding="utf-8") as log:
        log.write(line + "\n")


def say(text: str) -> None:
    """Send lines to the backend."""
    print(text, flush=True)


def commands() -> Iterator[str]:
    """Give each command received, until the backend closes the input."""
    for line in sys.stdin:
        command = line.rstrip("\r\n")
        write_log(f"> {command}")
        yield command


def hang() -> None:
    """Stay alive without answering, also after the input is closed: only a kill ends it."""
    while True:
        time.sleep(60)


def serve(
    on_go: Callable[[], None],
    on_ready: Callable[[], None] = lambda: say("readyok"),
    on_quit: Callable[[], None] = lambda: sys.exit(0),
) -> None:
    """Answer as an engine does, with some of its answers replaced."""
    for command in commands():
        match command.split(" ")[0]:
            case "uci":
                say(HANDSHAKE)
            case "isready":
                on_ready()
            case "go":
                on_go()
            case "quit":
                on_quit()


# Modes


def best_move(move: str) -> None:
    """Answer every search with the same move, legal or not."""
    serve(on_go=lambda: say(f"info depth 1 score cp 0 pv {move}\nbestmove {move} ponder a2a3"))


def no_move() -> None:
    """Answer every search with no move."""
    serve(on_go=lambda: say("bestmove (none)"))


def exit_at_start() -> None:
    """Exit without a word."""
    sys.exit(1)


def exit_on_go() -> None:
    """Exit when a search starts."""
    serve(on_go=lambda: sys.exit(1))


def exit_after_move() -> None:
    """Answer one search well and exit."""

    def answer() -> None:
        say(f"bestmove {DEFAULT_MOVE}")
        sys.exit(1)

    serve(on_go=answer)


def hang_at_start() -> None:
    """Never answer `uci`."""
    hang()


def hang_on_ready() -> None:
    """Do the handshake and never answer `isready`."""
    serve(on_go=hang, on_ready=hang)


def hang_on_go() -> None:
    """Start well and never answer a search."""
    serve(on_go=hang)


def hang_on_quit() -> None:
    """Search well and do not exit with `quit`."""
    serve(on_go=lambda: say(f"bestmove {DEFAULT_MOVE}"), on_quit=hang)


def slow_move() -> None:
    """Answer each search well, but only after 1.5 s."""

    def answer() -> None:
        time.sleep(1.5)
        say(f"bestmove {DEFAULT_MOVE}")

    serve(on_go=answer)


def noisy_stderr() -> None:
    """Write far more than a pipe holds to standard error, at start and in each search."""

    def make_noise() -> None:
        # Blocks for ever if nobody reads standard error.
        for _ in range(200):
            sys.stderr.write("x" * 1000 + "\n")
        sys.stderr.flush()

    def answer() -> None:
        make_noise()
        say(f"bestmove {DEFAULT_MOVE}")

    make_noise()
    serve(on_go=answer)


MODES: dict[str, Callable[[], None]] = {
    "ok": lambda: best_move(DEFAULT_MOVE),
    "illegal-move": lambda: best_move("e7e4"),
    "null-move": lambda: best_move("0000"),
    "no-move": no_move,
    "exit-at-start": exit_at_start,
    "exit-on-go": exit_on_go,
    "exit-after-move": exit_after_move,
    "hang-at-start": hang_at_start,
    "hang-on-ready": hang_on_ready,
    "hang-on-go": hang_on_go,
    "hang-on-quit": hang_on_quit,
    "slow-move": slow_move,
    "noisy-stderr": noisy_stderr,
}


def main() -> None:
    """Choose the mode of this process and run it."""
    modes = sys.argv[2:]
    mode = modes[min(NUMBER, len(modes) - 1)]
    write_log(f"start {os.getpid()} {mode}")
    MODES[mode]()


if __name__ == "__main__":
    main()
