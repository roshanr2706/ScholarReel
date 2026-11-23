import { useEffect, useState } from 'react'
import { FileUp } from 'lucide-react'
import type { HookStyle, Voice } from '../types'
import { useStore } from '../store'
import { HOOKS, hookLabel, normalizeCourseCode } from '../lib/engine'
import { JobList } from './JobList'
import { UploadVideo } from './UploadVideo'

export const VOICES: { id: Voice; label: string }[] = [
  { id: 'af_heart', label: 'Kokoro · af_heart' },
  { id: 'am_adam', label: 'Kokoro · am_adam' },
]

const field = 'w-full rounded-lg bg-white/5 px-3 py-2.5 text-base text-white outline-none ring-1 ring-line placeholder:text-slate-500 focus:ring-accent/60'
const label = 'mb-1 block text-xs text-slate-400'

export function AddVideo({ prefillCourse, onViewDrafts }: { prefillCourse: string; onViewDrafts: () => void }) {
  const { state, createJob } = useStore()
  const [course, setCourse] = useState(prefillCourse)
  const [notes, setNotes] = useState('')
  const [voice, setVoice] = useState<Voice>(state.voice)
  const [hook, setHook] = useState<HookStyle | 'auto'>('auto')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [mode, setMode] = useState<'notes' | 'upload'>('notes')

  useEffect(() => setCourse(prefillCourse), [prefillCourse])

  const drafts = state.videos.filter((v) => v.status === 'draft').length

  const onFile = async (file: File | undefined) => {
    if (!file) return
    setNotes(await file.text())
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    const code = normalizeCourseCode(course)
    if (!code) return setError('Enter a course code like CPSC 221.')
    if (notes.trim().length < 40) return setError('Add a few more lines of notes.')
    setError('')
    setSubmitting(true)
    const created = await createJob({
      courseCode: code,
      courseTitle: state.courses.find((c) => c.code === code)?.title ?? '',
      rawNotes: notes,
      voice,
      hookStyle: hook === 'auto' ? undefined : hook,
    })
    setSubmitting(false)
    if (created) setNotes('')
  }

  return (
    <div className="mx-auto h-full max-w-2xl overflow-y-auto px-4 pb-6 pt-4">
      <h1 className="font-serif text-3xl text-white">{mode === 'notes' ? 'Notes to video' : 'Upload finished video'}</h1>
      <div className="mt-3 flex gap-2" role="group" aria-label="Add video method">
        {(['notes', 'upload'] as const).map(method => <button key={method} onClick={() => setMode(method)} aria-pressed={mode === method}
          className={`rounded-full px-3 py-1.5 text-sm ${mode === method ? 'bg-white text-black' : 'bg-white/5 text-slate-300'}`}>
          {method === 'notes' ? 'Generate from notes' : 'Upload MP4'}
        </button>)}
      </div>
      {mode === 'notes' && <>
      <p className="mt-3 text-sm text-slate-400">Paste lecture notes; the reel lands in your drafts for review before it reaches the feed.</p>

      {!state.generationEnabled && <p className="mt-3 rounded-lg bg-amber-400/10 px-3 py-2 text-xs text-amber-200">
        {state.generationReason || 'Connecting to the generation service…'}
      </p>}

      <form onSubmit={(e) => void submit(e)} className="mt-4 space-y-4">
        <div>
          <label className={label} htmlFor="course">Course</label>
          <input id="course" list="course-list" value={course} onChange={(e) => setCourse(e.target.value)} placeholder="CPSC 221" className={`${field} font-mono`} />
          <datalist id="course-list">
            {state.courses.map((c) => (
              <option key={c.code} value={c.code}>{c.title}</option>
            ))}
          </datalist>
        </div>

        <div>
          <div className="mb-1 flex items-center justify-between">
            <label className="text-xs text-slate-400" htmlFor="notes">Lecture notes</label>
            <label className="flex cursor-pointer items-center gap-1.5 text-xs text-accent">
              <FileUp className="h-3.5 w-3.5" /> Upload .md / .txt
              <input type="file" accept=".md,.txt,text/plain,text/markdown" className="hidden" onChange={(e) => void onFile(e.target.files?.[0])} />
            </label>
          </div>
          <textarea
            id="notes"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            rows={9}
            placeholder={'# Amortized analysis of dynamic arrays\nAppending is usually constant time. When the array is full…'}
            className={`${field} resize-y font-mono text-sm leading-relaxed`}
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className={label} htmlFor="voice">Voice</label>
            <select id="voice" value={voice} onChange={(e) => setVoice(e.target.value as Voice)} className={field}>
              {VOICES.map((v) => (
                <option key={v.id} value={v.id} className="bg-panel">{v.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className={label} htmlFor="hook">Opening hook</label>
            <select id="hook" value={hook} onChange={(e) => setHook(e.target.value as HookStyle | 'auto')} className={field}>
              <option value="auto" className="bg-panel">Auto (rotate)</option>
              {HOOKS.map((h) => (
                <option key={h} value={h} className="bg-panel">{hookLabel(h)}</option>
              ))}
            </select>
          </div>
        </div>

        {error && <p className="text-sm text-rose-400">{error}</p>}

        <button type="submit" disabled={submitting || !state.generationEnabled} className="w-full rounded-full bg-accent py-3 text-sm font-medium text-black disabled:opacity-40">
          {submitting ? 'Submitting…' : 'Generate video'}
        </button>
      </form>
      </>}
      {mode === 'upload' && <UploadVideo prefillCourse={prefillCourse} />}

      <div className="mt-6 space-y-3">
        <JobList />
        {drafts > 0 && (
          <button onClick={onViewDrafts} className="w-full rounded-lg bg-white/5 py-2.5 text-sm text-white ring-1 ring-line">
            {drafts} draft{drafts === 1 ? '' : 's'} ready to review
          </button>
        )}
      </div>
    </div>
  )
}
