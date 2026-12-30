import { describe, expect, it } from 'vitest'
import { createGame } from '../../lib/chess/game'
import {
  classifyDrop,
  getPhase,
  initialState,
  spikeReducer,
  type SpikeAction,
  type SpikeState,
} from './reducer'

function run(state: SpikeState, ...actions: SpikeAction[]): SpikeState {
  return actions.reduce(spikeReducer, state)
}

const userMove = (uci: string): SpikeAction => ({
  type: 'userMove',
  from: uci.slice(0, 2),
  to: uci.slice(2, 4),
})

/** A state with these moves already played. */
const after = (...moves: string[]): SpikeState => ({ ...initialState, moves })

const thinking = () => run(initialState, userMove('e2e4'))
const failed = () => {
  const state = thinking()
  return run(state, {
    type: 'requestFailed',
    requestId: state.requestId,
    failure: 'engineUnavailable',
  })
}

describe('turns and lock', () => {
  it('FR-INIT-03 starts from the starting position with White to move', () => {
    expect(initialState.moves).toEqual([])
    expect(getPhase(initialState)).toEqual({ name: 'userTurn' })
  })

  it('FR-INIT-05 waits for Stockfish after a legal move', () => {
    expect(thinking().moves).toEqual(['e2e4'])
    expect(getPhase(thinking())).toEqual({ name: 'thinking' })
  })

  it('FR-INIT-05 adds the answered move and returns the turn', () => {
    const state = thinking()
    const next = run(state, { type: 'engineMoved', requestId: state.requestId, move: 'e7e5' })
    expect(next.moves).toEqual(['e2e4', 'e7e5'])
    expect(getPhase(next)).toEqual({ name: 'userTurn' })
  })

  it('FR-INIT-04 ignores an illegal user move', () => {
    expect(run(initialState, userMove('e2e5'))).toBe(initialState)
    expect(classifyDrop(initialState, 'e2', 'e5')).toBe('rejected')
    expect(classifyDrop(initialState, 'e2', 'e2')).toBe('rejected')
  })

  it('FR-INIT-03 does not let the user move a black piece', () => {
    expect(run(initialState, userMove('e7e5'))).toBe(initialState)
    expect(classifyDrop(initialState, 'e7', 'e5')).toBe('rejected')
  })

  it('FR-INIT-10 accepts no moves while waiting', () => {
    const state = thinking()
    for (const uci of ['d2d4', 'e7e5']) {
      expect(classifyDrop(state, uci.slice(0, 2), uci.slice(2))).toBe('rejected')
      expect(run(state, userMove(uci))).toBe(state)
    }
  })
})

describe('failures and retry', () => {
  it('FR-INIT-07 keeps the move and accepts no more after a failure', () => {
    const state = failed()
    expect(state.moves).toEqual(['e2e4'])
    expect(getPhase(state)).toEqual({ name: 'failed', failure: 'engineUnavailable' })
    expect(classifyDrop(state, 'd2', 'd4')).toBe('rejected')
    expect(run(state, userMove('d2d4'))).toBe(state)
  })

  it('FR-INIT-07 retries the same position with a new request', () => {
    const state = failed()
    const retried = run(state, { type: 'retry' })
    expect(createGame(retried.moves).fen()).toBe(createGame(state.moves).fen())
    expect(retried.requestId).toBeGreaterThan(state.requestId)
    expect(getPhase(retried)).toEqual({ name: 'thinking' })
    const answer: SpikeAction = {
      type: 'engineMoved',
      requestId: retried.requestId,
      move: 'e7e5',
    }
    expect(run(retried, answer, answer).moves).toEqual(['e2e4', 'e7e5'])
  })

  it('FR-INIT-07 ignores "Try again" when nothing failed', () => {
    expect(run(initialState, { type: 'retry' })).toBe(initialState)
    const state = thinking()
    expect(run(state, { type: 'retry' })).toBe(state)
  })

  it.each([null, 'e7e4', 'd2d4', 'e7e5q', '', 'e5', '(none)', '0000', 'Nf6'])(
    'FR-INIT-07 treats the answered move %j as a failure',
    (move) => {
      const state = thinking()
      const next = run(state, { type: 'engineMoved', requestId: state.requestId, move })
      expect(next.moves).toEqual(['e2e4'])
      expect(getPhase(next)).toEqual({ name: 'failed', failure: 'other' })
    },
  )

  it('FR-INIT-07 ignores a late answer of a superseded request', () => {
    const first = thinking()
    const retried = run(
      first,
      { type: 'requestFailed', requestId: first.requestId, failure: 'noConnection' },
      { type: 'retry' },
    )
    expect(
      run(retried, { type: 'engineMoved', requestId: first.requestId, move: 'e7e5' }),
    ).toBe(retried)
    expect(
      run(retried, { type: 'requestFailed', requestId: first.requestId, failure: 'other' }),
    ).toBe(retried)
  })
})

describe('new game', () => {
  it.each([
    ['waiting', thinking],
    ['failed', failed],
    ['finished', () => after('f2f3', 'e7e5', 'g2g4', 'd8h4')],
    ['choosing a promotion', () => ({ ...after('e2e4'), promotion: { from: 'b7', to: 'a8' } })],
  ])('FR-INIT-11 returns to the start when %s', (_name, make) => {
    const next = run(make(), { type: 'newGame' })
    expect(next).toMatchObject({ moves: [], failure: null, promotion: null })
    expect(getPhase(next)).toEqual({ name: 'userTurn' })
  })

  it('FR-INIT-11 ignores the late answer of the previous game', () => {
    const old = thinking()
    const fresh = run(old, { type: 'newGame' })
    const late: SpikeAction = { type: 'engineMoved', requestId: old.requestId, move: 'e7e5' }
    expect(run(fresh, late)).toBe(fresh)
    // Also when the new game is already waiting for its own answer.
    const waiting = run(fresh, userMove('e2e4'))
    expect(run(waiting, late)).toBe(waiting)
    expect(
      run(waiting, { type: 'requestFailed', requestId: old.requestId, failure: 'other' }),
    ).toBe(waiting)
  })
})

