import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, ArrowLeft, CalendarDays, Check, CheckCircle2, Compass, GraduationCap, History, ListChecks, LogOut, Play, Plus, Send, Sparkles, Tag, Upload, Users } from 'lucide-react'
import type { CreatePrefill, Quiz, QuizDetail, ReelScore, Video } from '../types'
import { useStore } from '../store'
import { request } from '../lib/api'
import { normalizeCourseCode } from '../lib/engine'
import { isoDay, scoreLabel, shortDate, termOf, untilDate } from '../lib/study'
import { ReelCard, ReelGrid } from './ReelCard'
import { Card, CourseTag, EmptyState, PageTitle, SectionTitle, btn, field, label } from './ui'
import { CourseField } from './CoursePicker'

interface Props {
  quizId: string | null
  setQuizId: (id: string | null) => void
  onStudy: (quiz: Quiz) => void
  /** Scroll reels suggested for this quiz, adding the ones that are on it. */
  onScrollPicks: (quiz: Quiz) => void
  onCreate: (prefill: CreatePrefill) => void
  onOpenVideo: (id: string) => void
}

/** The Study tab: pick what you're studying for, then the quiz page. */
export function Study(props: Props) {
  return props.quizId
    ? <QuizPage key={props.quizId} {...props} quizId={props.quizId} />
    : <StudyHome {...props} />
}

function errorOf(err: unknown) { return err instanceof Error ? err.message : 'That did not work.' }

