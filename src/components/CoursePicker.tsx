import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { Plus } from 'lucide-react'
import type { Catalog, CatalogSubject } from '../types'
import { matchSubjects, useSchoolCatalog } from '../lib/catalog'
import { COURSE_NUMBER as NUMBER } from '../lib/engine'
import { btn, field } from './ui'

const SUBJECT = /^[A-Z]{2,5}$/

type Props = { catalog: Catalog; id?: string } & (
  /** Adds courses to a list: the boxes clear after each one. A new course at an open catalog may come with a title. */
  | { taken: string[]; onAdd: (code: string, title?: string) => void; value?: undefined; onChange?: undefined; suggestions?: undefined }
  /** Picks one course: value is its code ("CPSC 213") or '' while incomplete. Suggestions show as one-tap chips. */
  | { value: string; onChange: (code: string) => void; suggestions?: string[]; taken?: undefined; onAdd?: undefined })

/** The catalog's subject with this code; in an open catalog, a new subject when the code isn't there yet. */
const subjectFor = (catalog: Catalog, code: string): CatalogSubject | null =>
  catalog.subjects.find(s => s.code === code) ?? (catalog.open && SUBJECT.test(code) ? { code, title: '', courses: [] } : null)

const split = (catalog: Catalog, code: string) => {
  const [subjectCode, number = ''] = code.split(' ')
  return { subject: subjectCode ? subjectFor(catalog, subjectCode) : null, number }
}

/**
 * A course in two parts: the subject ("CPSC", or "computer" to search titles), then its number ("213"). At UBC both
 * come from its catalog; at another university (an open catalog) any subject and number can be typed.
 */
