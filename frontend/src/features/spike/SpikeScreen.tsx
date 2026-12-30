import { Board } from '../../components/Board'
import { PromotionDialog } from './PromotionDialog'
import type { Phase } from './reducer'
import { primaryButtonClass, secondaryButtonClass } from './styles'
import { texts } from './texts'
import { useSpikeGame } from './useSpikeGame'

function statusText(phase: Phase): string {
  switch (phase.name) {
    case 'userTurn':
      return texts.yourMove
    case 'thinking':
      return texts.thinking
    case 'failed':
      return texts.failures[phase.failure]
    case 'finished':
      return texts.finished(phase.end)
  }
}

export function SpikeScreen() {
  const game = useSpikeGame()

  return (
    <main className="flex min-h-screen flex-col items-center gap-6 bg-slate-900 p-4 text-slate-100 sm:p-6 lg:flex-row lg:items-start lg:justify-center lg:gap-10">
      <div className="w-full max-w-[min(40rem,calc(100vh-3rem))] min-w-0">
        <Board
          position={game.fen}
          orientation="white"
          movable={game.phase.name === 'userTurn' ? 'white' : null}
          onDrop={game.drop}
        />
      </div>

      <section className="flex w-full max-w-[40rem] flex-col items-start gap-4 lg:w-72">
        <h1 className="text-3xl font-bold tracking-tight">{texts.title}</h1>
        <p className="text-slate-300">{texts.subtitle}</p>
        <p role="status" aria-live="polite" className="min-h-12 text-lg font-semibold">
          {statusText(game.phase)}
        </p>
        <div className="flex flex-wrap gap-3">
          {game.phase.name === 'failed' && (
            <button type="button" className={primaryButtonClass} onClick={game.retry}>
              {texts.tryAgain}
            </button>
          )}
          <button type="button" className={secondaryButtonClass} onClick={game.newGame}>
            {texts.newGame}
          </button>
        </div>
      </section>

      {game.promotion && (
        <PromotionDialog onChoose={game.promote} onCancel={game.cancelPromotion} />
      )}
    </main>
  )
}
