"""Requests and responses of the test endpoint (requirements, section 7.5)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from checkmate.engine.position import parse_position


class BestMoveRequest(BaseModel):
    """Position to search and time for it."""

    # No conversions: `"500"` or `500.0` is not an integer (section 7.2).
    model_config = ConfigDict(strict=True)

    fen: str
    movetime: Annotated[int, Field(ge=100, le=5000)] = 1000

    @field_validator("fen")
    @classmethod
    def is_legal_position(cls, value: str) -> str:
        """Reject anything but the FEN of a legal position (TEST-02, TEST-03, TEST-08)."""
        parse_position(value)
        return value


class BestMoveResponse(BaseModel):
    """Best move in UCI notation, or null if the position has no legal moves."""

    bestmove: str | None
