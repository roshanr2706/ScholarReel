import { useEffect, useRef, useState } from 'react'
import { Film, Upload } from 'lucide-react'
import type { HookStyle } from '../types'
import { useStore } from '../store'
import { normalizeCourseCode } from '../lib/engine'
import { MAX_UPLOAD_MB, uploadTooLarge } from '../lib/uploads'
import { HOOK_INFO } from '../lib/labels'
import { Card, SectionTitle, btn, field, label } from './ui'
import { CourseField } from './CoursePicker'

export function UploadVideo({ prefillCourse }: { prefillCourse: string }) {
  const { state, uploadVideo } = useStore()
  const [course, setCourse] = useState(prefillCourse)
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [series, setSeries] = useState('')
  const [episode, setEpisode] = useState(1)
  const [total, setTotal] = useState(1)
  const [hook, setHook] = useState<HookStyle>('question')
  const [topics, setTopics] = useState('')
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
    if (selected.size > MAX_UPLOAD_MB * 1024 * 1024) return setError(uploadTooLarge())
    if (selected.size === 0) return setError('This file is empty. Choose a video that plays.')
    setFile(selected)
    setTitle(selected.name.replace(/\.mp4$/i, '').replace(/[_-]+/g, ' ').slice(0, 100))
  }

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    const code = normalizeCourseCode(course)
    if (!code) return setError('Pick the course, like CPSC 221.')
    if (!file || !title.trim()) return setError('Choose a video and give it a title.')
    const topicList = topics.split(/[,;]/).map(t => t.trim()).filter(Boolean)
    if (topicList.length > 8 || topicList.some(t => t.length > 60)) return setError('Give at most 8 topics, each up to 60 characters.')
    if (!Number.isInteger(episode) || !Number.isInteger(total) || episode < 1 || total < episode || total > 100) return setError('Episode numbers need to be between 1 and 100, and the episode can’t be bigger than the total.')
    setError('')
    setSubmitted(false)
    setUploading(true)
    const success = await uploadVideo(file, { courseCode: code, courseTitle: state.courses.find(c => c.code === code)?.title || '',
      title: title.trim(), series: series.trim(), episode, total, hookStyle: hook, ...(topicList.length ? { topics: topicList.join('; ') } : {}) })
    setUploading(false)
    if (success) {
      setFile(null)
      setTitle('')
      setTopics('')
      setSubmitted(true)
      if (picker.current) picker.current.value = ''
    }
  }

  return <form onSubmit={e => void submit(e)} className="mt-4 space-y-4">
    <Card>
      <SectionTitle icon={Film} tone="sky">Your video</SectionTitle>
      <p className="-mt-1 mb-3 text-sm text-soft">Already have a finished MP4? Add it here. It goes to your drafts so you can check it first.</p>
      <button type="button" onClick={() => picker.current?.click()} disabled={uploading}
        className="flex w-full flex-col items-center gap-2 rounded-2xl border-2 border-dashed border-sky/50 bg-sky-soft/60 px-4 py-6 text-center transition hover:bg-sky-soft">
        <Upload className="h-7 w-7 text-[#2b7fc2]" />
        <span className="font-display text-base font-semibold text-ink">{file ? file.name : 'Choose an MP4'}</span>
        <span className="text-xs font-semibold text-soft">{file ? `${(file.size / 1024 / 1024).toFixed(1)} MB` : 'A finished short video, up to 100 MB and 30 minutes (not a lecture recording) · tall videos look best'}</span>
      </button>
      <input ref={picker} id="finished-video" type="file" accept=".mp4,video/mp4" disabled={uploading} className="hidden"
        onChange={e => choose(e.target.files?.[0])} aria-label="Finished video" />

      <div className="mt-3 space-y-3">
        <div>
          <label className={label} htmlFor="upload-title">Title</label>
          <input id="upload-title" value={title} maxLength={100} onChange={e => setTitle(e.target.value)} className={field} placeholder="Which byte comes first?" />
        </div>
        <div>
          <label className={label} htmlFor="upload-course">Course</label>
          <CourseField id="upload-course" value={course} onChange={setCourse} suggestions={state.myCourses} />
        </div>
        <div>
          <label className={label} htmlFor="upload-topics">Topics (optional)</label>
          <input id="upload-topics" value={topics} maxLength={600} onChange={e => setTopics(e.target.value)} className={field} placeholder="Greedy algorithms; exchange argument" aria-describedby="upload-topics-hint" />
          <p id="upload-topics-hint" className="mt-1 text-xs text-soft">What would someone search to find it? Separate with ; and we’ll add any others we hear in the video.</p>
        </div>
        <details className="rounded-2xl bg-cream px-4 py-3 ring-2 ring-line">
          <summary className="cursor-pointer text-sm font-bold text-ink">Part of a series? (optional)</summary>
          <div className="mt-3 space-y-3">
            <div><label className={label} htmlFor="upload-series">Series name</label><input id="upload-series" value={series} maxLength={100} onChange={e => setSeries(e.target.value)} className={field} placeholder="Same as the title" /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><label className={label} htmlFor="upload-episode">Episode</label><input id="upload-episode" type="number" min={1} max={100} value={episode} onChange={e => setEpisode(Number(e.target.value))} className={field} /></div>
              <div><label className={label} htmlFor="upload-total">Out of</label><input id="upload-total" type="number" min={1} max={100} value={total} onChange={e => setTotal(Number(e.target.value))} className={field} /></div>
            </div>
            <div><label className={label} htmlFor="upload-hook">How does it start?</label><select id="upload-hook" value={hook} onChange={e => setHook(e.target.value as HookStyle)} className={field}>{HOOK_INFO.map(h => <option key={h.id} value={h.id}>{h.label}</option>)}</select></div>
          </div>
        </details>
      </div>
    </Card>
    {error && <p role="alert" className="rounded-2xl bg-rose-soft px-4 py-3 text-sm font-semibold text-rose">{error}</p>}
    {submitted && <p role="status" className="rounded-2xl bg-mint-soft px-4 py-3 text-sm font-semibold text-[#25936a]">Got it! It will show up in your drafts after a quick check.</p>}
    {uploading && <p role="status" className="text-center text-sm font-semibold text-soft">Uploading… keep this page open until it finishes.</p>}
    <button type="submit" disabled={uploading || !file} className={btn('primary', 'lg')}><Upload className="h-5 w-5" /> {uploading ? 'Uploading…' : 'Add to my drafts'}</button>
  </form>
}
