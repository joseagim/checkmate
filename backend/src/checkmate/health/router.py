"""Endpoint of the health check."""

from fastapi import APIRouter

from checkmate.health.schemas import HealthResponse

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("")
async def get_health() -> HealthResponse:
    """Tell that the backend is running (FR-INIT-01)."""
    return HealthResponse()
