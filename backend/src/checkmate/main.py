"""Application factory and lifespan."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from checkmate.common.config import Settings
from checkmate.engine.stockfish import choose_executable
from checkmate.health.router import router as health_router


def configure_logging() -> None:
    """Show the messages of the application from INFO, and those of libraries from WARNING.

    Uvicorn configures only its own loggers, which do not reach the root logger, so its lines are
    not repeated here.
    """
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("checkmate").setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create the state in memory at start-up and close it at shutdown."""
    settings: Settings = app.state.settings
    choose_executable(settings.engine.stockfish.path)
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application, with the configuration of the environment by default."""
    configure_logging()
    settings = settings or Settings()
    docs_enabled = settings.api.docs_enabled
    app = FastAPI(
        title="CheckMate",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.state.settings = settings
    app.include_router(health_router)
    return app
