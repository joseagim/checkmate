"""Test endpoint of the initial phase, removed in item 14 (requirements, section 7.5)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from checkmate.engine.pool import EnginePool
from checkmate.engine.position import parse_position
from checkmate.engine.schemas import BestMoveRequest, BestMoveResponse
from checkmate.engine.service import find_best_move

router = APIRouter(prefix="/api/test-stockfish", tags=["engine"])


def get_interactive_pool(request: Request) -> EnginePool:
    """Return the interactive Stockfish pool, which the lifespan creates."""
    pool: EnginePool = request.app.state.interactive_pool
    return pool


@router.post("")
async def post_test_stockfish(
    body: BestMoveRequest, pool: Annotated[EnginePool, Depends(get_interactive_pool)]
) -> BestMoveResponse:
    """Return the best move of Stockfish in a position (FR-INIT-02)."""
    move = await find_best_move(pool, parse_position(body.fen), body.movetime)
    return BestMoveResponse(bestmove=move.uci() if move else None)
