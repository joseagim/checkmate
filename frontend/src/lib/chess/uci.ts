import type { Square } from 'chess.js'

export type PromotionPiece = 'q' | 'r' | 'b' | 'n'

export interface UciMove {
  from: Square
  to: Square
  promotion?: PromotionPiece
}

const UCI_PATTERN = /^([a-h][1-8])([a-h][1-8])([qrbn])?$/

/** Splits a UCI move such as `e2e4` or `e7e8q`; null if the text is not one. */
export function parseUci(text: string): UciMove | null {
  const match = UCI_PATTERN.exec(text)
  if (!match || match[1] === match[2]) {
    return null
  }
  const move: UciMove = { from: match[1] as Square, to: match[2] as Square }
  if (match[3]) {
    move.promotion = match[3] as PromotionPiece
  }
  return move
}
