import { useId, useLayoutEffect, useRef } from 'react'
import type { PromotionPiece } from '../../lib/chess/uci'
import { primaryButtonClass, secondaryButtonClass } from './styles'
import { texts } from './texts'

const PIECES: readonly PromotionPiece[] = ['q', 'r', 'b', 'n']

interface PromotionDialogProps {
  onChoose: (piece: PromotionPiece) => void
  onCancel: () => void
}

/** Modal while it is mounted (FR-INIT-09). */
export function PromotionDialog({ onChoose, onCancel }: PromotionDialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  // A layout effect closes the dialog while it is still in the page, so focus returns.
  useLayoutEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      // Esc: the state closes the dialog, not the browser.
      onCancel={(event) => {
        event.preventDefault()
        onCancel()
      }}
      // Tailwind's reset removes the margin that centres a dialog.
      className="m-auto rounded-xl bg-slate-800 p-6 text-slate-100 backdrop:bg-black/60"
    >
      <h2 id={titleId} className="mb-4 text-lg font-bold">
        {texts.promotionTitle}
      </h2>
      <div className="flex flex-wrap gap-2">
        {PIECES.map((piece) => (
          <button
            key={piece}
            type="button"
            className={primaryButtonClass}
            onClick={() => onChoose(piece)}
          >
            {texts.promotionPieces[piece]}
          </button>
        ))}
        <button type="button" className={secondaryButtonClass} onClick={onCancel}>
          {texts.cancel}
        </button>
      </div>
    </dialog>
  )
}