export function CoursePicker(props: Props) {
  const { catalog } = props
  const single = props.onChange !== undefined
  const taken = props.taken ?? []
  const [subjectText, setSubjectText] = useState(() => (single && props.value ? props.value.split(' ')[0] : ''))
  const [subject, setSubject] = useState<CatalogSubject | null>(() => (single && props.value ? split(catalog, props.value).subject : null))
  const [number, setNumber] = useState(() => (single && props.value ? split(catalog, props.value).number : ''))
  const composed = subject && NUMBER.test(number) ? `${subject.code} ${number.toUpperCase()}` : ''
  // One-course mode: report the course as it becomes complete (or '' when it stops being), and follow outside changes.
  const reported = useRef(single ? props.value ?? '' : '')
  useEffect(() => {
    if (!single || composed === reported.current) return
    reported.current = composed
    props.onChange?.(composed)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [composed, single])
  useEffect(() => {
    if (!single || props.value === reported.current) return
    reported.current = props.value ?? ''
    const parts = split(catalog, props.value ?? '')
    setSubject(parts.subject); setSubjectText(parts.subject?.code ?? ''); setNumber(parts.number)
  }, [catalog, single, props.value])
  const [open, setOpen] = useState<'subject' | 'number' | null>(null)
  const [active, setActive] = useState(0)
  const numberBox = useRef<HTMLInputElement>(null)

  const typedCode = subjectText.trim().toUpperCase()
  const subjects = useMemo(() => {
    if (subject) return []
    const found = matchSubjects(catalog, subjectText)
    // An open catalog offers the typed subject itself when nobody at the university has added it yet.
    const fresh = catalog.open && SUBJECT.test(typedCode) && !catalog.subjects.some(s => s.code === typedCode)
    return fresh ? [...found, { code: typedCode, title: '', courses: [] }] : found
  }, [catalog, subject, subjectText, typedCode])
  const courses = useMemo(() => subject
    ? subject.courses.filter(([n]) => n.startsWith(number.toUpperCase()) && n !== (single ? number.toUpperCase() : '') && !taken.includes(`${subject.code} ${n}`)).slice(0, 8)
    : [], [subject, number, taken, single])

  const pickSubject = (found: CatalogSubject, digits = '') => {
    picked.current = true
    setSubject(found); setSubjectText(found.code); setNumber(digits); setOpen('number'); setActive(0)
  }
  // Once a subject is picked the number box is enabled: move there (after the render that enables it).
  const picked = useRef(false)
  useEffect(() => { if (subject && picked.current) numberBox.current?.focus(); picked.current = false }, [subject])
  const [newTitle, setNewTitle] = useState('')
  const add = (n: string) => {
    if (!subject || !NUMBER.test(n)) return
    const code = `${subject.code} ${n.toUpperCase()}`
    if (single) { setNumber(n.toUpperCase()); setOpen(null); return }
    const known = subject.courses.some(([m]) => m === n.toUpperCase())
    if (!taken.includes(code)) props.onAdd?.(code, !known && newTitle.trim() ? newTitle.trim() : undefined)
    setNumber(''); setNewTitle(''); setActive(0)
    numberBox.current?.focus()
  }
  const typedSubject = (text: string) => {
    // A whole code typed in one go ("cpsc213", "CPSC 213") splits into its two parts.
    const whole = /^\s*([A-Za-z]{2,5})[\s-]*(\d[0-9A-Za-z]{0,6})\s*$/.exec(text)
    const found = whole && subjectFor(catalog, whole[1].toUpperCase())
    if (found) { pickSubject(found, whole![2]); return }
    setSubjectText(text); setSubject(null); setOpen('subject'); setActive(0)
  }
  const keys = (e: KeyboardEvent, list: unknown[], choose: (i: number) => void, fallback?: () => void) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive(i => Math.min(i + 1, list.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(i => Math.max(i - 1, 0)) }
    else if (e.key === 'Enter') { e.preventDefault(); if (list.length) choose(active); else fallback?.() }
    else if (e.key === 'Escape') setOpen(null)
  }
  const exactNumber = subject && NUMBER.test(number) && !subject.courses.some(([n]) => n === number.toUpperCase())
  const chosenTitle = single && composed ? subject?.courses.find(([n]) => n === number.toUpperCase())?.[1] : undefined
  const suggestions = (props.suggestions ?? []).filter(code => code !== composed).slice(0, 6)

  return (
    <div className="relative">
      <div className="flex gap-2">
        <div className="relative w-[42%]">
          <input id={props.id} value={subjectText} onChange={e => typedSubject(e.target.value)} onFocus={() => !subject && setOpen('subject')}
            onBlur={() => setTimeout(() => setOpen(o => (o === 'subject' ? null : o)), 120)}
            onKeyDown={e => keys(e, subjects, i => pickSubject(subjects[i]), () => {
              const exact = subjectFor(catalog, typedCode)
              if (exact) pickSubject(exact)
            })}
            placeholder="Subject" aria-label="Subject, like CPSC" autoCapitalize="characters" autoComplete="off"
            role="combobox" aria-expanded={open === 'subject' && subjects.length > 0} aria-controls="subject-options"
            className={`${field} font-bold uppercase tracking-wide placeholder:normal-case placeholder:tracking-normal`} />
        </div>
        <div className="relative flex-1">
          <input ref={numberBox} value={number} disabled={!subject} inputMode={catalog.open ? 'text' : 'numeric'} maxLength={7}
            onChange={e => { setNumber(e.target.value.replace(/[^0-9A-Za-z]/g, '')); setOpen('number'); setActive(0) }}
            onFocus={() => setOpen('number')} onBlur={() => setTimeout(() => setOpen(o => (o === 'number' ? null : o)), 120)}
            onKeyDown={e => keys(e, courses, i => add(courses[i][0]), () => add(number))}
            placeholder="Number" aria-label="Course number, like 213" autoComplete="off"
            role="combobox" aria-expanded={open === 'number' && courses.length > 0} aria-controls="course-options"
            className={`${field} font-bold disabled:opacity-50`} />
        </div>
        {!single && (
          <button type="button" onClick={() => add(number)} disabled={!subject || !NUMBER.test(number)}
            className={`${btn('primary')} !px-4`} aria-label="Add course"><Plus className="h-5 w-5" /></button>
        )}
      </div>
      {single && (chosenTitle || exactNumber) && <p className="mt-1.5 truncate px-1 text-sm text-soft">{chosenTitle || (catalog.open ? 'A new course at your university' : 'Not in UBC’s course list')}</p>}
      {!single && catalog.open && exactNumber && (
        <input value={newTitle} onChange={e => setNewTitle(e.target.value)} maxLength={160} aria-label="Course name (optional)"
          onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); add(number) } }}
          placeholder={`Name of ${subject.code} ${number.toUpperCase()} (optional), like Data Structures`} className={`${field} mt-2`} />
      )}
      {suggestions.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {suggestions.map(code => (
            <button key={code} type="button" onClick={() => props.onChange?.(code)}
              className="rounded-full bg-cream px-3 py-1 text-xs font-extrabold text-soft ring-1 ring-line hover:text-ink">{code}</button>
          ))}
        </div>
      )}

      {open === 'subject' && subjects.length > 0 && (
        <ul id="subject-options" role="listbox" className="absolute inset-x-0 top-full z-20 mt-1.5 max-h-72 overflow-y-auto rounded-2xl bg-paper p-1.5 shadow-soft ring-2 ring-line">
          {subjects.map((s, i) => (
            <li key={s.code} role="option" aria-selected={i === active}>
              <button type="button" onMouseDown={e => e.preventDefault()} onClick={() => pickSubject(s)}
                className={`flex w-full items-baseline gap-2.5 rounded-xl px-3 py-2 text-left ${i === active ? 'bg-lilac-soft' : 'hover:bg-cream'}`}>
                <span className="w-12 shrink-0 whitespace-nowrap font-extrabold text-ink">{s.code}</span>
                <span className="truncate text-sm text-soft">{s.title || (s.courses.length ? s.courses.map(([n]) => `${s.code} ${n}`).slice(0, 3).join(', ') : `Use ${s.code}`)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {open === 'number' && subject && (courses.length > 0 || exactNumber) && (
        <ul id="course-options" role="listbox" className="absolute inset-x-0 top-full z-20 mt-1.5 max-h-72 overflow-y-auto rounded-2xl bg-paper p-1.5 shadow-soft ring-2 ring-line">
          {courses.map(([n, title], i) => (
            <li key={n} role="option" aria-selected={i === active}>
              <button type="button" onMouseDown={e => e.preventDefault()} onClick={() => add(n)}
                className={`flex w-full items-baseline gap-2.5 rounded-xl px-3 py-2 text-left ${i === active ? 'bg-lilac-soft' : 'hover:bg-cream'}`}>
                <span className="shrink-0 whitespace-nowrap font-extrabold text-ink">{subject.code} {n}</span>
                <span className="truncate text-sm text-soft">{title}</span>
              </button>
            </li>
          ))}
          {exactNumber && courses.length === 0 && (
            <li><button type="button" onMouseDown={e => e.preventDefault()} onClick={() => add(number)}
              className="w-full rounded-xl px-3 py-2 text-left text-sm font-bold text-lilac-deep hover:bg-cream">
              Add {subject.code} {number.toUpperCase()} {catalog.open ? '(new course)' : '(not in UBC’s list)'}
            </button></li>
          )}
        </ul>
      )}
    </div>
  )
}

/** One course for a form, from this person's university's courses, with their own courses as quick picks. */
export function CourseField({ id, value, onChange, suggestions }: { id?: string; value: string; onChange: (code: string) => void; suggestions?: string[] }) {
  const catalog = useSchoolCatalog()
  if (!catalog) return <input id={id} disabled placeholder="Loading courses…" className={`${field} disabled:opacity-60`} />
  return <CoursePicker catalog={catalog} id={id} value={value} onChange={onChange} suggestions={suggestions} />
}