function StudyHome({ setQuizId, onStudy }: Props) {
  const { state } = useStore()
  const [mine, setMine] = useState<Quiz[] | null>(null)
  const [course, setCourse] = useState(state.myCourses[0] ?? '')
  const [name, setName] = useState('')
  const [date, setDate] = useState('')
  const [term, setTerm] = useState(termOf())
  const [known, setKnown] = useState<Quiz[]>([])
  const [suggestion, setSuggestion] = useState<{ message: string; quiz: Quiz } | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { request<Quiz[]>('/api/study/mine').then(setMine).catch(() => setMine([])) }, [])
  const code = normalizeCourseCode(course)
  useEffect(() => {
    if (!code || !/^\d{4}(W1|W2|S)$/.test(term)) { setKnown([]); return }
    request<Quiz[]>(`/api/study/quizzes?course=${encodeURIComponent(code)}&term=${term}`).then(setKnown).catch(() => setKnown([]))
  }, [code, term])

  const join = async (quiz: Quiz) => {
    setBusy(true); setError('')
    try {
      await request(`/api/study/quizzes/${quiz.id}/join`, { method: 'POST', body: JSON.stringify(date ? { date } : {}) })
      setQuizId(quiz.id)
    } catch (err) { setError(errorOf(err)) } finally { setBusy(false) }
  }
  const submit = async (force = false) => {
    if (!code) return setError('Pick the course, like CPSC 313.')
    if (!name.trim()) return setError('Name it, like Quiz 4 or Midterm 1.')
    if (!date) return setError('Pick the date.')
    setBusy(true); setError(''); setSuggestion(null)
    try {
      const quiz = await request<Quiz>('/api/study/quizzes', { method: 'POST', body: JSON.stringify({ courseCode: code, term, name, date, force }) })
      setQuizId(quiz.id)
    } catch (err) {
      const status = (err as { status?: number }).status
      if (status === 409) {
        // The server sends the quiz it thinks you meant.
        const match = (err as { body?: { suggestion?: Quiz } }).body?.suggestion
        if (match) setSuggestion({ message: (err as Error).message, quiz: match })
        else setError(errorOf(err))
      } else setError(errorOf(err))
    } finally { setBusy(false) }
  }

  return (
    <div className="paper h-full overflow-y-auto">
      <div className="mx-auto max-w-2xl px-4 pb-32 pt-5">
        <PageTitle title="Study for" subtitle="Pick a quiz or test, and see the reels classmates and past years used for it." />

        <Card className="mt-4">
          <SectionTitle icon={GraduationCap} tone="lilac">What are you studying for?</SectionTitle>
          <form className="space-y-3" onSubmit={e => { e.preventDefault(); void submit() }}>
            {/* The course picker has two boxes of its own, so it gets the full width; the short term box sits by the name. */}
            <div>
              <label className={label} htmlFor="study-course">Course</label>
              <CourseField id="study-course" value={course} onChange={setCourse} suggestions={state.myCourses} />
            </div>
            <div>
              <div className="grid grid-cols-[1fr_7rem] gap-2">
                <div>
                  <label className={label} htmlFor="study-name">Quiz or test</label>
                  <input id="study-name" value={name} onChange={e => setName(e.target.value)} placeholder="Quiz 4" className={field} autoComplete="off" />
                </div>
                <div>
                  <label className={label} htmlFor="study-term">Term</label>
                  <input id="study-term" value={term} onChange={e => setTerm(e.target.value.toUpperCase())} className={`${field} font-bold`} />
                </div>
              </div>
              {known.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2" aria-label="Quizzes people already study for">
                  {known.map(q => (
                    <button key={q.id} type="button" onClick={() => void join(q)} disabled={busy}
                      className="inline-flex items-center gap-1.5 rounded-full bg-lilac-soft px-3 py-1.5 text-sm font-bold text-lilac-deep transition active:scale-95">
                      {q.joined && <Check className="h-3.5 w-3.5" />} {q.name} · {shortDate(q.date)} · {q.members} studying
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div>
              <label className={label} htmlFor="study-date">Date</label>
              <input id="study-date" type="date" value={date} min={isoDay()} onChange={e => setDate(e.target.value)} className={field} />
            </div>
            {suggestion && (
              <div role="alert" className="rounded-2xl bg-butter-soft p-3">
                <p className="text-sm font-bold text-[#8a5d05]">{suggestion.message}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" className={btn('primary', 'sm')} onClick={() => void join(suggestion.quiz)}>Use {suggestion.quiz.name}</button>
                  <button type="button" className={btn('ghost', 'sm')} onClick={() => void submit(true)}>Create “{name.trim()}” anyway</button>
                </div>
              </div>
            )}
            {error && <p role="alert" className="rounded-2xl bg-rose-soft px-4 py-3 text-sm font-semibold text-rose">{error}</p>}
            <button type="submit" disabled={busy} className={btn('primary', 'lg')}><Sparkles className="h-5 w-5" /> Start studying</button>
          </form>
        </Card>

        <section className="mt-6">
          <SectionTitle icon={CalendarDays} tone="peach">Your upcoming quizzes</SectionTitle>
          {mine === null ? <p className="text-sm text-soft">Loading…</p> : mine.length === 0 ? (
            <Card><EmptyState title="Nothing coming up" mood="sleepy">Add a quiz above and its reels show up here and in the Upcoming feed.</EmptyState></Card>
          ) : (
            <div className="space-y-2">
              {mine.map(q => (
                <Card key={q.id} className="flex items-center gap-3">
                  <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setQuizId(q.id)}>
                    <p className="font-display text-lg font-semibold text-ink"><CourseTag code={q.courseCode} /> {q.name}</p>
                    <p className="text-sm text-soft">{shortDate(q.date)} · {untilDate(q.date)} · {q.members} studying</p>
                  </button>
                  <button type="button" className={btn('primary', 'sm')} onClick={() => onStudy(q)}><Play className="h-4 w-4 fill-current" /> Study</button>
                </Card>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}

function QuizPage({ quizId, setQuizId, onStudy, onScrollPicks, onCreate, onOpenVideo }: Props & { quizId: string }) {
  const { state } = useStore()
  const [detail, setDetail] = useState<QuizDetail | null>(null)
  const [error, setError] = useState('')
  const [topics, setTopics] = useState('')
  const [matching, setMatching] = useState(false)
  const load = useCallback(() => request<QuizDetail>(`/api/study/quizzes/${quizId}`).then(setDetail).catch(err => setError(errorOf(err))), [quizId])
  useEffect(() => { void load() }, [load])
  const videos = useMemo(() => new Map(state.videos.map(v => [v.id, v])), [state.videos])

  if (!detail) return (
    <div className="paper grid h-full place-items-center px-4">
      {error ? <Card><p className="text-sm font-semibold text-rose">{error}</p><button className={`${btn('ghost', 'sm')} mt-2`} onClick={() => setQuizId(null)}>Back</button></Card>
        : <p className="text-soft">Loading…</p>}
    </div>
  )
  const { quiz } = detail
  const act = async (path: string, method: string, body?: unknown) => {
    setError('')
    try { await request(path, { method, ...(body ? { body: JSON.stringify(body) } : {}) }); await load() } catch (err) { setError(errorOf(err)) }
  }
  const addTopics = async () => {
    const list = topics.split('\n').map(t => t.trim()).filter(Boolean).slice(0, 30)
    if (!list.length) return
    setMatching(true); setError('')
    try {
      setDetail(await request<QuizDetail>(`/api/study/quizzes/${quizId}/topics`, { method: 'POST', body: JSON.stringify({ topics: list }), signal: AbortSignal.timeout(90000) }))
      setTopics('')
    } catch (err) { setError(errorOf(err)) } finally { setMatching(false) }
  }
  const entitlement = state.user?.entitlement ?? (state.user?.canGenerate ? 'generate' : 'request')
  const prefill = (topic?: string): CreatePrefill => ({ course: quiz.courseCode, quiz: { id: quiz.id, label: quiz.label }, topic })
  const toggleTag = (reel: ReelScore) => act(`/api/study/quizzes/${quiz.id}/tags/${reel.videoId}`, reel.tagged ? 'DELETE' : 'PUT')

  return (
    <div className="paper h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl px-4 pb-32 pt-5">
        <button type="button" onClick={() => setQuizId(null)} className={`${btn('ghost', 'sm')} mb-3`}><ArrowLeft className="h-4 w-4" /> All quizzes</button>
        <PageTitle title={quiz.label} subtitle={<>{quiz.term} · {shortDate(quiz.date)} ({untilDate(quiz.date)}) · <Users className="inline h-4 w-4" /> {quiz.members} studying</>} />

        <div className="mt-4 flex flex-wrap gap-2">
          {quiz.joined
            ? <button type="button" className={btn('primary')} onClick={() => onStudy(quiz)}><Play className="h-4 w-4 fill-current" /> Study now</button>
            : <button type="button" className={btn('primary')} onClick={() => void act(`/api/study/quizzes/${quiz.id}/join`, 'POST', {})}><Plus className="h-4 w-4" /> I'm studying for this</button>}
          <button type="button" className={btn('soft')} onClick={() => onScrollPicks(quiz)}><Compass className="h-4 w-4" /> Scroll suggested reels</button>
          <button type="button" className={btn('soft')} onClick={() => onCreate(prefill())}><Upload className="h-4 w-4" /> Upload notes</button>
          {quiz.joined && <button type="button" className={btn('ghost')} onClick={() => void act(`/api/study/quizzes/${quiz.id}/membership`, 'DELETE')}><LogOut className="h-4 w-4" /> Leave</button>}
        </div>
        {quiz.joined && (
          <label className="mt-3 flex items-center gap-2 text-sm font-bold text-soft">
            Your date
            <input type="date" value={quiz.myDate ?? quiz.date} onChange={e => e.target.value && void act(`/api/study/quizzes/${quiz.id}/date`, 'PUT', { date: e.target.value })}
              className="rounded-xl bg-paper px-2 py-1 text-ink ring-2 ring-line" />
            {quiz.myDate && quiz.myDate !== quiz.date && <span className="font-semibold text-faint">Most people say {shortDate(quiz.date)}</span>}
          </label>
        )}
        {error && <p role="alert" className="mt-3 rounded-2xl bg-rose-soft px-4 py-3 text-sm font-semibold text-rose">{error}</p>}

        <Card className="mt-5">
          <SectionTitle icon={ListChecks} tone="mint">What's on it</SectionTitle>
          {detail.topics.length === 0 && <p className="mb-3 text-sm text-soft">No topics yet. Add what’s on it and we’ll find reels that cover each one.</p>}
          <ul className="space-y-2">
            {detail.topics.map(t => {
              const reels = t.reelIds.filter(id => videos.has(id))
              return (
                <li key={t.topic} className="flex flex-wrap items-center gap-2 rounded-2xl bg-cream px-3 py-2">
                  {reels.length ? <CheckCircle2 className="h-5 w-5 shrink-0 text-[#25936a]" /> : <AlertTriangle className="h-5 w-5 shrink-0 text-[#b37a0b]" />}
                  <span className="min-w-0 flex-1 font-bold text-ink">{t.topic}</span>
                  {reels.length ? (
                    <button type="button" className="text-sm font-bold text-[#25936a] underline-offset-2 hover:underline" onClick={() => onOpenVideo(reels[0])}>
                      ✓ {reels.length} reel{reels.length === 1 ? '' : 's'}
                    </button>
                  ) : (
                    <>
                      <span className="text-sm font-bold text-[#b37a0b]">⚠ none yet</span>
                      <GapAction entitlement={entitlement} onClick={() => onCreate(prefill(t.topic))} />
                    </>
                  )}
                </li>
              )
            })}
          </ul>
          <div className="mt-3">
            <label className={label} htmlFor="topics">Add topics, one per line</label>
            <textarea id="topics" rows={3} value={topics} onChange={e => setTopics(e.target.value)} placeholder={'Cache associativity\nPipeline hazards'}
              className={`${field} text-[15px]`} />
            <button type="button" disabled={matching || !topics.trim()} onClick={() => void addTopics()} className={`${btn('soft', 'sm')} mt-2`}>
              <Sparkles className="h-4 w-4" /> {matching ? 'Finding reels…' : 'Find reels for these'}
            </button>
          </div>
        </Card>

        <section className="mt-6">
          <SectionTitle icon={Tag} tone="lilac">Reels for this quiz</SectionTitle>
          <ScoredReels reels={detail.reels} quiz={quiz} videos={videos} onOpen={onOpenVideo} onToggle={toggleTag}
            empty="Nobody has added a reel yet. Scroll suggested reels to add the ones that are on it." />
        </section>

        {detail.pastTerms.length > 0 && (
          <section className="mt-8 rounded-[28px] bg-butter-soft/60 p-4 ring-1 ring-butter/30">
            <SectionTitle icon={History} tone="butter">From past terms</SectionTitle>
            {detail.pastTerms.map(p => (
              <div key={p.quiz.id} className="mt-3">
                <p className="mb-2 text-sm font-extrabold text-[#8a5d05]">
                  {p.quiz.term} · {p.quiz.name}{p.overlap > 0 ? ` · ${Math.round(p.overlap * 100)}% topic overlap` : ''}
                </p>
                <ScoredReels reels={p.reels} quiz={p.quiz} videos={videos} onOpen={onOpenVideo} empty="No reels were tagged for it." />
              </div>
            ))}
          </section>
        )}
      </div>
    </div>
  )
}

function GapAction({ entitlement, onClick }: { entitlement: string; onClick: () => void }) {
  if (entitlement === 'generate') return <button type="button" className={btn('primary', 'sm')} onClick={onClick}><Sparkles className="h-4 w-4" /> Generate one</button>
  if (entitlement === 'request') return <button type="button" className={btn('soft', 'sm')} onClick={onClick}><Send className="h-4 w-4" /> Request this reel</button>
  if (entitlement === 'upgrade') return <span className={btn('ghost', 'sm')}>Upgrade to generate</span>
  return null
}

function ScoredReels({ reels, quiz, videos, onOpen, onToggle, empty }: {
  reels: ReelScore[]; quiz: Quiz; videos: Map<string, Video>; onOpen: (id: string) => void; onToggle?: (reel: ReelScore) => void; empty: string
}) {
  const shown = reels.filter(r => videos.has(r.videoId))
  if (!shown.length) return <p className="text-sm text-soft">{empty}</p>
  return (
    <ReelGrid>
      {shown.map(r => (
        <ReelCard key={r.videoId} video={videos.get(r.videoId)!} onOpen={() => onOpen(r.videoId)} footer={
          <div className="flex flex-col gap-1 px-1">
            <span className="text-xs font-bold text-soft">{scoreLabel(r, quiz)}</span>
            {onToggle && (
              <button type="button" onClick={() => onToggle(r)} aria-pressed={r.tagged}
                className={`inline-flex items-center gap-1 self-start rounded-full px-2.5 py-1 text-xs font-extrabold transition ${r.tagged ? 'bg-lilac text-white' : 'bg-lilac-soft text-lilac-deep'}`}>
                {r.tagged ? <Check className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />} On this quiz
              </button>
            )}
          </div>
        } />
      ))}
    </ReelGrid>
  )
}
