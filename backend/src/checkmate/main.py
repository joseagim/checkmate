"""Application factory and lifespan."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from checkmate.common.config import Settings
from checkmate.health.router import router as health_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Create the state in memory at start-up and close it at shutdown. Empty for now."""
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application, with the configuration of the environment by default."""
    settings = settings or Settings()
    docs_enabled = settings.api.docs_enabled
    app = FastAPI(
        title="CheckMate",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.include_router(health_router)
    return app
