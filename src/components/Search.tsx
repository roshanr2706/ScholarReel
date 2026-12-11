import { useEffect, useMemo, useState } from 'react'
import { Globe, Play, Search as SearchIcon, Sparkles, X } from 'lucide-react'
import type { Video } from '../types'
import { useStore } from '../store'
import { request } from '../lib/api'
import { normalizeCourseCode, searchVideos } from '../lib/engine'
import { shortSchool } from '../lib/universities'
import { ReelCard, ReelGrid } from './ReelCard'
import { EmptyState, PageTitle, TONES, btn, courseTone } from './ui'

export function Search({ onOpen, onGenerate, onScrollCourse }: {
  onOpen: (id: string) => void; onGenerate: (courseCode: string) => void; onScrollCourse: (courseCode: string) => void
}) {
  const { state } = useStore()
  const [query, setQuery] = useState('')
  const [course, setCourse] = useState<string | null>(null)

  const published = state.videos.filter((v) => v.status === 'published')
  const count = (code: string) => published.filter((v) => v.courseCode === code).length
  const titles = useMemo(() => new Map(state.courses.map(c => [c.code, c.title])), [state.courses])
  const results = searchVideos(state.videos, query, course, titles)

  // Reels from other universities: matching the search, or, with none, sharing topics with this person's courses.
  const [elsewhere, setElsewhere] = useState<Video[]>([])
  const coursesKey = state.myCourses.join(',')
  useEffect(() => {
    let live = true
    const timer = window.setTimeout(() => {
      request<{ videos: Video[] }>(`/api/suggestions?q=${encodeURIComponent(query.trim())}`)
        .then(body => { if (live) setElsewhere(body.videos) }).catch(() => { if (live) setElsewhere([]) })
    }, query ? 300 : 0)
    return () => { live = false; clearTimeout(timer) }
  }, [query, coursesKey])

  // What to offer when nothing matches: the selected course, or a typed course code.
  const missingCourse = course ?? normalizeCourseCode(query)
  const emptyLabel = missingCourse ?? (query.trim() ? `“${query.trim()}”` : null)

  return (
    <div className="paper h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl px-4 pb-32 pt-5">
        <PageTitle title="Explore" subtitle="Find reels by course or topic." />

        <label className="mt-4 flex items-center gap-2.5 rounded-full bg-paper px-5 py-3 shadow-soft ring-2 ring-line focus-within:ring-lilac/60">
          <SearchIcon className="h-5 w-5 text-lilac" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Try cpsc213, cache or gradient"
            className="w-full bg-transparent text-base font-semibold text-ink outline-none placeholder:font-normal placeholder:text-faint"
            autoCapitalize="none"
            autoCorrect="off"
            aria-label="Search reels"
          />
          {query && <button onClick={() => setQuery('')} aria-label="Clear search" className="text-faint hover:text-ink"><X className="h-4 w-4" /></button>}
        </label>

        {state.courses.length > 0 && (
          <div className="no-scrollbar -mx-4 mt-3 flex gap-2 overflow-x-auto px-4 pb-1" aria-label="Filter by course">
            {state.courses.map((c) => {
              const active = course === c.code
              const t = TONES[courseTone(c.code)]
              return (
                <button
                  key={c.code}
                  onClick={() => setCourse(active ? null : c.code)}
                  aria-pressed={active}
                  className={`shrink-0 rounded-full px-3.5 py-2 text-sm font-extrabold ring-2 transition active:scale-95 ${active ? `${t.solid} text-white ring-transparent` : `${t.soft} ${t.text} ring-transparent`}`}
                >
                  {c.code} <span className="opacity-70">· {count(c.code)}</span>
                </button>
              )
            })}
          </div>
        )}

        {course && count(course) > 0 && (
          <button onClick={() => onScrollCourse(course)} className={`${btn('primary')} mt-4`}>
            <Play className="h-4 w-4 fill-current" /> Scroll all of {course}
          </button>
        )}

        <div className="mt-5">
          {results.length > 0 ? (
            <ReelGrid>
              {results.map((v) => <ReelCard key={v.id} video={v} onOpen={() => onOpen(v.id)} />)}
            </ReelGrid>
          ) : (
            <EmptyState
              mood="wow"
              title={`No reels for ${emptyLabel ?? 'this'} yet`}
              action={<button onClick={() => onGenerate(missingCourse ?? '')} className={btn('primary')}><Sparkles className="h-4 w-4" /> Make the first one</button>}
            >
              Add your notes and we’ll turn them into the first reel.
            </EmptyState>
          )}
        </div>

        {!course && elsewhere.length > 0 && (
          <section className="mt-8" aria-label="From other universities">
            <h2 className="flex items-center gap-2 font-display text-lg font-semibold text-ink"><Globe className="h-5 w-5 text-lilac" /> From other universities</h2>
            <p className="mb-3 mt-0.5 text-sm text-soft">{query.trim() ? 'Reels made elsewhere on the same topic.' : 'On the same topics as your courses.'} Open one and add it to your course to share it with your classmates here.</p>
            <ReelGrid>
              {elsewhere.map(v => <ReelCard key={v.id} video={v} onOpen={() => onOpen(v.id)}
                footer={<p className="px-1 text-xs font-bold text-soft">From {shortSchool(v.school ?? '')}</p>} />)}
            </ReelGrid>
          </section>
        )}
      </div>
    </div>
  )
}
