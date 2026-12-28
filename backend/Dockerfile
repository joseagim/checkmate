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
WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY --from=build /app/src ./src
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
USER checkmate
EXPOSE 8080
# One worker: engine pools, games, clocks and rate limits live in memory (NFR-DEP-09).
CMD ["uvicorn", "checkmate.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
