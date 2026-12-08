import { useEffect, useMemo, useState } from 'react'
import { Download, Flag, X } from 'lucide-react'
import { FeedbackList } from './FeedbackList'
import type { Video } from '../types'
import { useStore } from '../store'
import { describeSay, pacingHealthy, sayRows } from '../lib/engine'
import { hookInfo } from '../lib/labels'
import { CourseTag } from './ui'
import { apiUrl } from '../lib/api'

export type DrawerView = 'series' | 'beats' | 'feedback' | 'source'
type View = DrawerView
const VIEWS: { id: View; label: string }[] = [
  { id: 'series', label: 'Episodes' },
  { id: 'beats', label: 'Script' },
  { id: 'feedback', label: 'Feedback' },
  { id: 'source', label: 'Source' },
]

export function SeeMoreDrawer({ video, onClose, onOpenVideo, onReport, initialView = 'series', reloadKey = 0 }: {
  video: Video; onClose: () => void; onOpenVideo: (id: string) => void
  /** Opens the report sheet on this sentence; absent when this person can't report the reel. */
  onReport?: (sentenceIndex: number) => void; initialView?: View; reloadKey?: number
}) {
  const { state } = useStore()
  const showSource = state.showSource && video.origin !== 'upload'
  const [view, setView] = useState<View>(initialView === 'source' && !showSource ? 'series' : initialView)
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
    if (!showSource) return
    const controller = new AbortController()
    void fetch(apiUrl(video.sourceUrl || `/api/videos/${video.id}/source`), { signal: controller.signal })
      .then(res => { if (!res.ok) throw new Error('Source is unavailable.'); return res.text() })
      .then(setSource)
      .catch(err => { if (!controller.signal.aborted) setSource(String(err)) })
    return () => controller.abort()
  }, [video.id, video.sourceUrl, showSource])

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
      className="flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left transition hover:bg-cream disabled:bg-lilac-soft"
    >
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-cream text-sm font-extrabold text-soft">
        {v.episode}
      </span>
      <span className="flex-1 font-display text-base font-semibold text-ink">{v.title}</span>
      <span className="text-xs font-bold text-faint">{v.id === video.id ? 'Playing now' : hookInfo(v.hookStyle).label}</span>
    </button>
  )

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-[#1a1730]/60 backdrop-blur-[2px]" onClick={onClose}>
      <div
        className="sheet-up flex max-h-[80dvh] w-full max-w-2xl flex-col rounded-t-[32px] bg-paper pb-[env(safe-area-inset-bottom)] text-ink shadow-soft"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="More about this reel"
      >
        <div className="mx-auto mt-2 h-1.5 w-10 rounded-full bg-line" aria-hidden="true" />
        <div className="flex items-center gap-1 px-3 py-2">
          {VIEWS.filter(v => v.id !== 'source' || showSource).map((v) => (
            <button
              key={v.id}
              onClick={() => setView(v.id)}
              className={`rounded-full px-3.5 py-2 text-sm font-bold transition ${view === v.id ? 'bg-lilac text-white shadow-pop' : 'text-soft hover:text-ink'}`}
            >
              {v.label}
            </button>
          ))}
          <button onClick={onClose} className="ml-auto grid h-9 w-9 place-items-center rounded-full bg-cream text-soft hover:text-ink" aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="overflow-y-auto p-3">
          {view === 'series' && (
            <div className="space-y-4">
              <section>
                <h3 className="flex items-center gap-2 px-3 pb-1.5 font-display text-base font-semibold text-ink">
                  {video.series} <span className="text-sm font-bold text-faint">· {inSeries.length} of {video.total} ready</span>
                </h3>
                {inSeries.map(episodeRow)}
              </section>
              {inCourse.length > 0 && (
                <section>
                  <h3 className="flex items-center gap-2 px-3 pb-1.5 font-display text-base font-semibold text-ink">More in <CourseTag code={video.courseCode} /></h3>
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
                  <div key={i} className="rounded-2xl bg-cream px-3.5 py-2.5">
                    <div className="flex items-center gap-2 text-[11px] font-bold text-faint">
                      <span className="uppercase tracking-widest">{r.segment}</span>
                      <span className="ml-auto">{r.durationSec.toFixed(1)}s</span>
                      {video.origin !== 'upload' && <span className={pacingHealthy(r.pacing) ? 'text-[#25936a]' : 'text-rose'} title="Pacing">{r.pacing.toFixed(2)}x</span>}
                    </div>
                    <div className="mt-1 flex items-start gap-2">
                      <p className="flex-1 text-[15px] text-ink">{r.sentence}</p>
                      {onReport && video.sayRows && (
                        <button type="button" onClick={() => onReport(i)} aria-label={`Report a problem with: ${r.sentence}`}
                          className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-faint hover:bg-paper hover:text-rose">
                          <Flag className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                    {changed && <p className="mt-1 text-xs font-semibold text-lilac-deep">Spoken as: “{describeSay(r.say)}”</p>}
                  </div>
                )
              })}
              <p className="px-1 pt-1 text-xs font-semibold text-faint">{video.origin === 'upload' ? (rows.length ? 'Times come from the uploaded video’s own speech.' : 'This uploaded video has no speech to transcribe.') : video.measured ? 'Times come from the recorded voice, including a short pause after each sentence.' : 'Durations and pacing are estimates until the pipeline measures real audio.'}</p>
            </div>
          )}

          {view === 'feedback' && <FeedbackList video={video} reloadKey={reloadKey} />}

          {view === 'source' && showSource && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <span className="truncate font-mono text-xs text-soft">source/{video.id}.py</span>
                <button onClick={download} className="flex shrink-0 items-center gap-1.5 rounded-full bg-lilac-soft px-3.5 py-1.5 text-xs font-bold text-lilac-deep hover:bg-lilac/20">
                  <Download className="h-3.5 w-3.5" /> Download
                </button>
              </div>
              <pre className="overflow-x-auto rounded-2xl bg-[#1a1730] p-3.5 font-mono text-xs leading-relaxed text-[#e6e1ff]">{source}</pre>
              <p className="px-1 pt-2 text-xs font-semibold text-faint">For tinkerers: render this export from the ScholarReel project root using the worker dependencies.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
