import { useState } from 'react'
import { Search as SearchIcon, Upload } from 'lucide-react'
import { useStore } from '../store'
import { normalizeCourseCode, searchVideos } from '../lib/engine'
import { ReelCard, ReelGrid } from './ReelCard'

export function Search({ onOpen, onGenerate }: { onOpen: (id: string) => void; onGenerate: (courseCode: string) => void }) {
  const { state } = useStore()
  const [query, setQuery] = useState('')
  const [course, setCourse] = useState<string | null>(null)

  const published = state.videos.filter((v) => v.status === 'published')
  const count = (code: string) => published.filter((v) => v.courseCode === code).length
  const results = searchVideos(state.videos, query, course)

  // What to offer when nothing matches: the selected pill, or a typed course code.
  const missingCourse = course ?? normalizeCourseCode(query)
  const emptyLabel = missingCourse ?? (query.trim() ? `“${query.trim()}”` : null)

  return (
    <div className="mx-auto h-full max-w-3xl overflow-y-auto px-4 pb-6 pt-4">
      <label className="flex items-center gap-2 rounded-full bg-white/5 px-4 py-2.5 ring-1 ring-line focus-within:ring-accent/60">
        <SearchIcon className="h-4 w-4 text-slate-400" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Course code or topic — cpsc213, cache, gradient"
          className="w-full bg-transparent text-base text-white outline-none placeholder:text-slate-500"
          autoCapitalize="none"
          autoCorrect="off"
        />
      </label>

      <div className="-mx-4 mt-3 flex gap-2 overflow-x-auto px-4 pb-1">
        {state.courses.map((c) => {
          const active = course === c.code
          return (
            <button
              key={c.code}
              onClick={() => setCourse(active ? null : c.code)}
              className={`shrink-0 rounded-full px-3 py-1.5 font-mono text-xs ${
                active ? 'bg-accent text-black' : 'bg-white/5 text-slate-300 ring-1 ring-line'
              }`}
            >
              {c.code} ({count(c.code)})
            </button>
          )
        })}
      </div>

      <div className="mt-4">
        {results.length > 0 ? (
          <ReelGrid>
            {results.map((v) => (
              <ReelCard key={v.id} video={v} onOpen={() => onOpen(v.id)} />
            ))}
          </ReelGrid>
        ) : (
          <div className="rounded-xl bg-panel p-6 text-center ring-1 ring-line">
            <p className="font-serif text-2xl text-white">No explainer reels for {emptyLabel ?? 'this'} yet</p>
            <p className="mt-2 text-sm text-slate-400">Turn your notes into the first series.</p>
            <button
              onClick={() => onGenerate(missingCourse ?? '')}
              className="mt-4 inline-flex items-center gap-2 rounded-full bg-accent px-4 py-2 text-sm font-medium text-black"
            >
              <Upload className="h-4 w-4" /> Upload notes &amp; generate video
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
