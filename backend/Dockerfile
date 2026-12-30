# Stockfish, compiled from the official source (NFR-DEP-02, CON-05, D-05). These stages do not
# read anything from the build context, so a change in the backend does not recompile it.
FROM debian:trixie-20261218-slim AS stockfish-source
RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates g++ git make wget \
    && rm -rf /var/lib/apt/lists/*
# The commit is checked as well, because a tag can move.
RUN git -c advice.detachedHead=false clone --depth 1 --branch sf_19 \
        https://github.com/official-stockfish/Stockfish /stockfish \
    && test "$(git -C /stockfish rev-parse HEAD)" = edb0d9db6731067ec50ce619ff372b463bc4dd5d
# The neural network, downloaded once for both builds. Stockfish's script exits with 0 even when
# the download fails, so the file and its checksum, which is part of its name, are checked here.
WORKDIR /stockfish/src
RUN make net \
    && net="$(sed -n 's/^#define EvalFileDefaultName "\(nn-[0-9a-f]\{12\}\.nnue\)".*/\1/p' evaluate.h)" \
    && test -n "$net" \
    && test "nn-$(sha256sum "$net" | cut -c 1-12).nnue" = "$net"

# One stage per build, so that BuildKit compiles both at once. Four jobs each, not one per CPU,
# to limit the memory used. Plain build, not profile-build (D-05).
FROM stockfish-source AS stockfish-avx2
RUN make -j4 build ARCH=x86-64-avx2 COMP=gcc \
    && make strip ARCH=x86-64-avx2 COMP=gcc

FROM stockfish-source AS stockfish-x86-64
RUN make -j4 build ARCH=x86-64 COMP=gcc \
    && make strip ARCH=x86-64 COMP=gcc

# Only the two executables and the licence. CI exports this stage (--target stockfish).
FROM scratch AS stockfish
COPY --from=stockfish-avx2 /stockfish/src/stockfish /stockfish-x86-64-avx2
COPY --from=stockfish-x86-64 /stockfish/src/stockfish /stockfish-x86-64
COPY --from=stockfish-source /stockfish/Copying.txt /Copying.txt

# The uv image only provides the binary used to build the virtual environment.
FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.13.18-slim-trixie AS build
COPY --from=uv /uv /usr/local/bin/uv
# Use the Python of the base image, which is also the one of the final stage.
ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1
WORKDIR /app
# Dependencies first, so that a change in the source does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
# The project is installed as editable: what runs is /app/src, also when it is mounted.
COPY src ./src
RUN uv sync --locked --no-dev

FROM python:3.13.18-slim-trixie
RUN useradd --create-home --uid 10001 checkmate
# The backend picks one of the two at start-up (FR-ENG-16). Stockfish is licensed under GPL v3.
COPY --from=stockfish /stockfish-x86-64-avx2 /stockfish-x86-64 /usr/local/bin/
COPY --from=stockfish /Copying.txt /usr/local/share/licenses/stockfish/Copying.txt
WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY --from=build /app/src ./src
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
USER checkmate
EXPOSE 8080
# One worker: engine pools, games, clocks and rate limits live in memory (NFR-DEP-09).
# On stop, requests in progress have 3 s to end, so that an unfinished one does not block it and
# the engines get quit before Docker kills the container (NFR-REL-06). Also in docker-compose.yml.
CMD ["uvicorn", "checkmate.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--timeout-graceful-shutdown", "3"]
