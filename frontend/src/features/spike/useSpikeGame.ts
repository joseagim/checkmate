import { useEffect, useMemo, useReducer } from 'react'
import { requestBestMove } from '../../api/testStockfish'
import { createGame } from '../../lib/chess/game'
import type { PromotionPiece } from '../../lib/chess/uci'
import { toFailure } from './failure'
import { classifyDrop, getPhase, initialState, spikeReducer } from './reducer'

export function useSpikeGame() {
  const [state, dispatch] = useReducer(spikeReducer, initialState)
  // One replay per change of the moves; the game is only read.
  const game = useMemo(() => createGame(state.moves), [state.moves])
  const fen = game.fen()
  const phase = getPhase(state, game)
  const thinking = phase.name === 'thinking'
  const { requestId } = state

  useEffect(() => {
    if (!thinking) {
      return
    }
    // The cleanup aborts the request on a new game, and in StrictMode re-runs.
    const controller = new AbortController()
    requestBestMove(fen, controller.signal).then(
      (move) => {
        if (!controller.signal.aborted) {
          dispatch({ type: 'engineMoved', requestId, move })
        }
      },
      (error: unknown) => {
        if (!controller.signal.aborted) {
          dispatch({ type: 'requestFailed', requestId, failure: toFailure(error) })
        }
      },
    )
    return () => controller.abort()
  }, [thinking, fen, requestId])

  return {
    fen,
    phase,
    promotion: state.promotion,
    /** Returns true only if the piece stays on the target square. */
    drop(from: string, to: string): boolean {
      const kind = classifyDrop(state, from, to)
      if (kind === 'move') {
        dispatch({ type: 'userMove', from, to })
      } else if (kind === 'promotion') {
        dispatch({ type: 'promotionStarted', from, to })
      }
      return kind === 'move'
    },
    promote(piece: PromotionPiece) {
      if (state.promotion) {
        dispatch({ type: 'userMove', ...state.promotion, promotion: piece })
      }
    },
    cancelPromotion: () => dispatch({ type: 'promotionCancelled' }),
    retry: () => dispatch({ type: 'retry' }),
    newGame: () => dispatch({ type: 'newGame' }),
  }
}
