import { useState } from 'react'
import { Check, Plus } from 'lucide-react'
import type { Voice } from '../types'
import { useStore } from '../store'
import { normalizeCourseCode } from '../lib/engine'
import { ReelCard, ReelGrid } from './ReelCard'
import { JobList } from './JobList'
import { VOICES } from './AddVideo'

export type ProfileTab = 'drafts' | 'published' | 'saved' | 'courses'
const TABS: { id: ProfileTab; label: string }[] = [
  { id: 'drafts', label: 'Drafts' },
  { id: 'published', label: 'Published' },
  { id: 'saved', label: 'Saved' },
  { id: 'courses', label: 'Courses' },
]

const Empty = ({ children }: { children: string }) => <p className="py-10 text-center text-sm text-slate-500">{children}</p>

export function Profile({ tab, setTab, onOpen }: { tab: ProfileTab; setTab: (t: ProfileTab) => void; onOpen: (id: string) => void }) {
  const { state, publish, deleteVideo, regenerate, toggleCourse, addCourse, setVoice } = useStore()
  const [newCourse, setNewCourse] = useState('')

  const drafts = state.videos.filter((v) => v.status === 'draft')
  const published = state.videos.filter((v) => v.status === 'published')
  const saved = published.filter((v) => state.saved.includes(v.id))
  const counts: Record<ProfileTab, number> = { drafts: drafts.length, published: published.length, saved: saved.length, courses: state.myCourses.length }

  const submitCourse = (e: React.FormEvent) => {
    e.preventDefault()
    const code = normalizeCourseCode(newCourse)
    if (!code) return
    addCourse(code)
    setNewCourse('')
  }

  return (
    <div className="mx-auto h-full max-w-3xl overflow-y-auto px-4 pb-6 pt-4">
      <h1 className="font-serif text-3xl text-white">Your library</h1>

      <div className="sticky top-0 z-10 -mx-4 mt-3 flex gap-1 overflow-x-auto bg-stage px-4 py-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`shrink-0 rounded-full px-3 py-1.5 text-sm ${tab === t.id ? 'bg-white text-black' : 'bg-white/5 text-slate-300'}`}
          >
            {t.label} <span className="opacity-60">{counts[t.id]}</span>
          </button>
        ))}
      </div>

      <div className="mt-3">
        {tab === 'drafts' && (
          <div className="space-y-4">
            <JobList />
            {drafts.length === 0 ? (
              <Empty>No drafts. Generate one from the Add Video tab.</Empty>
            ) : (
              <ReelGrid>
                {drafts.map((v) => (
                  <ReelCard
                    key={v.id}
                    video={v}
                    onOpen={() => onOpen(v.id)}
                    footer={
                      <div className="flex gap-1.5">
                        <button onClick={() => publish(v.id)} className="flex-1 rounded-full bg-accent py-1.5 text-xs font-medium text-black">
                          Publish
                        </button>
                        <button onClick={() => deleteVideo(v.id)} className="flex-1 rounded-full bg-white/10 py-1.5 text-xs text-white">
                          Delete
                        </button>
                        {v.origin !== 'upload' && <button onClick={() => void regenerate(v.id)} disabled={!state.generationEnabled} className="flex-1 rounded-full bg-white/10 py-1.5 text-xs text-white disabled:opacity-40">
                          Regenerate
                        </button>}
                      </div>
                    }
                  />
                ))}
              </ReelGrid>
            )}
          </div>
        )}

        {tab === 'published' && (
          <ReelGrid>
            {published.map((v) => (
              <ReelCard key={v.id} video={v} onOpen={() => onOpen(v.id)} />
            ))}
          </ReelGrid>
        )}

        {tab === 'saved' &&
          (saved.length === 0 ? (
            <Empty>Nothing saved yet. Tap the bookmark on a reel to keep it for review.</Empty>
          ) : (
            <ReelGrid>
              {saved.map((v) => (
                <ReelCard key={v.id} video={v} onOpen={() => onOpen(v.id)} />
              ))}
            </ReelGrid>
          ))}

        {tab === 'courses' && (
          <div className="space-y-6">
            <section>
              <h2 className="mb-2 text-xs uppercase tracking-widest text-slate-500">Courses you are taking</h2>
              <ul className="space-y-1.5">
                {state.courses.map((c) => {
                  const on = state.myCourses.includes(c.code)
                  return (
                    <li key={c.code}>
                      <button
                        onClick={() => toggleCourse(c.code)}
                        aria-pressed={on}
                        className="flex w-full items-center gap-3 rounded-lg bg-panel px-3 py-2.5 text-left ring-1 ring-line"
                      >
                        <span className={`grid h-5 w-5 place-items-center rounded ${on ? 'bg-accent text-black' : 'ring-1 ring-slate-600'}`}>
                          {on && <Check className="h-3.5 w-3.5" />}
                        </span>
                        <span className="w-20 shrink-0 font-mono text-sm text-white">{c.code}</span>
                        <span className="truncate text-sm text-slate-400">{c.title === c.code ? '' : c.title}</span>
                      </button>
                    </li>
                  )
                })}
              </ul>
              <form onSubmit={submitCourse} className="mt-2 flex gap-2">
                <input
                  value={newCourse}
                  onChange={(e) => setNewCourse(e.target.value)}
                  placeholder="Add a course — STAT 302"
                  className="w-full rounded-lg bg-white/5 px-3 py-2.5 font-mono text-base text-white outline-none ring-1 ring-line placeholder:text-slate-500 focus:ring-accent/60"
                />
                <button
                  type="submit"
                  disabled={!normalizeCourseCode(newCourse)}
                  className="grid w-12 shrink-0 place-items-center rounded-lg bg-accent text-black disabled:opacity-30"
                  aria-label="Add course"
                >
                  <Plus className="h-4 w-4" />
                </button>
              </form>
            </section>

            <section>
              <h2 className="mb-2 text-xs uppercase tracking-widest text-slate-500">Default voice</h2>
              <div className="flex gap-2">
                {VOICES.map((v) => (
                  <button
                    key={v.id}
                    onClick={() => setVoice(v.id as Voice)}
                    className={`flex-1 rounded-lg px-3 py-2.5 font-mono text-sm ${
                      state.voice === v.id ? 'bg-accent text-black' : 'bg-panel text-slate-300 ring-1 ring-line'
                    }`}
                  >
                    {v.label}
                  </button>
                ))}
              </div>
            </section>
          </div>
        )}
      </div>
    </div>
  )
}
