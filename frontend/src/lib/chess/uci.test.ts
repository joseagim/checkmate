import { describe, expect, it } from 'vitest'
import { parseUci } from './uci'

describe('parseUci', () => {
  it('FR-INIT-05 splits a move into origin and destination', () => {
    expect(parseUci('e7e5')).toEqual({ from: 'e7', to: 'e5' })
  })

  it('FR-INIT-05 splits the promotion piece', () => {
    expect(parseUci('a2a1n')).toEqual({ from: 'a2', to: 'a1', promotion: 'n' })
  })

  it.each(['', 'e2', 'e2e9', 'i2i4', 'e7e8k', 'E2E4', 'e2-e4', 'e2e2', '0000', '(none)'])(
    'FR-INIT-07 rejects the text "%s"',
    (text) => {
      expect(parseUci(text)).toBeNull()
    },
  )
})

describe('parseUci, special moves', () => {
  it.each([
    ['white kingside', 'e1g1', 'e1', 'g1'],
    ['white queenside', 'e1c1', 'e1', 'c1'],
    ['black kingside', 'e8g8', 'e8', 'g8'],
    ['black queenside', 'e8c8', 'e8', 'c8'],
  ])('FR-INIT-05 splits %s castling as a king move', (_name, uci, from, to) => {
    expect(parseUci(uci)).toEqual({ from, to })
  })

  it('FR-INIT-05 splits an en passant capture as an ordinary move', () => {
    expect(parseUci('e5d6')).toEqual({ from: 'e5', to: 'd6' })
  })

  it.each(['q', 'r', 'b', 'n'])('FR-INIT-05 splits the promotion to "%s"', (promotion) => {
    expect(parseUci(`e2e1${promotion}`)).toEqual({ from: 'e2', to: 'e1', promotion })
  })

  it.each([
    ' e2e4',
    'e2e4 ',
    'e2e4\n',
    'e2e4\nquit',
    'a0a1',
    'e7e8Q',
    'e7e8p',
    'e7e8qq',
    'bestmove e7e5',
  ])('FR-INIT-07 rejects the text %j', (text) => {
    expect(parseUci(text)).toBeNull()
  })
})
