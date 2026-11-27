import { useEffect, useState } from 'react'
import { Check, Sparkles } from 'lucide-react'
import type { ReportView, Video } from '../types'
import { request } from '../lib/api'
import { useStore } from '../store'
import { REPORT_LABELS, Sheet } from './ReportSheet'
import { btn } from './ui'

interface FixItem { id: string; action: 'fix' | 'clarify'; change: string; beats: number[]; reportIds: string[] }
interface FixPreview { id: string; items: FixItem[]; notChanging: { reportIds: string[]; reason: string }[] }

/** The author's preview of "regenerate with fixes": untick anything they disagree with, then confirm. */
export function FixPreviewSheet({ video, reports, onClose }: { video: Video; reports: ReportView[]; onClose: () => void }) {
  const { state, refresh } = useStore()
  const [preview, setPreview] = useState<FixPreview | null>(null)
  const [ticked, setTicked] = useState<Set<string>>(new Set())
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState('')
  const direct = !!state.user?.canGenerate && state.generationEnabled

  useEffect(() => {
    request<FixPreview>(`/api/videos/${video.id}/fix-preview`, { method: 'POST' })
      .then(p => { setPreview(p); setTicked(new Set(p.items.map(i => i.id))) })
      .catch(err => setError(err instanceof Error ? err.message : 'The fix preview didn’t work.'))
  }, [video.id])

  const byId = new Map(reports.map(r => [r.id, r]))
  const quotes = (ids: string[]) => (
    <ul className="mt-1.5 space-y-1">
      {ids.map(id => byId.get(id)).filter(Boolean).map(r => (
        <li key={r!.id} className="text-xs text-soft">
          <span className="font-bold">{REPORT_LABELS[r!.kind]}</span> · @{r!.username}{r!.note ? `: “${r!.note}”` : ''}
        </li>
      ))}
    </ul>
  )

  const confirm = async () => {
    setBusy(true); setError('')
    try {
      await request(`/api/videos/${video.id}/regenerate`, { method: 'POST', body: JSON.stringify({ previewId: preview!.id, items: [...ticked] }) })
      await refresh()
      setDone(direct ? 'On it! The new version lands in your drafts. Watch it, then post it to replace this one.'
        : 'Sent to the admin. Once they approve, the new version lands in your drafts.')
    } catch (err) { setError(err instanceof Error ? err.message : 'That did not work.') }
    finally { setBusy(false) }
  }

  return (
    <Sheet title="Regenerate with fixes" onClose={onClose}>
      {done ? (
        <div className="space-y-3">
          <p role="status" className="rounded-2xl bg-mint-soft px-4 py-3 text-sm font-semibold text-[#25936a]">{done}</p>
          <button type="button" onClick={onClose} className={`${btn('ghost', 'lg')} w-full`}>Done</button>
        </div>
      ) : !preview ? (
        error ? <p role="alert" className="rounded-2xl bg-rose-soft px-4 py-3 text-sm font-semibold text-rose">{error}</p>
          : <p className="py-6 text-center font-semibold text-soft">Reading the reports…</p>
      ) : (
        <div className="space-y-4">
          <p className="text-sm text-soft">Here’s what would change. Untick anything you disagree with. Only the parts these touch are rewritten.</p>
          {preview.items.length === 0 && <p className="rounded-2xl bg-cream px-4 py-3 text-sm font-semibold text-soft">Nothing to change. The reports don’t seem to need a fix.</p>}
          <ul className="space-y-2">
            {preview.items.map(item => {
              const on = ticked.has(item.id)
              return (
                <li key={item.id}>
                  <button type="button" role="checkbox" aria-checked={on}
                    onClick={() => { const next = new Set(ticked); if (on) next.delete(item.id); else next.add(item.id); setTicked(next) }}
                    className={`flex w-full gap-3 rounded-2xl px-3.5 py-3 text-left ring-2 transition ${on ? 'bg-lilac-soft ring-lilac' : 'bg-paper ring-line'}`}>
                    <span className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-md ${on ? 'bg-lilac text-white' : 'ring-2 ring-line'}`}>{on && <Check className="h-3.5 w-3.5" strokeWidth={3} />}</span>
                    <span className="min-w-0">
                      <span className={`mr-2 rounded-full px-2 py-0.5 text-[11px] font-extrabold ${item.action === 'fix' ? 'bg-peach-soft text-peach' : 'bg-sky-soft text-[#2b7fc2]'}`}>{item.action === 'fix' ? 'Fix' : 'Clarify'}</span>
                      <span className="text-[15px] font-semibold text-ink">{item.change}</span>
                      {quotes(item.reportIds)}
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
          {preview.notChanging.length > 0 && (
            <section>
              <h3 className="mb-1.5 font-display text-base font-semibold text-ink">Not changing</h3>
              <ul className="space-y-2">
                {preview.notChanging.map((entry, i) => (
                  <li key={i} className="rounded-2xl bg-cream px-3.5 py-2.5">
                    <p className="text-sm font-semibold text-soft">{entry.reason}</p>
                    {quotes(entry.reportIds)}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {error && <p role="alert" className="rounded-2xl bg-rose-soft px-3 py-2 text-sm font-semibold text-rose">{error}</p>}
          <button type="button" onClick={() => void confirm()} disabled={busy || ticked.size === 0} className={`${btn('primary', 'lg')} w-full`}>
            <Sparkles className="h-5 w-5" /> {busy ? 'Sending…' : direct ? 'Make the new version' : 'Send to the admin'}
          </button>
        </div>
      )}
    </Sheet>
  )
}
