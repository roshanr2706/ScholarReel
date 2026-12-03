import { useEffect, useRef, useState } from 'react'
import { FileText, FileUp, Film, GraduationCap, Mic, NotebookPen, Shuffle, Sparkles, X } from 'lucide-react'
import type { CreatePrefill, HookStyle, Voice } from '../types'
import { useStore } from '../store'
import { normalizeCourseCode } from '../lib/engine'
import { HOOK_INFO } from '../lib/labels'
import { NOTES_ACCEPT, NOTES_LIMIT, readNotesFile } from '../lib/notesFile'
import { JobList } from './JobList'
import { UploadVideo } from './UploadVideo'
import { VoicePicker } from './VoicePicker'
import { Card, PageTitle, SectionTitle, Segmented, TONES, btn, field, label } from './ui'

export function AddVideo({ prefill, onClearQuiz, onViewDrafts }: { prefill: CreatePrefill; onClearQuiz: () => void; onViewDrafts: () => void }) {
  const { state, createJob, createRequest } = useStore()
  const prefillCourse = prefill.course
  const [course, setCourse] = useState(prefillCourse)
  const [notes, setNotes] = useState('')
  const [fileNote, setFileNote] = useState('')
  const [reading, setReading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [voice, setVoice] = useState<Voice>(state.voice)
  const [hook, setHook] = useState<HookStyle | 'auto'>('auto')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [sent, setSent] = useState(false)
  const [mode, setMode] = useState<'notes' | 'upload'>('notes')
  const picker = useRef<HTMLInputElement>(null)

  useEffect(() => setCourse(prefillCourse), [prefillCourse])
  useEffect(() => setVoice(state.voice), [state.voice])

  const drafts = state.videos.filter((v) => v.status === 'draft').length
  // People without the generation switch send a request to the admin instead.
  const requestOnly = !state.user?.canGenerate
  const limit = state.user?.dailyLimit
  const usedUp = requestOnly && !!limit && limit.usedToday >= limit.perDay

  const onFile = async (file: File | undefined) => {
    if (!file) return
    setError('')
    setFileNote('')
    setReading(true)
    try {
      const result = await readNotesFile(file)
      setNotes(result.text)
      setFileNote(result.note)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'That file could not be read.')
    } finally {
      setReading(false)
      if (picker.current) picker.current.value = ''
    }
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    const code = normalizeCourseCode(course)
    if (!code) return setError('Add a course code, like CPSC 221.')
    if (notes.trim().length < 40) return setError('Add a few more lines of notes so there is enough to explain.')
    setError('')
    setSent(false)
    setSubmitting(true)
    const created = await (requestOnly ? createRequest : createJob)({
      courseCode: code,
      courseTitle: state.courses.find((c) => c.code === code)?.title ?? '',
      rawNotes: notes,
      voice,
      hookStyle: hook === 'auto' ? undefined : hook,
      // Metadata only: which quiz and topic this is for. It never reaches the narration.
      ...(prefill.quiz && code === prefill.course ? { studyFor: { quizId: prefill.quiz.id, ...(prefill.topic ? { topic: prefill.topic } : {}) } } : {}),
    })
    setSubmitting(false)
    if (created) {
      setNotes('')
      setFileNote('')
      setSent(true)
    }
  }

  return (
    <div className="paper h-full overflow-y-auto">
      <div className="mx-auto max-w-2xl px-4 pb-32 pt-5">
        {usedUp && <p role="status" className="mb-3 rounded-2xl bg-butter-soft px-4 py-3 text-sm font-semibold text-[#8a5d05]">
          You’ve made today’s {limit!.perDay} reel{limit!.perDay === 1 ? '' : 's'}. You can still send a request, or make more tomorrow.</p>}
        <PageTitle title={requestOnly ? 'Request a reel' : 'Make a reel'}
          subtitle={requestOnly ? 'Send your notes to the admin, and they’ll make the reel for you.' : 'Turn your notes into a short, narrated explainer video.'} />

        {!requestOnly && <div className="mt-4">
          <Segmented label="How to add a video" value={mode} onChange={setMode} options={[
            { id: 'notes', label: <span className="inline-flex items-center gap-1.5"><Sparkles className="h-4 w-4" /> From my notes</span> },
            { id: 'upload', label: <span className="inline-flex items-center gap-1.5"><Film className="h-4 w-4" /> Upload a video</span> },
          ]} />
        </div>}

        {mode === 'notes' && (
          <form onSubmit={(e) => void submit(e)} className="mt-4 space-y-4">
            {!requestOnly && !state.generationEnabled && (
              <p className="rounded-2xl bg-butter-soft px-4 py-3 text-sm font-semibold text-[#8a5d05]">
                {state.generationReason || 'Connecting to the video maker…'} You can still upload a finished video.
              </p>
            )}

            {prefill.quiz && (
              <div className="flex items-center gap-2 rounded-2xl bg-lilac-soft px-4 py-3 text-sm font-bold text-lilac-deep">
                <GraduationCap className="h-5 w-5 shrink-0" />
                <span className="flex-1">For {prefill.quiz.label}{prefill.topic ? ` · ${prefill.topic}` : ''}. Classmates studying for it will see this reel.</span>
                <button type="button" onClick={onClearQuiz} aria-label="Not for this quiz" className="text-lilac-deep/70 hover:text-lilac-deep"><X className="h-4 w-4" /></button>
              </div>
            )}

            <Card>
              <SectionTitle icon={NotebookPen} tone="lilac">Your notes</SectionTitle>
              <div className="mb-3">
                <label className={label} htmlFor="course">Course</label>
                <input id="course" list="course-list" value={course} onChange={(e) => setCourse(e.target.value)} placeholder="CPSC 221"
                  className={`${field} font-bold uppercase tracking-wide`} autoCapitalize="characters" />
                <datalist id="course-list">
                  {state.courses.map((c) => <option key={c.code} value={c.code}>{c.title}</option>)}
                </datalist>
              </div>

              <div
                onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
                onDragLeave={() => setDragging(false)}
                onDrop={(e) => { e.preventDefault(); setDragging(false); void onFile(e.dataTransfer.files?.[0]) }}
                className={`rounded-2xl transition ${dragging ? 'ring-4 ring-lilac/40' : ''}`}
              >
                <label className={label} htmlFor="notes">Paste notes, or add a file</label>
                <textarea
                  id="notes"
                  value={notes}
                  onChange={(e) => { setNotes(e.target.value); setFileNote('') }}
                  rows={8}
                  maxLength={NOTES_LIMIT}
                  placeholder={'Dynamic arrays\nAppending is usually quick. When the array is full, it doubles in size and copies everything over…'}
                  className={`${field} resize-y text-[15px] leading-relaxed`}
                />
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <button type="button" onClick={() => picker.current?.click()} disabled={reading} className={btn('soft', 'sm')}>
                    <FileUp className="h-4 w-4" /> {reading ? 'Reading file…' : 'Add PDF, .md or .txt'}
                  </button>
                  <input ref={picker} type="file" accept={NOTES_ACCEPT} className="hidden" onChange={(e) => void onFile(e.target.files?.[0])} />
                  {notes && (
                    <button type="button" onClick={() => { setNotes(''); setFileNote('') }} className={btn('ghost', 'sm')}>
                      <X className="h-4 w-4" /> Clear
                    </button>
                  )}
                  <span className="ml-auto text-xs font-semibold text-faint">{notes.length.toLocaleString()} / {NOTES_LIMIT.toLocaleString()}</span>
                </div>
                {fileNote && <p className="mt-2 flex items-center gap-1.5 text-sm font-semibold text-[#25936a]"><FileText className="h-4 w-4" /> {fileNote}</p>}
              </div>
            </Card>

            <Card>
              <SectionTitle icon={Mic} tone="peach">Who narrates?</SectionTitle>
              <p className="-mt-1 mb-3 text-sm text-soft">Tap play to hear each voice.</p>
              <VoicePicker name="job-voice" value={voice} onChange={setVoice} />
            </Card>

            <Card>
              <SectionTitle icon={Sparkles} tone="butter">How should it start?</SectionTitle>
              <div role="radiogroup" aria-label="Opening hook" className="flex flex-wrap gap-2">
                <HookChip selected={hook === 'auto'} onClick={() => setHook('auto')} icon={Shuffle} tone="lilac" label="Surprise me" />
                {HOOK_INFO.map(h => (
                  <HookChip key={h.id} selected={hook === h.id} onClick={() => setHook(h.id)} icon={h.icon} tone={h.tone} label={h.label} />
                ))}
              </div>
              <p className="mt-2 text-sm text-soft">
                {hook === 'auto' ? 'We’ll pick a different opener than your last reel.' : HOOK_INFO.find(h => h.id === hook)?.blurb}
              </p>
            </Card>

            {error && <p role="alert" className="rounded-2xl bg-rose-soft px-4 py-3 text-sm font-semibold text-rose">{error}</p>}
            {sent && <p role="status" className="rounded-2xl bg-mint-soft px-4 py-3 text-sm font-semibold text-[#25936a]">{requestOnly
              ? 'Request sent! You can follow it on your shelf.'
              : 'On it! Your reel is being made. You can keep studying, and it lands in your drafts when it’s ready.'}</p>}

            <button type="submit" disabled={submitting || reading || (!requestOnly && !state.generationEnabled)} className={btn('primary', 'lg')}>
              <Sparkles className="h-5 w-5" /> {submitting ? 'Sending…' : requestOnly ? 'Send request' : 'Make my reel'}
            </button>
            <p className="text-center text-xs font-semibold text-faint">{requestOnly
              ? 'The admin reviews requests. Your draft will appear on your shelf.'
              : 'Takes a few minutes. You’ll check it before anyone sees it.'}</p>
            <p className="text-center text-xs text-faint">Reels are written by AI from your notes and checked automatically, but they can still get things wrong. Watch yours before you share it.</p>
          </form>
        )}
        {mode === 'upload' && !requestOnly && <UploadVideo prefillCourse={prefillCourse} />}

        <div className="mt-6 space-y-3">
          <JobList />
          {drafts > 0 && (
            <button onClick={onViewDrafts} className={btn('soft', 'lg')}>
              {drafts} draft{drafts === 1 ? '' : 's'} ready to review →
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

function HookChip({ selected, onClick, icon: Icon, tone, label: text }: {
  selected: boolean; onClick: () => void; icon: typeof Shuffle; tone: keyof typeof TONES; label: string
}) {
  const t = TONES[tone]
  return (
    <button type="button" role="radio" aria-checked={selected} onClick={onClick}
      className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-sm font-bold ring-2 transition active:scale-95 ${selected ? `${t.soft} ${t.text} ${t.ring}` : 'bg-paper text-soft ring-line'}`}>
      <Icon className="h-4 w-4" /> {text}
    </button>
  )
}
