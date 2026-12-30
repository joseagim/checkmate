import { Chessboard } from 'react-chessboard'

export type BoardColor = 'white' | 'black'

interface BoardProps {
  /** FEN of the position to draw. */
  position: string
  orientation: BoardColor
  /** The side whose pieces can be dragged; null locks the board. */
  movable: BoardColor | null
  /** Returns false to send the piece back to its square. */
  onDrop: (from: string, to: string) => boolean
}

export function Board({ position, orientation, movable, onDrop }: BoardProps) {
  return (
    <Chessboard
      options={{
        position,
        boardOrientation: orientation,
        allowDragging: movable !== null,
        allowDrawingArrows: false,
        // Piece types are `wP`, `bK`, and so on.
        canDragPiece: ({ piece }) => movable !== null && piece.pieceType.startsWith(movable[0]),
        onPieceDrop: ({ sourceSquare, targetSquare }) =>
          targetSquare !== null && onDrop(sourceSquare, targetSquare),
      }}
    />
  )
}
