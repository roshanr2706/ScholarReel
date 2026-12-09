import { useMemo, useState } from 'react'
import { ArrowLeft, Check, Search, X } from 'lucide-react'
import type { Catalog, Course } from '../types'
import { matchMajors, useCatalog, useSchoolCatalog } from '../lib/catalog'
import { isUbc } from '../lib/universities'
import { useStore } from '../store'
import { CoursePicker } from './CoursePicker'
import { UniversityPicker } from './UniversityPicker'
import { Buddy, Card, TONES, btn, courseTone, field } from './ui'

/** Step label shared with the invite page, which is step 1 (username and password). */
export const StepLabel = ({ step, of = 3 }: { step: number; of?: number }) => (
  <p className="mb-1 text-center text-xs font-extrabold uppercase tracking-[0.14em] text-lilac-deep">Step {step} of {of}</p>
)

/**
 * Shown once, right after joining: pick a university and courses, then a major, so For You fits from the first reel.
 * Majors are UBC's, so someone at another university finishes after their courses.
 */
export function Onboarding() {
  const { addCourse, toggleCourse, finishOnboarding, setUniversity, state } = useStore()
  const ubc = isUbc(state.university)
  const ubcCatalog = useCatalog()
  const catalog = useSchoolCatalog()
  const [step, setStep] = useState<'courses' | 'major'>('courses')
  // Each course is saved as it's added, so a reload mid-way keeps them.
  const courses = state.myCourses
  const [major, setMajor] = useState(state.major)
  const [busy, setBusy] = useState(false)
  const finish = async (chosen: string) => {
    setBusy(true)
    if (!await finishOnboarding(courses, chosen)) setBusy(false)
  }

  return (
    <div className="paper flex min-h-dvh justify-center overflow-y-auto px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-5 flex flex-col items-center text-center">
          <Buddy size={64} mood={step === 'courses' ? 'happy' : 'wow'} className="bob mb-3" />
          <StepLabel step={step === 'courses' ? 2 : 3} of={ubc ? 3 : 2} />
          <h1 className="font-display text-[28px] font-semibold leading-tight text-ink">
            {step === 'courses' ? 'What are you taking?' : 'What’s your major?'}
          </h1>
          <p className="mt-1 text-[15px] text-soft">
            {step === 'courses' ? 'Your courses go first in your feed. Add as many as you like.' : 'Reels from your major’s subjects come next.'}
          </p>
        </div>
        {!catalog ? <p className="text-center text-soft">Loading courses…</p> : step === 'courses' || !ubc ? (
          <Card className="p-5">
            <p className="mb-1.5 text-sm font-bold text-ink">Your university</p>
            <UniversityPicker value={state.university} onChange={u => void setUniversity(u)} />
            <p className="mb-1.5 mt-4 text-sm font-bold text-ink">Your courses</p>
            <CoursePicker key={state.university} catalog={catalog} taken={courses} onAdd={(code, title) => void addCourse(code, title)} />
            <p className="mt-2 text-xs text-soft">{ubc
              ? 'Type a subject like CPSC or a word like “computer”, then the course number.'
              : 'Type the subject, like CMPT, then the number. Courses your classmates added show up as you type.'}</p>
            <CourseChips courses={courses} known={state.courses} onRemove={code => void toggleCourse(code)} />
            <button type="button" disabled={busy} onClick={() => ubc ? setStep('major') : void finish('')} className={`${btn('primary', 'lg')} mt-5 w-full`}>
              {!ubc ? (busy ? 'Saving…' : 'Start watching') : courses.length ? 'Next' : 'Skip for now'}
            </button>
          </Card>
        ) : !ubcCatalog ? <p className="text-center text-soft">Loading majors…</p> : (
          <Card className="p-5">
            <MajorPicker catalog={ubcCatalog} value={major} onChange={setMajor} />
            <button type="button" disabled={busy} onClick={() => void finish(major)} className={`${btn('primary', 'lg')} mt-5 w-full`}>
              {busy ? 'Saving…' : major ? 'Start watching' : 'Not sure yet, start watching'}
            </button>
            <button type="button" onClick={() => setStep('courses')} className={`${btn('ghost')} mt-2 w-full`}>
              <ArrowLeft className="h-4 w-4" /> Back to courses
            </button>
          </Card>
        )}
      </div>
    </div>
  )
}

function CourseChips({ courses, known, onRemove }: { courses: string[]; known: Course[]; onRemove: (code: string) => void }) {
  const titles = useMemo(() => new Map(known.filter(c => c.title !== c.code).map(c => [c.code, c.title])), [known])
  if (!courses.length) return null
  return (
    <ul className="mt-4 space-y-2">
      {courses.map(code => {
        const t = TONES[courseTone(code)]
        return (
          <li key={code} className={`flex items-center gap-3 rounded-2xl px-3.5 py-2.5 ${t.soft}`}>
            <span className={`shrink-0 font-extrabold ${t.text}`}>{code}</span>
            <span className="min-w-0 flex-1 truncate text-sm text-soft">{titles.get(code) ?? ''}</span>
            <button type="button" onClick={() => onRemove(code)} aria-label={`Remove ${code}`} className="text-faint hover:text-ink">
              <X className="h-4 w-4" />
            </button>
          </li>
        )
      })}
    </ul>
  )
}

/** A searchable list of UBC majors; the chosen one shows ticked. Empty value means none picked. */
export function MajorPicker({ catalog, value, onChange }: { catalog: Catalog; value: string; onChange: (major: string) => void }) {
  const [query, setQuery] = useState('')
  const found = useMemo(() => matchMajors(catalog, query), [catalog, query])
  return (
    <div>
      <div className="relative">
        <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
        <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search majors, like computer or biology"
          aria-label="Search majors" className={`${field} !pl-10`} />
      </div>
      <ul role="listbox" aria-label="UBC majors" className="mt-2 max-h-72 overflow-y-auto rounded-2xl ring-2 ring-line">
        {found.map(m => {
          const on = m.name === value
          return (
            <li key={m.name} role="option" aria-selected={on}>
              <button type="button" onClick={() => onChange(on ? '' : m.name)}
                className={`flex w-full items-center gap-3 px-4 py-2.5 text-left text-[15px] ${on ? 'bg-lilac-soft font-bold text-lilac-deep' : 'text-ink hover:bg-cream'}`}>
                <span className="flex-1">{m.name}</span>
                {on && <Check className="h-4 w-4 shrink-0" strokeWidth={3} />}
              </button>
            </li>
          )
        })}
        {!found.length && <li className="px-4 py-3 text-sm text-soft">No major matches “{query}”.</li>}
      </ul>
    </div>
  )
}
