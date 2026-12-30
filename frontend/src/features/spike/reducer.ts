import type { Chess } from 'chess.js'
import { applyMove, createGame, getGameEnd, isPromotion, type GameEnd } from '../../lib/chess/game'
import type { PromotionPiece } from '../../lib/chess/uci'

export type Failure = 'engineUnavailable' | 'noConnection' | 'other'

export interface SpikeState {
  /** Every move since the start, in UCI. The position is derived from it. */
  moves: readonly string[]
  /** Identifies the request in course, so that late answers are ignored. */
  requestId: number
  failure: Failure | null
  /** A promotion waiting for the user to choose the piece. */
  promotion: { from: string; to: string } | null
}

export type SpikeAction =
  | { type: 'userMove'; from: string; to: string; promotion?: PromotionPiece }
  | { type: 'promotionStarted'; from: string; to: string }
  | { type: 'promotionCancelled' }
  | { type: 'engineMoved'; requestId: number; move: string | null }
  | { type: 'requestFailed'; requestId: number; failure: Failure }
  | { type: 'retry' }
  | { type: 'newGame' }

export type Phase =
  | { name: 'userTurn' }
  | { name: 'thinking' }
  | { name: 'failed'; failure: Failure }
  | { name: 'finished'; end: GameEnd }

export const initialState: SpikeState = {
  moves: [],
  requestId: 0,
  failure: null,
  promotion: null,
}

/** `game`, if given, must be the replay of `state.moves`; it is only read. */
export function getPhase(state: SpikeState, game = createGame(state.moves)): Phase {
  // Checked first: a finished game asks for no more moves (FR-INIT-06).
  const end = getGameEnd(game)
  if (end) {
    return { name: 'finished', end }
  }
  if (game.turn() === 'w') {
    return { name: 'userTurn' }
  }
  return state.failure ? { name: 'failed', failure: state.failure } : { name: 'thinking' }
}

/** What a drop of the user does: a move, a piece choice or nothing. */
export function classifyDrop(
  state: SpikeState,
  from: string,
  to: string,
): 'move' | 'promotion' | 'rejected' {
  const game = createGame(state.moves)
  if (getPhase(state, game).name !== 'userTurn') {
    return 'rejected'
  }
  if (isPromotion(game, from, to)) {
    return 'promotion'
  }
  return applyMove(game, `${from}${to}`) ? 'move' : 'rejected'
}

/** True if the action answers the request that is still awaited. */
function isAwaited(state: SpikeState, requestId: number, game?: Chess): boolean {
  return requestId === state.requestId && getPhase(state, game).name === 'thinking'
}

export function spikeReducer(state: SpikeState, action: SpikeAction): SpikeState {
  switch (action.type) {
    case 'userMove': {
      const game = createGame(state.moves)
      const uci = `${action.from}${action.to}${action.promotion ?? ''}`
      if (getPhase(state, game).name !== 'userTurn' || !applyMove(game, uci)) {
        return state
      }
      return {
        moves: [...state.moves, uci],
        requestId: state.requestId + 1,
        failure: null,
        promotion: null,
      }
    }
    case 'promotionStarted':
      return classifyDrop(state, action.from, action.to) === 'promotion'
        ? { ...state, promotion: { from: action.from, to: action.to } }
        : state
    case 'promotionCancelled':
      return { ...state, promotion: null }
    case 'engineMoved': {
      const game = createGame(state.moves)
      if (!isAwaited(state, action.requestId, game)) {
        return state
      }
      return action.move !== null && applyMove(game, action.move)
        ? { ...state, moves: [...state.moves, action.move] }
        : { ...state, failure: 'other' }
    }
    case 'requestFailed':
      return isAwaited(state, action.requestId) ? { ...state, failure: action.failure } : state
    case 'retry':
      // Same moves, so the same FEN is sent again (FR-INIT-07).
      return getPhase(state).name === 'failed'
        ? { ...state, failure: null, requestId: state.requestId + 1 }
        : state
    case 'newGame':
      return { ...initialState, requestId: state.requestId + 1 }
  }
}
