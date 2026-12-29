"""Application factory and lifespan."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from checkmate.common.body_limit import BodyLimitMiddleware
from checkmate.common.config import Settings
from checkmate.common.errors import (
    ErrorBody,
    UnexpectedErrorMiddleware,
    register_error_handlers,
)
from checkmate.common.request_id import RequestIdFilter, RequestIdMiddleware
from checkmate.engine.pool import EnginePool
from checkmate.engine.router import router as engine_router
from checkmate.engine.stockfish import choose_executable
from checkmate.health.router import router as health_router

# Those of the contract (requirements, section 7.3).
CORS_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
CORS_HEADERS = ["Authorization", "Content-Type"]


def configure_logging() -> None:
    """Show the messages of the application from INFO, and those of libraries from WARNING.

    Uvicorn configures only its own loggers, which do not reach the root logger, so its lines are
    not repeated here.
    """
    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s [%(request_id)s]: %(message)s",
        handlers=[handler],
    )
    logging.getLogger("checkmate").setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create the state in memory at start-up and close it at shutdown."""
    settings: Settings = app.state.settings
    executable = choose_executable(settings.engine.stockfish.path)
    pool = EnginePool(
        "stockfish-interactive",
        [str(executable)],
        settings.engine.pool.interactive_size,
        settings.engine,
    )
    app.state.interactive_pool = pool
    pool.start()
    try:
        yield
    finally:
        await pool.close()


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
        # A path with an extra slash does not exist (section 7.2).
        redirect_slashes=False,
        # Documents the common error body instead of the 422 of FastAPI, which is never sent.
        responses={"default": {"model": ErrorBody, "description": "Error"}},
    )
    app.state.settings = settings
    register_error_handlers(app)
    # The last one added is the outermost. CORS wraps the others, so that the browser can read
    # their responses too.
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.api.max_body_bytes)
    app.add_middleware(UnexpectedErrorMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.security.cors.allowed_origin],
        allow_methods=CORS_METHODS,
        allow_headers=CORS_HEADERS,
    )
    app.add_middleware(RequestIdMiddleware)
    app.include_router(health_router)
    app.include_router(engine_router)
    return app
