"""Choice of the Stockfish executable (FR-ENG-16)."""

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Fixed by the backend image, which installs both builds.
AVX2_EXECUTABLE = Path("/usr/local/bin/stockfish-x86-64-avx2")
BASELINE_EXECUTABLE = Path("/usr/local/bin/stockfish-x86-64")

CPUINFO = Path("/proc/cpuinfo")


def has_avx2(cpuinfo: str) -> bool:
    """Tell whether the `flags` line of a `/proc/cpuinfo` text has the whole word `avx2`."""
    for line in cpuinfo.splitlines():
        name, _, value = line.partition(":")
        # The exact name: Intel processors also have a `vmx flags` line.
        if name.strip() == "flags" and "avx2" in value.split():
            return True
    return False


def detect_executable(cpuinfo_path: Path = CPUINFO) -> Path:
    """Return the build that suits the processor, or `x86-64` if that cannot be known."""
    try:
        cpuinfo = cpuinfo_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return BASELINE_EXECUTABLE
    return AVX2_EXECUTABLE if has_avx2(cpuinfo) else BASELINE_EXECUTABLE


def choose_executable(configured: Path | None, cpuinfo_path: Path = CPUINFO) -> Path:
    """Return the configured executable or, without one, the detected one, and log the choice."""
    if configured is not None:
        executable, reason = configured, "configured"
    else:
        executable, reason = detect_executable(cpuinfo_path), "detected"
    logger.info("Stockfish executable: %s (%s)", executable, reason)
    # os.path.isfile also answers False when the path cannot be read, instead of raising.
    if not os.path.isfile(executable):
        logger.error("The Stockfish executable does not exist: %s", executable)
    return executable
