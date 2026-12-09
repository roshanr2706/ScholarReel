import { useCallback, useEffect, useRef, useState } from 'react'
import { MessageCircleReply, Sparkles, Upload } from 'lucide-react'
import type { ReportView, Video } from '../types'
import { request } from '../lib/api'
import { useStore } from '../store'
import { REPORT_LABELS, clock } from './ReportSheet'
import { FixPreviewSheet } from './FixPreviewSheet'
import { MAX_UPLOAD_MB, uploadTooLarge } from '../lib/uploads'
import { btn } from './ui'

const KIND_STYLE: Record<ReportView['kind'], string> = {
  wrong_fact: 'bg-rose-soft text-rose', confusing: 'bg-butter-soft text-[#8a5d05]',
  mispronounced: 'bg-sky-soft text-[#2b7fc2]', visual: 'bg-lilac-soft text-lilac-deep',
}

/** Reports under a reel: public to anyone who can see it. The author can reply and regenerate. */
export function FeedbackList({ video, reloadKey = 0 }: { video: Video; reloadKey?: number }) {
  const { refresh, uploadVideo } = useStore()
  const picker = useRef<HTMLInputElement>(null)
  const [replacing, setReplacing] = useState<'' | 'sending' | 'sent'>('')
  const [reports, setReports] = useState<ReportView[] | null>(null)
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const [fixing, setFixing] = useState(false)
  const load = useCallback(() => request<ReportView[]>(`/api/videos/${video.id}/reports`).then(setReports).catch(() => setReports([])), [video.id])
  useEffect(() => { void load() }, [load, reloadKey])

  const reply = async (id: string) => {
    setError('')
    try {
      await request(`/api/reports/${id}/reply`, { method: 'POST', body: JSON.stringify({ text: drafts[id] ?? '' }) })
      await Promise.all([load(), refresh()])
    } catch (err) { setError(err instanceof Error ? err.message : 'That did not work.') }
  }

  // An upload can't be regenerated; its author fixes the video and uploads it as the next version.
  const replace = async (file?: File) => {
    if (!file) return
    setError('')
    if (!/\.mp4$/i.test(file.name)) return setError('Choose an MP4 video.')
    if (file.size > MAX_UPLOAD_MB * 1024 * 1024) return setError(uploadTooLarge())
    setReplacing('sending')
    const ok = await uploadVideo(file, { courseCode: video.courseCode, title: video.title, series: video.series,
      episode: video.episode, total: video.total, hookStyle: video.hookStyle, replaces: video.id })
    setReplacing(ok ? 'sent' : '')
    if (picker.current) picker.current.value = ''
  }

  const stats = video.feedback
  return (
    <div className="space-y-3">
      {stats && (
        <div className="rounded-2xl bg-cream px-3.5 py-3">
          <p className="text-sm font-bold text-ink">{stats.reporters} of {stats.threshold} people reported problems</p>
          <p className="mt-0.5 text-xs font-semibold text-soft">{stats.likes} like{stats.likes === 1 ? '' : 's'} · {stats.dislikes} dislike{stats.dislikes === 1 ? '' : 's'} · only you{video.mine ? '' : ' (admin)'} can see these</p>
          {video.mine && video.origin === 'upload' && !video.replacedBy && (
            <>
              <input ref={picker} type="file" accept="video/mp4,.mp4" className="hidden" onChange={e => void replace(e.target.files?.[0])} />
              <button type="button" onClick={() => picker.current?.click()} disabled={replacing === 'sending'} className={`${btn('primary', 'md')} mt-3 w-full`}>
                <Upload className="h-4 w-4" /> {replacing === 'sending' ? 'Uploading…' : 'Upload a fixed version'}
              </button>
              {replacing === 'sent' && <p className="mt-2 text-xs font-semibold text-soft">It’s in your drafts. Publishing it replaces this reel and marks these reports addressed.</p>}
            </>
          )}
          {video.mine && stats.canRegenerate && (
            <button type="button" onClick={() => setFixing(true)} className={`${btn('primary', 'md')} mt-3 w-full`}>
              <Sparkles className="h-4 w-4" /> Regenerate with fixes
            </button>
          )}
        </div>
      )}
      {error && <p role="alert" className="rounded-2xl bg-rose-soft px-3 py-2 text-sm font-semibold text-rose">{error}</p>}
      {reports?.length === 0 && <p className="px-1 py-4 text-center text-sm font-semibold text-faint">No reports yet. Spot a problem? Tap the thumbs down on the reel.</p>}
      <ul className="space-y-2.5">
        {reports?.map(r => (
          <li key={r.id} className={`rounded-2xl px-3.5 py-3 ring-1 ring-line ${r.state === 'open' ? 'bg-paper' : 'bg-cream'}`}>
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-extrabold ${KIND_STYLE[r.kind]}`}>{REPORT_LABELS[r.kind]}</span>
              <span className="text-xs font-bold text-soft">@{r.username}</span>
              {r.state === 'closed' && <span className="text-xs font-bold text-faint">Closed</span>}
              {r.state === 'addressed' && <span className="rounded-full bg-mint-soft px-2 py-0.5 text-[11px] font-extrabold text-[#25936a]">Addressed in version {r.addressedVersion}</span>}
            </div>
            {r.sentence && <p className="mt-1.5 border-l-4 border-line pl-2.5 text-sm italic text-soft">“{r.sentence}”</p>}
            {r.atSec !== undefined && <p className="mt-1.5 text-sm font-semibold text-soft">At {clock(r.atSec)}</p>}
            {r.note && <p className="mt-1.5 text-[15px] text-ink">{r.note}</p>}
            {r.reply && (
              <p className="mt-2 rounded-xl bg-lilac-soft px-3 py-2 text-sm text-ink">
                <span className="font-bold">{r.replyBy === video.authorName ? 'Author' : `@${r.replyBy}`}:</span> {r.reply}
              </p>
            )}
            {video.mine && r.state === 'open' && r.kind !== 'mispronounced' && (
              <div className="mt-2.5">
                <div className="flex gap-2">
                  <input value={drafts[r.id] ?? ''} onChange={e => setDrafts({ ...drafts, [r.id]: e.target.value.slice(0, 500) })}
                    placeholder="Explain what you meant" aria-label="Reply"
                    className="min-w-0 flex-1 rounded-2xl bg-paper px-3.5 py-2 text-sm text-ink ring-2 ring-line focus:outline-none focus:ring-lilac" />
                  <button type="button" onClick={() => void reply(r.id)} disabled={!drafts[r.id]?.trim()} className={btn('soft', 'sm')}>
                    <MessageCircleReply className="h-4 w-4" /> Reply
                  </button>
                </div>
                <p className="mt-1 text-[11px] font-semibold text-faint">Replying closes the report. It still counts, and a new version will explain this point more clearly.</p>
              </div>
            )}
          </li>
        ))}
      </ul>
      {fixing && reports && <FixPreviewSheet video={video} reports={reports} onClose={() => { setFixing(false); void load() }} />}
    </div>
  )
}
