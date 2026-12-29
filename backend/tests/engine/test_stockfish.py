"""Tests of the choice of the Stockfish executable."""

import logging
from pathlib import Path

import pytest

from checkmate.common.config import Settings
from checkmate.engine import stockfish
from checkmate.engine.stockfish import (
    AVX2_EXECUTABLE,
    BASELINE_EXECUTABLE,
    choose_executable,
    detect_executable,
    has_avx2,
)

WITH_AVX2 = "processor\t: 0\nflags\t\t: fpu sse2 avx avx2 bmi2\n"


@pytest.mark.parametrize(
    ("cpuinfo", "expected"),
    [
        pytest.param(WITH_AVX2, True, id="present"),
        pytest.param("flags\t\t: fpu sse2 avx\n", False, id="absent"),
        pytest.param("flags\t\t: fpu avx2x xavx2 avx2_vnni\n", False, id="part-of-another-word"),
        pytest.param("model name\t: avx2\nflags\t\t: fpu\n", False, id="another-line"),
        pytest.param("vmx flags\t: avx2\nflags\t\t: fpu\n", False, id="vmx-flags-line"),
        pytest.param("avx2", False, id="not-understood"),
        pytest.param("", False, id="empty"),
    ],
)
def test_avx2_is_a_whole_word_of_the_flags_line(cpuinfo: str, expected: bool) -> None:
    """FR-ENG-16: only the whole word `avx2` in the `flags` line counts."""
    assert has_avx2(cpuinfo) is expected


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        pytest.param(WITH_AVX2.encode(), AVX2_EXECUTABLE, id="avx2"),
        pytest.param(b"flags\t\t: fpu\n", BASELINE_EXECUTABLE, id="no-avx2"),
        pytest.param(b"\xff\xfe\x00", BASELINE_EXECUTABLE, id="not-text"),
        pytest.param(None, BASELINE_EXECUTABLE, id="missing-file"),
    ],
)
def test_detected_build(tmp_path: Path, content: bytes | None, expected: Path) -> None:
    """FR-ENG-16: the build matches the processor, and is `x86-64` when that is unknown."""
    cpuinfo = tmp_path / "cpuinfo"
    if content is not None:
        cpuinfo.write_bytes(content)

    assert detect_executable(cpuinfo) == expected


def test_configured_path_has_priority(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """FR-ENG-16: a configured executable is used, whatever the processor has."""
    caplog.set_level(logging.INFO, logger="checkmate")
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text(WITH_AVX2)
    configured = tmp_path / "stockfish"
    configured.touch()

    assert choose_executable(configured, cpuinfo) == configured
    assert [(record.levelname, record.getMessage()) for record in caplog.records] == [
        ("INFO", f"Stockfish executable: {configured} (configured)")
    ]


def test_detected_path_is_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """FR-ENG-16: without a configured path, the log says that the executable was detected."""
    caplog.set_level(logging.INFO, logger="checkmate")
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text(WITH_AVX2)

    assert choose_executable(None, cpuinfo) == AVX2_EXECUTABLE
    assert f"Stockfish executable: {AVX2_EXECUTABLE} (detected)" in caplog.messages


@pytest.mark.parametrize(
    ("name", "value"),
    [
        pytest.param("ENGINE__STOCKFISH__PATH", "", id="property"),
        pytest.param("ENGINE__STOCKFISH", '{"path": ""}', id="group"),
    ],
)
def test_empty_path_of_the_environment_is_detected(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    name: str,
    value: str,
) -> None:
    """FR-ENG-16: an empty `engine.stockfish.path` counts as not set, so detection chooses."""
    caplog.set_level(logging.INFO, logger="checkmate")
    monkeypatch.setenv(name, value)
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text(WITH_AVX2)

    assert choose_executable(Settings().engine.stockfish.path, cpuinfo) == AVX2_EXECUTABLE
    assert f"Stockfish executable: {AVX2_EXECUTABLE} (detected)" in caplog.messages


def test_missing_configured_executable_is_not_replaced(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """FR-ENG-16: a configured path is used even if it does not exist; nothing is detected."""
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text(WITH_AVX2)
    missing = tmp_path / "stockfish"

    assert choose_executable(missing, cpuinfo) == missing
    assert f"The Stockfish executable does not exist: {missing}" in caplog.messages


@pytest.mark.parametrize("kind", ["missing", "folder"])
def test_detected_executable_that_is_not_a_file_is_an_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    kind: str,
) -> None:
    """FR-ENG-16: a detected executable that does not exist is logged, and nothing is raised."""
    executable = tmp_path / "stockfish"
    if kind == "folder":
        executable.mkdir()
    monkeypatch.setattr(stockfish, "BASELINE_EXECUTABLE", executable)

    assert choose_executable(None, tmp_path / "no-cpuinfo") == executable
    errors = [record.getMessage() for record in caplog.records if record.levelname == "ERROR"]
    assert errors == [f"The Stockfish executable does not exist: {executable}"]
