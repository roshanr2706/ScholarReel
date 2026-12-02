import { useState } from 'react'
import { ArrowDown, Brain, Check, Eye, X } from 'lucide-react'
import type { QuizCardView } from '../types'
import { btn } from './ui'

/**
 * An active-recall card shown between reels. `onAnswer` gets whether the person got it right;
 * `onNext` moves the feed on.
 */
export function QuizCard({ card, onAnswer, onNext }: { card: QuizCardView; onAnswer: (correct: boolean) => void; onNext: () => void }) {
  const [picked, setPicked] = useState<string | null>(null)
  const [revealed, setRevealed] = useState(false)
  const [result, setResult] = useState<boolean | null>(null)
  const choices = card.kind === 'tf' ? ['true', 'false'] : card.choices ?? []
  const answer = (correct: boolean) => { if (result !== null) return; setResult(correct); onAnswer(correct) }
  const pick = (choice: string) => { if (result !== null) return; setPicked(choice); answer(choice === card.answer) }
  const show = (c: string) => card.kind === 'tf' ? (c === 'true' ? 'True' : 'False') : c

  return (
    <div className="flex h-full w-full flex-col overflow-y-auto rounded-[28px] bg-paper p-5 text-ink shadow-soft">
      <p className="inline-flex items-center gap-1.5 self-start rounded-full bg-lilac-soft px-3 py-1 text-xs font-extrabold uppercase tracking-wide text-lilac-deep">
        <Brain className="h-4 w-4" /> Quick check
      </p>
      <h2 className="mt-4 font-display text-2xl font-semibold leading-snug">{card.prompt}</h2>

      <div className="mt-5 flex flex-col gap-2">
        {card.kind === 'short' ? (
          !revealed ? (
            <button type="button" className={btn('soft', 'lg')} onClick={() => setRevealed(true)}><Eye className="h-5 w-5" /> Show answer</button>
          ) : (
            <>
              <p className="rounded-2xl bg-cream px-4 py-3 text-lg font-bold">{card.answer}</p>
              {result === null && (
                <div className="grid grid-cols-2 gap-2">
                  <button type="button" className={btn('primary')} onClick={() => answer(true)}><Check className="h-4 w-4" /> Got it</button>
                  <button type="button" className={btn('ghost')} onClick={() => answer(false)}><X className="h-4 w-4" /> Missed it</button>
                </div>
              )}
            </>
          )
        ) : choices.map(choice => {
          const isAnswer = choice === card.answer, chosen = picked === choice
          const tone = result === null ? 'bg-cream ring-line hover:ring-lilac/50'
            : isAnswer ? 'bg-mint-soft ring-mint text-[#1d6f51]' : chosen ? 'bg-rose-soft ring-rose/50 text-rose' : 'bg-cream ring-line opacity-60'
          return (
            <button key={choice} type="button" disabled={result !== null} onClick={() => pick(choice)} aria-pressed={chosen}
              className={`flex items-center gap-2 rounded-2xl px-4 py-3 text-left text-[16px] font-bold ring-2 transition active:scale-[0.98] ${tone}`}>
              <span className="flex-1">{show(choice)}</span>
              {result !== null && isAnswer && <Check className="h-5 w-5" />}
              {result !== null && chosen && !isAnswer && <X className="h-5 w-5" />}
            </button>
          )
        })}
      </div>

      {result !== null && (
        <div role="status" className="mt-4">
          <p className={`font-display text-xl font-semibold ${result ? 'text-[#25936a]' : 'text-rose'}`}>{result ? 'Nice!' : 'Not quite. It’ll come back soon.'}</p>
          {card.explanation && <p className="mt-1 text-[15px] text-soft">{card.explanation}</p>}
          <button type="button" className={`${btn('primary', 'lg')} mt-4`} onClick={onNext}><ArrowDown className="h-5 w-5" /> Next</button>
        </div>
      )}
    </div>
  )
}