describe('end of the game', () => {
  it('FR-INIT-06 asks for nothing when the user move ends the game', () => {
    const state = run(after('e2e4', 'e7e5', 'f1c4', 'b8c6', 'd1h5', 'g8f6'), userMove('h5f7'))
    expect(getPhase(state)).toEqual({
      name: 'finished',
      end: { result: 'white', reason: 'checkmate' },
    })
  })

  it('FR-INIT-06 accepts nothing after the game ended', () => {
    const state = after('f2f3', 'e7e5', 'g2g4', 'd8h4')
    expect(getPhase(state).name).toBe('finished')
    expect(classifyDrop(state, 'a2', 'a3')).toBe('rejected')
    expect(run(state, userMove('a2a3'))).toBe(state)
    expect(run(state, { type: 'retry' })).toBe(state)
    expect(run(state, { type: 'engineMoved', requestId: 0, move: 'a7a6' })).toBe(state)
  })

  it('FR-INIT-06 detects a repetition completed by Stockfish', () => {
    let state = initialState
    for (const [white, black] of [
      ['g1f3', 'g8f6'],
      ['f3g1', 'f6g8'],
      ['g1f3', 'g8f6'],
      ['f3g1', 'f6g8'],
    ]) {
      expect(getPhase(state).name).toBe('userTurn')
      state = run(state, userMove(white))
      state = run(state, { type: 'engineMoved', requestId: state.requestId, move: black })
    }
    expect(getPhase(state)).toEqual({
      name: 'finished',
      end: { result: 'draw', reason: 'threefoldRepetition' },
    })
  })
})

describe('promotion', () => {
  const ready = () => after('a2a4', 'b7b5', 'a4b5', 'a7a6', 'b5a6', 'c8b7', 'a6b7', 'b8c6')
  const start: SpikeAction = { type: 'promotionStarted', from: 'b7', to: 'a8' }

  it('FR-INIT-09 asks for the piece before moving', () => {
    expect(classifyDrop(ready(), 'b7', 'a8')).toBe('promotion')
    const state = run(ready(), start)
    expect(state.promotion).toEqual({ from: 'b7', to: 'a8' })
    expect(state.moves).toEqual(ready().moves)
    // Nothing is sent while the user chooses.
    expect(getPhase(state)).toEqual({ name: 'userTurn' })
  })

  it('FR-INIT-09 cancel leaves the pawn and sends nothing', () => {
    const state = run(ready(), start, { type: 'promotionCancelled' })
    expect(state.promotion).toBeNull()
    expect(state.moves).toEqual(ready().moves)
    expect(getPhase(state)).toEqual({ name: 'userTurn' })
  })

  it.each(['q', 'r', 'b', 'n'] as const)('FR-INIT-09 plays the chosen piece "%s"', (promotion) => {
    const state = run(ready(), start, { type: 'userMove', from: 'b7', to: 'a8', promotion })
    expect(state.moves.at(-1)).toBe(`b7a8${promotion}`)
    expect(state.promotion).toBeNull()
    expect(getPhase(state)).toEqual({ name: 'thinking' })
  })

  it('FR-INIT-09 does not ask for a piece on an ordinary or illegal drop', () => {
    expect(run(initialState, { type: 'promotionStarted', from: 'e2', to: 'e4' })).toBe(initialState)
    expect(run(ready(), { type: 'promotionStarted', from: 'b7', to: 'b6' }).promotion).toBeNull()
  })
})

describe('the reducer does not mutate its input', () => {
  const freeze = (state: SpikeState): SpikeState =>
    Object.freeze({
      ...state,
      moves: Object.freeze([...state.moves]),
      promotion: state.promotion && Object.freeze({ ...state.promotion }),
    })
  const ready = after('a2a4', 'b7b5', 'a4b5', 'a7a6', 'b5a6', 'c8b7', 'a6b7', 'b8c6')
  const waiting = thinking()

  it.each<[string, SpikeState, SpikeAction]>([
    ['userMove', initialState, userMove('e2e4')],
    ['userMove, illegal', initialState, userMove('e2e5')],
    ['promotionStarted', ready, { type: 'promotionStarted', from: 'b7', to: 'a8' }],
    [
      'promotionCancelled',
      { ...ready, promotion: { from: 'b7', to: 'a8' } },
      { type: 'promotionCancelled' },
    ],
    ['engineMoved', waiting, { type: 'engineMoved', requestId: waiting.requestId, move: 'e7e5' }],
    [
      'engineMoved, illegal',
      waiting,
      { type: 'engineMoved', requestId: waiting.requestId, move: 'e7e4' },
    ],
    [
      'requestFailed',
      waiting,
      { type: 'requestFailed', requestId: waiting.requestId, failure: 'other' },
    ],
    ['retry', failed(), { type: 'retry' }],
    ['newGame', failed(), { type: 'newGame' }],
  ])('FR-INIT-07 %s leaves the given state as it was', (_name, state, action) => {
    const input = freeze(state)
    const copy = structuredClone(input)
    spikeReducer(input, action)
    expect(input).toEqual(copy)
  })

  it('FR-INIT-11 keeps the initial state intact after playing', () => {
    run(initialState, userMove('e2e4'), { type: 'newGame' }, userMove('d2d4'))
    expect(initialState).toEqual({ moves: [], requestId: 0, failure: null, promotion: null })
  })
})
