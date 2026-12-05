import { useEffect, useState, type ReactNode } from 'react'
import { Flag, X } from 'lucide-react'
import type { ReportKind, ReportView, Video } from '../types'
import { request } from '../lib/api'
import { useStore } from '../store'
import { btn, label } from './ui'

export const REPORT_LABELS: Record<ReportKind, string> = {
  wrong_fact: 'Wrong fact', confusing: 'Confusing', mispronounced: 'Mispronounced', visual: 'Visual problem',
}
const NEEDS_NOTE: ReportKind[] = ['wrong_fact', 'confusing']

export const clock = (sec: number) => `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, '0')}`

/** A bottom sheet in the app's style. */
export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-[#1a1730]/60 backdrop-blur-[2px]" onClick={onClose}>
      <div role="dialog" aria-label={title} onClick={e => e.stopPropagation()}
        className="sheet-up flex max-h-[88dvh] w-full max-w-2xl flex-col rounded-t-[32px] bg-paper pb-[env(safe-area-inset-bottom)] text-ink shadow-soft">
        <div className="mx-auto mt-2 h-1.5 w-10 rounded-full bg-line" aria-hidden="true" />
        <div className="flex items-center gap-2 px-4 py-2">
          <h2 className="font-display text-xl font-semibold">{title}</h2>
          <button onClick={onClose} className="ml-auto grid h-9 w-9 place-items-center rounded-full bg-cream text-soft hover:text-ink" aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="overflow-y-auto px-4 pb-4">{children}</div>
      </div>
    </div>
  )
}

/** Report a problem pinned to a sentence (or a moment, for uploaded videos). */
export function ReportSheet({ video, sentenceIndex, atSec, onClose, onSent }: {
  video: Video; sentenceIndex: number; atSec: number; onClose: () => void; onSent?: (report: ReportView) => void
}) {
  const { refresh } = useStore()
  const rows = video.sayRows ?? []
  const upload = !rows.length  // no transcript (an upload with no speech): pin a moment
  const [kind, setKind] = useState<ReportKind | null>(null)
  const [pick, setPick] = useState(Math.min(sentenceIndex, Math.max(0, rows.length - 1)))
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const needsNote = !!kind && NEEDS_NOTE.includes(kind)

  const submit = async () => {
    if (!kind) return
    setBusy(true); setError('')
    try {
      const report = await request<ReportView>(`/api/videos/${video.id}/reports`, { method: 'POST', body: JSON.stringify({
        kind, note, ...(upload ? { atSec: Math.round(atSec * 10) / 10 } : { sentenceIndex: pick }) }) })
      await refresh()
      onSent?.(report)
      onClose()
    } catch (err) { setError(err instanceof Error ? err.message : 'That did not work.') }
    finally { setBusy(false) }
  }

  return (
    <Sheet title="Report a problem" onClose={onClose}>
      <p className={label}>What’s wrong?</p>
      <div className="flex flex-wrap gap-2">
        {(Object.keys(REPORT_LABELS) as ReportKind[]).map(k => (
          <button key={k} type="button" onClick={() => setKind(k)} aria-pressed={kind === k}
            className={`rounded-full px-3.5 py-2 text-sm font-extrabold ring-2 transition active:scale-95 ${kind === k ? 'bg-lilac text-white ring-lilac' : 'bg-paper text-soft ring-line'}`}>
            {REPORT_LABELS[k]}
          </button>
        ))}
      </div>

      <p className={`${label} mt-4`}>{upload ? 'When' : 'Which sentence?'}</p>
      {upload ? (
        <p className="rounded-2xl bg-cream px-3.5 py-2.5 text-sm font-bold text-ink">At {clock(atSec)} in the video</p>
      ) : (
        <ul className="max-h-56 space-y-1.5 overflow-y-auto rounded-2xl bg-cream p-1.5" role="radiogroup" aria-label="Sentence">
          {rows.map((row, i) => (
            <li key={i}>
              <button type="button" role="radio" aria-checked={pick === i} onClick={() => setPick(i)}
                className={`w-full rounded-xl px-3 py-2 text-left text-[15px] transition ${pick === i ? 'bg-paper font-semibold text-ink ring-2 ring-lilac' : 'text-soft hover:bg-paper/60'}`}>
                {row.sentence}
              </button>
            </li>
          ))}
        </ul>
      )}

      <label className={`${label} mt-4`} htmlFor="report-note">
        {kind === 'mispronounced' ? 'Which word? (optional)' : needsNote ? 'What should it say, or what confused you?' : 'Anything to add? (optional)'}
      </label>
      <textarea id="report-note" value={note} onChange={e => setNote(e.target.value.slice(0, 500))} rows={3}
        className="w-full rounded-2xl bg-paper px-4 py-3 text-[15px] text-ink ring-2 ring-line placeholder:text-faint focus:outline-none focus:ring-lilac" />
      <p className="mt-1 text-right text-xs font-semibold text-faint">{note.length}/500</p>

      {error && <p role="alert" className="mt-2 rounded-2xl bg-rose-soft px-3 py-2 text-sm font-semibold text-rose">{error}</p>}
      <button type="button" onClick={() => void submit()} disabled={busy || !kind || (needsNote && !note.trim())} className={`${btn('primary', 'lg')} mt-3 w-full`}>
        <Flag className="h-5 w-5" /> {busy ? 'Sending…' : 'Send report'}
      </button>
      <p className="mt-2 text-center text-xs font-semibold text-faint">Reports are public under the reel, with your username.</p>
    </Sheet>
  )
}
