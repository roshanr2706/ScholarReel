import { useEffect, useMemo, useState } from 'react'
import { Download, X } from 'lucide-react'
import type { Video } from '../types'
import { useStore } from '../store'
import { hookLabel, pacingHealthy, sayRows } from '../lib/engine'
import { apiUrl } from '../lib/api'

type View = 'series' | 'beats' | 'source'
const VIEWS: { id: View; label: string }[] = [
  { id: 'series', label: 'Course & series' },
  { id: 'beats', label: 'Beats & SAY' },
  { id: 'source', label: 'Source' },
]

export function SeeMoreDrawer({ video, onClose, onOpenVideo }: { video: Video; onClose: () => void; onOpenVideo: (id: string) => void }) {
  const { state } = useStore()
  const [view, setView] = useState<View>('series')
  const [source, setSource] = useState('Loading source…')

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const published = state.videos.filter((v) => v.status === 'published')
  const inSeries = published.filter((v) => v.series === video.series && v.courseCode === video.courseCode).sort((a, b) => a.episode - b.episode)
  const inCourse = published.filter((v) => v.courseCode === video.courseCode && v.series !== video.series)
  const rows = useMemo(() => sayRows(video), [video])
  useEffect(() => {
    if (video.origin === 'upload') return
    const controller = new AbortController()
    void fetch(apiUrl(video.sourceUrl || `/api/videos/${video.id}/source`), { signal: controller.signal })
      .then(res => { if (!res.ok) throw new Error('Source is unavailable.'); return res.text() })
      .then(setSource)
      .catch(err => { if (!controller.signal.aborted) setSource(String(err)) })
    return () => controller.abort()
  }, [video.id, video.sourceUrl, video.origin])

  const download = () => {
    const url = URL.createObjectURL(new Blob([source], { type: 'text/x-python' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `${video.id}.py`
    a.click()
    URL.revokeObjectURL(url)
  }

  const episodeRow = (v: Video) => (
    <button
      key={v.id}
      onClick={() => onOpenVideo(v.id)}
      disabled={v.id === video.id}
      className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left hover:bg-white/5 disabled:bg-accent/10"
    >
      <span className="w-12 shrink-0 font-mono text-xs text-slate-500">
        {v.episode} / {v.total}
      </span>
      <span className="flex-1 font-serif text-lg text-white">{v.title}</span>
      <span className="font-mono text-[10px] text-slate-500">{v.id === video.id ? 'playing' : hookLabel(v.hookStyle)}</span>
    </button>
  )

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/60" onClick={onClose}>
      <div
        className="sheet-up flex max-h-[80dvh] w-full max-w-2xl flex-col rounded-t-2xl bg-panel ring-1 ring-line"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="More about this reel"
      >
        <div className="flex items-center gap-1 border-b border-line px-3 py-2">
          {VIEWS.filter(v => v.id !== 'source' || video.origin !== 'upload').map((v) => (
            <button
              key={v.id}
              onClick={() => setView(v.id)}
              className={`rounded-full px-3 py-1.5 text-sm ${view === v.id ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-white'}`}
            >
              {v.label}
            </button>
          ))}
          <button onClick={onClose} className="ml-auto grid h-8 w-8 place-items-center rounded-full text-slate-400 hover:bg-white/10" aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="overflow-y-auto p-3">
          {view === 'series' && (
            <div className="space-y-4">
              <section>
                <h3 className="px-3 pb-1 font-mono text-[11px] uppercase tracking-widest text-slate-500">
                  {video.series} · {inSeries.length} of {video.total} available
                </h3>
                {inSeries.map(episodeRow)}
              </section>
              {inCourse.length > 0 && (
                <section>
                  <h3 className="px-3 pb-1 font-mono text-[11px] uppercase tracking-widest text-slate-500">More in {video.courseCode}</h3>
                  {inCourse.map(episodeRow)}
                </section>
              )}
            </div>
          )}

          {view === 'beats' && (
            <div className="space-y-2">
              {rows.map((r, i) => {
                const changed = r.say !== r.sentence
                return (
                  <div key={i} className="rounded-lg bg-white/[0.03] px-3 py-2">
                    <div className="flex items-center gap-2 font-mono text-[10px] text-slate-500">
                      <span className="uppercase tracking-widest">{r.segment}</span>
                      <span className="ml-auto">{r.durationSec.toFixed(1)}s</span>
                      <span className={pacingHealthy(r.pacing) ? 'text-emerald-400' : 'text-rose-400'}>{r.pacing.toFixed(2)}x</span>
                    </div>
                    <p className="mt-1 text-sm text-slate-100">{r.sentence}</p>
                    {changed && <p className="mt-1 font-mono text-xs text-accent">say: {r.say}</p>}
                  </div>
                )
              })}
              <p className="px-1 pt-1 text-xs text-slate-500">{video.origin === 'upload' ? 'This finished video was uploaded without a transcript or beat timings.' : video.measured ? 'Durations measured from Kokoro audio; pacing includes the breathing gap.' : 'Durations and pacing are estimates until the pipeline measures real audio.'}</p>
            </div>
          )}

          {view === 'source' && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <span className="font-mono text-xs text-slate-400">source/{video.id}.py</span>
                <button onClick={download} className="flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1.5 text-xs text-white hover:bg-white/15">
                  <Download className="h-3.5 w-3.5" /> Download
                </button>
              </div>
              <pre className="overflow-x-auto rounded-lg bg-canvas p-3 font-mono text-xs leading-relaxed text-slate-300 ring-1 ring-line">{source}</pre>
              <p className="px-1 pt-2 text-xs text-slate-500">Render this export from the ScholarReel project root using the worker dependencies.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
