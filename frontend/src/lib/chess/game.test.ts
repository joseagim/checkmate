import { Chess } from 'chess.js'
import { describe, expect, it } from 'vitest'
import { applyMove, createGame, getGameEnd, isPromotion, tryMove } from './game'

const KNIGHT_DANCE = ['g1f3', 'g8f6', 'f3g1', 'f6g8']

describe('tryMove', () => {
  it('FR-INIT-04 adds a legal move to the list', () => {
    expect(tryMove([], 'e2e4')).toEqual(['e2e4'])
  })

  it.each(['e2e5', 'e7e5', 'e2e4q', 'nonsense'])('FR-INIT-04 rejects "%s"', (uci) => {
    expect(tryMove([], uci)).toBeNull()
  })

  it('FR-INIT-09 rejects a promotion without a piece', () => {
    const moves = ['a2a4', 'b7b5', 'a4b5', 'a7a6', 'b5a6', 'c8b7', 'a6b7', 'b8c6']
    expect(isPromotion(createGame(moves), 'b7', 'a8')).toBe(true)
    expect(tryMove(moves, 'b7a8')).toBeNull()
    expect(tryMove(moves, 'b7a8n')).not.toBeNull()
  })

  it('FR-INIT-09 does not report an ordinary move as a promotion', () => {
    expect(isPromotion(createGame([]), 'e2', 'e4')).toBe(false)
  })
})

describe('getGameEnd', () => {
  it('FR-INIT-06 reports no end at the start', () => {
    expect(getGameEnd(createGame([]))).toBeNull()
  })

  it('FR-INIT-06 detects checkmate and the winner', () => {
    const game = createGame(['f2f3', 'e7e5', 'g2g4', 'd8h4'])
    expect(getGameEnd(game)).toEqual({ result: 'black', reason: 'checkmate' })
  })

  it('FR-INIT-06 detects threefold repetition from the move list', () => {
    const moves = [...KNIGHT_DANCE, ...KNIGHT_DANCE]
    expect(getGameEnd(createGame(moves.slice(0, -1)))).toBeNull()
    expect(getGameEnd(createGame(moves))).toEqual({
      result: 'draw',
      reason: 'threefoldRepetition',
    })
  })

  it.each([
    ['7k/5Q2/6K1/8/8/8/8/8 b - - 0 1', 'stalemate'],
    ['7k/8/6K1/8/8/8/8/8 w - - 0 1', 'insufficientMaterial'],
    ['7k/8/6K1/8/8/8/8/R7 w - - 100 80', 'fiftyMoves'],
  ])('FR-INIT-06 detects the draw in %s', (fen, reason) => {
    expect(getGameEnd(new Chess(fen))).toEqual({ result: 'draw', reason })
  })

  it('FR-INIT-06 puts checkmate before the fifty-move rule', () => {
    const game = new Chess('R6k/8/6K1/8/8/8/8/8 b - - 100 80')
    expect(getGameEnd(game)).toEqual({ result: 'white', reason: 'checkmate' })
  })
})

/** After these moves the white pawn on b7 can capture-promote on a8. */
const CAPTURE_PROMOTION = ['a2a4', 'b7b5', 'a4b5', 'a7a6', 'b5a6', 'c8b7', 'a6b7', 'b8c6']

describe('special moves', () => {
  it('FR-INIT-05 castles both sides on both wings', () => {
    const moves = [
      'e2e4', 'd7d5', 'g1f3', 'b8c6', 'f1c4', 'c8e6', 'e1g1', 'd8d7', 'd2d3', 'e8c8',
    ]
    const game = createGame(moves)
    expect(game.get('g1')).toEqual({ type: 'k', color: 'w' })
    expect(game.get('f1')).toEqual({ type: 'r', color: 'w' })
    expect(game.get('h1')).toBeUndefined()
    expect(game.get('c8')).toEqual({ type: 'k', color: 'b' })
    expect(game.get('d8')).toEqual({ type: 'r', color: 'b' })
    expect(game.get('a8')).toBeUndefined()
  })

  it('FR-INIT-05 removes the pawn taken en passant by White', () => {
    const game = createGame(['e2e4', 'a7a6', 'e4e5', 'd7d5', 'e5d6'])
    expect(game.get('d6')).toEqual({ type: 'p', color: 'w' })
    expect(game.get('d5')).toBeUndefined()
  })

  it('FR-INIT-05 removes the pawn taken en passant by Black', () => {
    const game = createGame(['a2a3', 'c7c5', 'a3a4', 'c5c4', 'd2d4', 'c4d3'])
    expect(game.get('d3')).toEqual({ type: 'p', color: 'b' })
    expect(game.get('d4')).toBeUndefined()
  })

  it.each(['q', 'r', 'b', 'n'])('FR-INIT-09 capture-promotes to "%s"', (piece) => {
    const moves = tryMove(CAPTURE_PROMOTION, `b7a8${piece}`)
    expect(createGame(moves ?? []).get('a8')).toEqual({ type: piece, color: 'w' })
  })

  it('FR-INIT-09 does not offer a promotion to a pinned pawn', () => {
    // The black rook on a7 pins the d7 pawn against the king on h7.
    const pinned = new Chess('k7/r2P3K/8/8/8/8/8/8 w - - 0 1')
    expect(isPromotion(pinned, 'd7', 'd8')).toBe(false)
  })

  it('FR-INIT-09 does not offer a promotion on a blocked square', () => {
    const blocked = new Chess('3nk3/3P4/8/8/8/8/8/4K3 w - - 0 1')
    expect(isPromotion(blocked, 'd7', 'd8')).toBe(false)
  })

  it('FR-INIT-04 throws on a move list with an illegal move', () => {
    expect(() => createGame(['e2e4', 'e2e4'])).toThrow()
  })
})

