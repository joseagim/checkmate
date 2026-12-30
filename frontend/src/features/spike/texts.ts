import type { EndReason, GameEnd } from '../../lib/chess/game'
import type { PromotionPiece } from '../../lib/chess/uci'
import type { Failure } from './reducer'

// Provisional screen: texts in English in this single file (FR-INIT-12).

const results: Record<GameEnd['result'], string> = {
  white: 'You win',
  black: 'Stockfish wins',
  draw: 'Draw',
}

const reasons: Record<EndReason, string> = {
  checkmate: 'checkmate',
  stalemate: 'stalemate',
  insufficientMaterial: 'insufficient material',
  threefoldRepetition: 'threefold repetition',
  fiftyMoves: 'the fifty-move rule',
}

const failures: Record<Failure, string> = {
  engineUnavailable: 'The engine is not available right now.',
  noConnection: 'No connection to the server.',
  other: "Stockfish's move could not be obtained.",
}

const promotionPieces: Record<PromotionPiece, string> = {
  q: 'Queen',
  r: 'Rook',
  b: 'Bishop',
  n: 'Knight',
}

export const texts = {
  title: 'CheckMate',
  subtitle: 'You play White against Stockfish.',
  yourMove: 'Your move',
  thinking: 'Stockfish is thinking…',
  finished: (end: GameEnd) => `${results[end.result]} by ${reasons[end.reason]}.`,
  failures,
  tryAgain: 'Try again',
  newGame: 'New game',
  promotionTitle: 'Promote to',
  promotionPieces,
  cancel: 'Cancel',
}
