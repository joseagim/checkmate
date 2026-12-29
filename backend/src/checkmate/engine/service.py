"""Move searches."""

import chess
import chess.engine

from checkmate.engine.pool import EnginePool


async def find_best_move(
    pool: EnginePool,
    board: chess.Board,
    movetime_ms: int,
    options: chess.engine.ConfigMapping | None = None,
) -> chess.Move | None:
    """Return the best move of a valid position, or None if it has no legal moves (FR-ENG-13).

    `options` last only for this search (FR-ENG-05).
    """
    if not board.legal_moves:
        return None

    movetime_s = movetime_ms / 1000

    async def search(engine: chess.engine.UciProtocol) -> chess.Move:
        # A new `game` makes python-chess send `ucinewgame` (FR-ENG-06).
        result = await engine.play(
            board, chess.engine.Limit(time=movetime_s), game=object(), options=options or {}
        )
        if result.move is None:
            raise chess.engine.EngineError("the engine gave no move")
        # python-chess rejects illegal moves, except the null move `0000`.
        if result.move not in board.legal_moves:
            raise chess.engine.EngineError("the engine gave an illegal move")
        return result.move

    return await pool.run(search, movetime_s)
