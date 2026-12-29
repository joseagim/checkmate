"""Fixtures shared by every test."""

import os
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from checkmate.common.config import EnginePoolSettings, EngineSettings

FAKE_ENGINE = Path(__file__).parent / "fake_engine" / "fake_engine.py"
# Groups of properties. Each one may also be written as a single JSON value (`API={...}`).
CONFIGURATION_GROUPS = {"API", "ENGINE", "SECURITY"}


@pytest.fixture
def anyio_backend() -> str:
    """Run the asynchronous tests on asyncio only, as the server does."""
    return "asyncio"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the configuration of the developer's machine out of the tests."""
    for name in list(os.environ):
        if name.upper().split("__")[0] in CONFIGURATION_GROUPS:
            monkeypatch.delenv(name)


class FakeEngine:
    """The fake engine as a command, and what its processes received."""

    def __init__(self, logs: Path, modes: tuple[str, ...]) -> None:
        self.logs = logs
        logs.mkdir()
        # -S and -E only make it start sooner.
        self.command = [sys.executable, "-S", "-E", str(FAKE_ENGINE), str(logs), *modes]

    @property
    def lines(self) -> list[str]:
        """Every line of the log files, one process after another."""
        files = sorted(self.logs.glob("*.log"), key=lambda file: int(file.stem))
        return [line for file in files for line in file.read_text(encoding="utf-8").splitlines()]

    @property
    def received(self) -> list[str]:
        """The commands received, one process after another."""
        return [line.removeprefix("> ") for line in self.lines if line.startswith("> ")]

    @property
    def pids(self) -> list[int]:
        """The identifier of each process started, in order."""
        return [int(line.split(" ")[1]) for line in self.lines if line.startswith("start ")]


@pytest.fixture
def fake_engine(tmp_path: Path) -> Callable[..., FakeEngine]:
    """Build a fake engine from the mode of each of its processes (see `fake_engine.py`)."""

    def build(*modes: str) -> FakeEngine:
        return FakeEngine(tmp_path / "engine-logs", modes)

    return build


@pytest.fixture
def engine_settings() -> EngineSettings:
    """Short limits, but with room for a slow start of the Python of the fake engine."""
    return EngineSettings(
        pool=EnginePoolSettings(acquire_timeout_ms=5000),
        start_timeout_ms=10_000,
        timeout_margin_ms=1000,
    )
