import { Chess, type Square } from 'chess.js'
import { parseUci } from './uci'

export type EndReason =
  | 'checkmate'
  | 'stalemate'
  | 'insufficientMaterial'
  | 'threefoldRepetition'
  | 'fiftyMoves'

export interface GameEnd {
  result: 'white' | 'black' | 'draw'
  reason: EndReason
}

/** Applies a UCI move to the game; false, with the game untouched, if it is not legal. */
export function applyMove(game: Chess, uci: string): boolean {
  const move = parseUci(uci)
  if (!move) {
    return false
  }
  // Compared with the legal moves because chess.js throws on illegal ones and
  // ignores a promotion piece on a move that is not a promotion.
  const legal = game.moves({ square: move.from, verbose: true })
  if (!legal.some((candidate) => candidate.lan === uci)) {
    return false
  }
  game.move(move)
  return true
}

/**
 * Applies a move that was already validated, without listing the legal moves of
 * its square first, which is slow over a long game.
 */
function replayMove(game: Chess, uci: string): boolean {
  const move = parseUci(uci)
  if (!move) {
    return false
  }
  try {
    // chess.js ignores a promotion piece on a move that is not a promotion.
    return game.move(move).lan === uci
  } catch {
    return false
  }
}

/**
 * Replays the moves from the starting position. The history is kept, which
 * threefold repetition needs and a FEN does not carry.
 */
export function createGame(moves: readonly string[]): Chess {
  const game = new Chess()
  for (const uci of moves) {
    if (!replayMove(game, uci)) {
      throw new Error(`Illegal move in the move list: ${uci}`)
    }
  }
  return game
}

/** The move list with the new move added, or null if the move is not legal. */
export function tryMove(moves: readonly string[], uci: string): string[] | null {
  return applyMove(createGame(moves), uci) ? [...moves, uci] : null
}

export function isPromotion(game: Chess, from: string, to: string): boolean {
  return game
    .moves({ square: from as Square, verbose: true })
    .some((move) => move.to === to && move.promotion !== undefined)
}

export function getGameEnd(game: Chess): GameEnd | null {
  // Checkmate goes first: a mate on the 100th half-move also counts for the fifty-move rule.
  if (game.isCheckmate()) {
    return { result: game.turn() === 'w' ? 'black' : 'white', reason: 'checkmate' }
  }
  if (game.isStalemate()) {
    return { result: 'draw', reason: 'stalemate' }
  }
  if (game.isInsufficientMaterial()) {
    return { result: 'draw', reason: 'insufficientMaterial' }
  }
  if (game.isThreefoldRepetition()) {
    return { result: 'draw', reason: 'threefoldRepetition' }
  }
  if (game.isDrawByFiftyMoves()) {
    return { result: 'draw', reason: 'fiftyMoves' }
  }
  return null
}
