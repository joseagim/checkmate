"""Responses of the health check."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """State of the backend."""

    status: Literal["UP"] = "UP"
