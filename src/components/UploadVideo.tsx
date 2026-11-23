import { useEffect, useRef, useState } from 'react'
import type { HookStyle } from '../types'
import { useStore } from '../store'
import { HOOKS, hookLabel, normalizeCourseCode } from '../lib/engine'

const field = 'w-full rounded-lg bg-white/5 px-3 py-2.5 text-base text-white outline-none ring-1 ring-line placeholder:text-slate-500 focus:ring-accent/60'
const label = 'mb-1 block text-xs text-slate-400'

export function UploadVideo({ prefillCourse }: { prefillCourse: string }) {
  const { state, uploadVideo } = useStore()
  const [course, setCourse] = useState(prefillCourse)
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [series, setSeries] = useState('')
  const [episode, setEpisode] = useState(1)
  const [total, setTotal] = useState(1)
  const [hook, setHook] = useState<HookStyle>('question')
  const [error, setError] = useState('')
  const [uploading, setUploading] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const picker = useRef<HTMLInputElement>(null)
  useEffect(() => setCourse(prefillCourse), [prefillCourse])

  const choose = (selected?: File) => {
    setError('')
    setSubmitted(false)
    setFile(null)
    if (!selected) return
    if (!/\.mp4$/i.test(selected.name)) return setError('Choose an MP4 video.')
    if (selected.size > 500 * 1024 * 1024) return setError('The maximum upload size is 500 MB.')
    if (selected.size === 0) return setError('This file is empty. Choose a playable MP4.')
    setFile(selected)
    setTitle(selected.name.replace(/\.mp4$/i, '').replace(/[_-]+/g, ' ').slice(0, 100))
  }

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    const code = normalizeCourseCode(course)
    if (!code) return setError('Enter a course code like CPSC 221.')
    if (!file || !title.trim()) return setError('Choose a video and enter its title.')
    if (!Number.isInteger(episode) || !Number.isInteger(total) || episode < 1 || total < episode || total > 100) return setError('Enter a valid episode and series total between 1 and 100.')
    setError('')
    setSubmitted(false)
    setUploading(true)
    const success = await uploadVideo(file, { courseCode: code, courseTitle: state.courses.find(c => c.code === code)?.title || '',
      title: title.trim(), series: series.trim(), episode, total, hookStyle: hook })
    setUploading(false)
    if (success) {
      setFile(null)
      setTitle('')
      setSubmitted(true)
      if (picker.current) picker.current.value = ''
    }
  }

  return <form onSubmit={e => void submit(e)} className="mt-4 space-y-4">
    <p className="text-sm text-slate-400">Upload a finished MP4. Your video and audio stay together, and the reel lands in Drafts for review.</p>
    <div>
      <label className={label} htmlFor="finished-video">Finished video</label>
      <input ref={picker} id="finished-video" type="file" accept=".mp4,video/mp4" disabled={uploading}
        onChange={e => choose(e.target.files?.[0])} className={`${field} file:mr-3 file:rounded-full file:border-0 file:bg-white/10 file:px-3 file:py-1 file:text-sm file:text-white`} />
      <p className="mt-1 text-xs text-slate-500">MP4 · up to 500 MB and 30 minutes. Vertical video fits the feed best.</p>
    </div>
    <div>
      <label className={label} htmlFor="upload-title">Title</label>
      <input id="upload-title" value={title} maxLength={100} onChange={e => setTitle(e.target.value)} className={field} placeholder="Which byte comes first?" />
    </div>
    <div>
      <label className={label} htmlFor="upload-course">Course</label>
      <input id="upload-course" list="upload-course-list" value={course} onChange={e => setCourse(e.target.value)} className={`${field} font-mono`} placeholder="CPSC 213" />
      <datalist id="upload-course-list">{state.courses.map(c => <option key={c.code} value={c.code}>{c.title}</option>)}</datalist>
    </div>
    <details className="rounded-lg bg-white/[0.03] p-3 ring-1 ring-line">
      <summary className="cursor-pointer text-sm text-slate-300">Series &amp; opening hook (optional)</summary>
      <div className="mt-3 space-y-3">
        <div><label className={label} htmlFor="upload-series">Series</label><input id="upload-series" value={series} maxLength={100} onChange={e => setSeries(e.target.value)} className={field} placeholder="Use the video title" /></div>
        <div className="grid grid-cols-2 gap-3">
          <div><label className={label} htmlFor="upload-episode">Episode</label><input id="upload-episode" type="number" min={1} max={100} value={episode} onChange={e => setEpisode(Number(e.target.value))} className={field} /></div>
          <div><label className={label} htmlFor="upload-total">Episodes in series</label><input id="upload-total" type="number" min={1} max={100} value={total} onChange={e => setTotal(Number(e.target.value))} className={field} /></div>
        </div>
        <div><label className={label} htmlFor="upload-hook">Opening hook</label><select id="upload-hook" value={hook} onChange={e => setHook(e.target.value as HookStyle)} className={field}>{HOOKS.map(h => <option key={h} value={h} className="bg-panel">{hookLabel(h)}</option>)}</select></div>
      </div>
    </details>
    {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
    {submitted && <p role="status" className="text-sm text-emerald-400">Upload received. It will appear in Drafts after processing.</p>}
    {uploading && <p role="status" className="text-xs text-slate-400">Uploading your video… Keep this page open until the upload finishes.</p>}
    <button type="submit" disabled={uploading || !file} className="w-full rounded-full bg-accent py-3 text-sm font-medium text-black disabled:opacity-40">{uploading ? 'Uploading…' : 'Upload to drafts'}</button>
  </form>
}