describe('game endings', () => {
  const SCHOLARS_MATE = ['e2e4', 'e7e5', 'f1c4', 'b8c6', 'd1h5', 'g8f6', 'h5f7']
  const STALEMATE = [
    'e2e3', 'a7a5', 'd1h5', 'a8a6', 'h5a5', 'h7h5', 'h2h4', 'a6h6', 'a5c7', 'f7f6',
    'c7d7', 'e8f7', 'd7b7', 'd8d3', 'b7b8', 'd3h7', 'b8c8', 'f7g6', 'c8e6',
  ]

  it('FR-INIT-06 gives White the win by checkmate', () => {
    expect(getGameEnd(createGame(SCHOLARS_MATE))).toEqual({ result: 'white', reason: 'checkmate' })
  })

  it('FR-INIT-06 detects a stalemate reached by playing', () => {
    expect(getGameEnd(createGame(STALEMATE.slice(0, -1)))).toBeNull()
    expect(getGameEnd(createGame(STALEMATE))).toEqual({ result: 'draw', reason: 'stalemate' })
  })

  it('FR-INIT-06 checkmate on the 100th half-move is not a fifty-move draw', () => {
    const game = new Chess('6k1/5ppp/8/8/8/8/8/R5K1 w - - 99 80')
    expect(getGameEnd(game)).toBeNull()
    game.move('Ra8')
    expect(game.isDrawByFiftyMoves()).toBe(true)
    expect(getGameEnd(game)).toEqual({ result: 'white', reason: 'checkmate' })
  })

  it('FR-INIT-06 declares the fifty-move rule exactly on the 100th half-move', () => {
    const game = new Chess('6k1/5ppp/8/8/8/8/8/R5K1 w - - 98 80')
    game.move('Ra2')
    expect(getGameEnd(game)).toBeNull()
    game.move('Kf8')
    expect(getGameEnd(game)).toEqual({ result: 'draw', reason: 'fiftyMoves' })
  })

  it('FR-INIT-06 threefold needs the history, not only the final position', () => {
    const game = createGame([...KNIGHT_DANCE, ...KNIGHT_DANCE])
    expect(getGameEnd(game)?.reason).toBe('threefoldRepetition')
    expect(getGameEnd(new Chess(game.fen()))).toBeNull()
  })

  it.each([
    ['king', ['e2e4', 'e7e5'], ['e1e2', 'e8e7', 'e2e1', 'e7e8']],
    ['rook', ['g1f3', 'g8f6'], ['h1g1', 'h8g8', 'g1h1', 'g8h8']],
  ])(
    'FR-INIT-06 does not count the same placement with other castling rights (%s moves)',
    (_piece, opening, dance) => {
      // Third time on the board, but only the second with the same rights.
      const early = createGame([...opening, ...dance, ...dance])
      expect(early.fen().split(' ')[0]).toBe(createGame(opening).fen().split(' ')[0])
      expect(getGameEnd(early)).toBeNull()
      expect(getGameEnd(createGame([...opening, ...dance, ...dance, ...dance]))).toEqual({
        result: 'draw',
        reason: 'threefoldRepetition',
      })
    },
  )
})

describe('replay of a stored move list', () => {
  it.each(['e2e5', 'e7e5', 'e1g1', 'e3e4', '', 'nonsense', 'E2E4', 'e2e4 ', 'Nf3', 'e4'])(
    'FR-INIT-04 createGame throws on the stored move %j',
    (uci) => {
      expect(() => createGame([uci])).toThrow()
    },
  )

  it.each(['q', 'r', 'b', 'n'])(
    'FR-INIT-04 createGame throws on the spurious promotion "%s"',
    (piece) => {
      expect(() => createGame([`e2e4${piece}`])).toThrow()
      expect(() => createGame(['g1f3', 'g8f6', `f3g1${piece}`])).toThrow()
    },
  )

  it('FR-INIT-09 createGame throws on a promotion without a piece', () => {
    expect(() => createGame([...CAPTURE_PROMOTION, 'b7a8'])).toThrow()
  })

  it('FR-INIT-04 createGame throws on a move that leaves the king in check', () => {
    expect(() => createGame(['e2e4', 'd7d5', 'f1b5', 'a7a6'])).toThrow()
  })

  it('FR-INIT-04 applyMove applies a legal move', () => {
    const game = new Chess()
    expect(applyMove(game, 'e2e4')).toBe(true)
    expect(game.get('e4')).toEqual({ type: 'p', color: 'w' })
    expect(game.history()).toEqual(['e4'])
  })

  it.each(['e2e5', 'e7e5', 'e2e4q', '', 'nonsense', '(none)'])(
    'FR-INIT-04 applyMove leaves the game untouched on %j',
    (uci) => {
      const game = new Chess()
      const fen = game.fen()
      expect(applyMove(game, uci)).toBe(false)
      expect(game.fen()).toBe(fen)
      expect(game.history()).toEqual([])
    },
  )
})
