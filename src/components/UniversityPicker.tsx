import { useMemo, useState } from 'react'
import { Check, School } from 'lucide-react'
import { UBC, UNIVERSITIES, isUbc, normalizeUniversity } from '../lib/universities'
import { useStore } from '../store'
import { Buddy, btn, field } from './ui'

/**
 * Picks a university: type to search the list, tap one to choose it. A university that isn't listed can be typed
 * in full and used as is.
 */
export function UniversityPicker({ value, onChange }: { value: string; onChange: (university: string) => void }) {
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const found = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean)
    return UNIVERSITIES.filter(u => words.every(w => u.toLowerCase().includes(w))).slice(0, 8)
  }, [query])
  const typed = normalizeUniversity(query)
  const custom = typed && !UNIVERSITIES.some(u => u.toLowerCase() === typed.toLowerCase()) ? typed : null
  const choose = (name: string) => { onChange(name); setQuery(''); setOpen(false) }

  return (
    <div className="relative">
      <div className="relative">
        <School className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
        <input value={open ? query : value} onChange={e => { setQuery(e.target.value); setOpen(true) }}
          onFocus={() => { setQuery(''); setOpen(true) }} onBlur={() => setTimeout(() => setOpen(false), 150)}
          onKeyDown={e => {
            if (e.key === 'Enter') { e.preventDefault(); const pick = found[0] ?? custom; if (pick) choose(pick) }
            else if (e.key === 'Escape') setOpen(false)
          }}
          placeholder="Search universities" aria-label="University" autoComplete="off"
          role="combobox" aria-expanded={open} aria-controls="university-options" className={`${field} !pl-10 font-bold`} />
      </div>
      {open && (found.length > 0 || custom) && (
        <ul id="university-options" role="listbox" aria-label="Universities"
          className="absolute inset-x-0 top-full z-20 mt-1.5 max-h-72 overflow-y-auto rounded-2xl bg-paper p-1.5 shadow-soft ring-2 ring-line">
          {found.map(u => (
            <li key={u} role="option" aria-selected={u === value}>
              <button type="button" onMouseDown={e => e.preventDefault()} onClick={() => choose(u)}
                className={`flex w-full items-center gap-3 rounded-xl px-3 py-2 text-left text-[15px] ${u === value ? 'bg-lilac-soft font-bold text-lilac-deep' : 'text-ink hover:bg-cream'}`}>
                <span className="flex-1">{u}</span>
                {u === value && <Check className="h-4 w-4 shrink-0" strokeWidth={3} />}
              </button>
            </li>
          ))}
          {custom && (
            <li role="option" aria-selected={false}>
              <button type="button" onMouseDown={e => e.preventDefault()} onClick={() => choose(custom)}
                className="w-full rounded-xl px-3 py-2 text-left text-sm font-bold text-lilac-deep hover:bg-cream">
                Use “{custom}”
              </button>
            </li>
          )}
        </ul>
      )}
    </div>
  )
}

/**
 * Asked once of everyone who joined before universities could be picked: which one they're at. UBC is the default,
 * so staying is one tap; picking another one clears their courses, which were UBC's.
 */
export function UniversityPrompt() {
  const { state, setUniversity } = useStore()
  const [choice, setChoice] = useState(UBC)
  const [busy, setBusy] = useState(false)
  const save = async () => { setBusy(true); if (!await setUniversity(choice)) setBusy(false) }
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1a1730]/60 px-4 backdrop-blur-[2px]">
      <div role="dialog" aria-modal="true" aria-labelledby="university-prompt-title"
        className="w-full max-w-md rounded-[28px] bg-paper p-6 text-ink shadow-soft">
        <div className="flex flex-col items-center text-center">
          <Buddy size={56} mood="happy" className="mb-2" />
          <h2 id="university-prompt-title" className="font-display text-2xl font-semibold">Which university are you at?</h2>
          <p className="mt-1 text-[15px] text-soft">Your feed now shows reels from your university, and reels from others are suggested by topic.</p>
        </div>
        <div className="mt-5"><UniversityPicker value={choice} onChange={setChoice} /></div>
        {!isUbc(choice) && state.myCourses.length > 0 && (
          <p className="mt-2 text-sm text-soft">Your courses ({state.myCourses.join(', ')}) are UBC’s, so they’ll be cleared. Add your own in Settings.</p>
        )}
        <button type="button" disabled={busy} onClick={() => void save()} className={`${btn('primary', 'lg')} mt-5 w-full`}>
          {busy ? 'Saving…' : isUbc(choice) ? 'I’m at UBC' : `I’m at ${choice}`}
        </button>
      </div>
    </div>
  )
}
