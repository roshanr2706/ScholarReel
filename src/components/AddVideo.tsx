import { useEffect, useRef, useState } from 'react'
import { Check, FileText, FileUp, Film, GraduationCap, Mic, NotebookPen, Scissors, Shuffle, Sparkles, X } from 'lucide-react'
import type { CreatePrefill, HookStyle, NotesPart, NotesPlan, Voice } from '../types'
import { request } from '../lib/api'
import { useStore } from '../store'
import { normalizeCourseCode } from '../lib/engine'
import { HOOK_INFO } from '../lib/labels'
import { NOTES_ACCEPT, NOTES_LIMIT, readNotesFile } from '../lib/notesFile'
import { JobList } from './JobList'
import { UploadVideo } from './UploadVideo'
import { VoicePicker } from './VoicePicker'
import { Card, PageTitle, SectionTitle, Segmented, TONES, btn, field, label } from './ui'
import { CourseField } from './CoursePicker'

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
  const [checking, setChecking] = useState(false)
  const [sent, setSent] = useState(0)
  // Notes too long for one reel: the suggested reels, and which of them to make.
  const [plan, setPlan] = useState<NotesPlan | null>(null)
  const [picked, setPicked] = useState<number[]>([])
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
      setPlan(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'That file could not be read.')
    } finally {
      setReading(false)
      if (picker.current) picker.current.value = ''
    }
  }

  const checkCourse = () => {
    const code = normalizeCourseCode(course)
    if (!code) { setError('Pick the course, like CPSC 221.'); return null }
    if (notes.trim().length < 40) { setError('Add a few more lines of notes so there is enough to explain.'); return null }
    return code
  }

  /** Starts one job (or request) per part, in order, and stops at the first that fails. */
  const send = async (code: string, parts: NotesPart[], named: boolean) => {
    setError('')
    setSent(0)
    setSubmitting(true)
    let made = 0
    for (const part of parts) {
      const ok = await (requestOnly ? createRequest : createJob)({
        courseCode: code,
        courseTitle: state.courses.find((c) => c.code === code)?.title ?? '',
        rawNotes: part.rawNotes,
        voice,
        hookStyle: hook === 'auto' ? undefined : hook,
        ...(named ? { title: part.title } : {}),
        // Metadata only: which quiz and topic this is for. It never reaches the narration.
        ...(prefill.quiz && code === prefill.course ? { studyFor: { quizId: prefill.quiz.id, ...(prefill.topic ? { topic: prefill.topic } : {}) } } : {}),
      })
      if (!ok) break
      made++
    }
    setSubmitting(false)
    if (made === parts.length) {
      setNotes('')
      setFileNote('')
      setPlan(null)
    } else if (made) {
      // Keep the reels that weren't started, so they can be tried again.
      const left = parts.slice(made)
      setPlan((p) => p && { ...p, reels: p.reels.filter((r) => left.includes(r)), left: Math.max(0, p.left - made) })
      setPicked([])
      setError(`Started ${made} of ${parts.length}. The rest are still below.`)
    }
    if (made) setSent(made)
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    const code = checkCourse()
    if (!code) return
    setError('')
    setSent(0)
    setChecking(true)
    let next: NotesPlan
    try {
      next = await request<NotesPlan>('/api/jobs/plan', { method: 'POST', body: JSON.stringify({ courseCode: code, rawNotes: notes }), signal: AbortSignal.timeout(90000) })
    } catch (err) {
      setChecking(false)
      return setError(err instanceof Error ? err.message : 'Your notes could not be checked.')
    }
    setChecking(false)
    if (next.reels.length <= 1) return send(code, [{ title: '', rawNotes: notes, words: 0 }], false)
    setPlan(next)
    setPicked(next.reels.map((_, i) => i).slice(0, next.left))
  }

  const makePicked = () => {
    const code = checkCourse()
    if (code && plan) void send(code, plan.reels.filter((_, i) => picked.includes(i)), true)
  }
  const makeOne = () => {
    const code = checkCourse()
    if (code) void send(code, [{ title: '', rawNotes: notes, words: 0 }], false)
  }
  const toggle = (i: number) => setPicked((p) => p.includes(i) ? p.filter((x) => x !== i) : [...p, i].sort((a, b) => a - b))
  const verb = requestOnly ? 'Request' : 'Make'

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
                <CourseField id="course" value={course} onChange={setCourse} suggestions={state.myCourses} />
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
                  onChange={(e) => { setNotes(e.target.value); setFileNote(''); setPlan(null) }}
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
                    <button type="button" onClick={() => { setNotes(''); setFileNote(''); setPlan(null) }} className={btn('ghost', 'sm')}>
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

            {plan && (
              <Card>
                <SectionTitle icon={Scissors} tone="mint">That’s a lot for one reel</SectionTitle>
                <p className="-mt-1 mb-3 text-sm text-soft">
                  A reel is 60–90 seconds on one idea. Your notes cover {plan.reels.length} ideas, so we suggest {plan.reels.length} reels. Pick the ones to {requestOnly ? 'request' : 'make'}.
                </p>
                {plan.left < plan.reels.length && (
                  <p className="mb-3 rounded-2xl bg-butter-soft px-4 py-3 text-sm font-semibold text-[#8a5d05]">{plan.left === 0
                    ? requestOnly ? 'You already have the most requests waiting. Try again once one is made.' : 'You can’t start more reels right now. Try again later.'
                    : `You can ${requestOnly ? 'send' : 'make'} ${plan.left} more ${requestOnly ? 'request' : 'reel'}${plan.left === 1 ? '' : 's'} right now, so pick up to ${plan.left}.`}</p>)}
                <ul className="space-y-2">
                  {plan.reels.map((reel, i) => {
                    const on = picked.includes(i), full = !on && picked.length >= plan.left
                    return (
                      <li key={i}>
                        <button type="button" role="checkbox" aria-checked={on} disabled={full} onClick={() => toggle(i)}
                          className={`flex w-full items-center gap-3 rounded-2xl px-4 py-3 text-left ring-2 transition disabled:opacity-50 ${on ? 'bg-mint-soft ring-mint' : 'bg-paper ring-line'}`}>
                          <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-full ring-2 ${on ? 'bg-mint text-white ring-mint' : 'ring-line'}`}>{on && <Check className="h-4 w-4" />}</span>
                          <span className="flex-1">
                            <span className="block font-bold">{reel.title}</span>
                            <span className="block text-xs font-semibold text-faint">{reel.words.toLocaleString()} words of your notes</span>
                          </span>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              </Card>
            )}

            {error && <p role="alert" className="rounded-2xl bg-rose-soft px-4 py-3 text-sm font-semibold text-rose">{error}</p>}
            {sent > 0 && <p role="status" className="rounded-2xl bg-mint-soft px-4 py-3 text-sm font-semibold text-[#25936a]">{requestOnly
              ? `${sent === 1 ? 'Request' : `${sent} requests`} sent! You can follow ${sent === 1 ? 'it' : 'them'} on your shelf.`
              : `On it! ${sent === 1 ? 'Your reel is' : `${sent} reels are`} being made. You can keep studying, and ${sent === 1 ? 'it lands' : 'they land'} in your drafts when ready.`}</p>}

            {plan ? (
              <div className="space-y-2">
                <button type="button" onClick={makePicked} disabled={submitting || picked.length === 0 || (!requestOnly && !state.generationEnabled)} className={btn('primary', 'lg')}>
                  <Sparkles className="h-5 w-5" /> {submitting ? 'Sending…' : `${verb} ${picked.length} reel${picked.length === 1 ? '' : 's'}`}
                </button>
                <button type="button" onClick={makeOne} disabled={submitting || plan.left === 0 || (!requestOnly && !state.generationEnabled)} className={btn('soft', 'lg')}>
                  {verb} one reel from all of it
                </button>
              </div>
            ) : (
              <button type="submit" disabled={submitting || reading || checking || (!requestOnly && !state.generationEnabled)} className={btn('primary', 'lg')}>
                <Sparkles className="h-5 w-5" /> {checking ? 'Checking your notes…' : submitting ? 'Sending…' : requestOnly ? 'Send request' : 'Make my reel'}
              </button>
            )}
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
