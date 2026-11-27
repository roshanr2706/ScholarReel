import { useState } from 'react'
import { Compass, Library, Play, Plus, WifiOff, X } from 'lucide-react'
import type { FeedScope } from './types'
import { useStore } from './store'
import { useOnline } from './lib/pwa'
import { Feed } from './components/Feed'
import { Search } from './components/Search'
import { AddVideo } from './components/AddVideo'
import { Admin } from './components/Admin'
import { Profile, type ProfileTab } from './components/Profile'
import { Buddy } from './components/ui'

type Tab = 'search' | 'add' | 'fyp' | 'profile' | 'admin'

const NAV: { id: Tab; label: string; icon: typeof Play }[] = [
  { id: 'fyp', label: 'Watch', icon: Play },
  { id: 'search', label: 'Explore', icon: Compass },
  { id: 'add', label: 'Create', icon: Plus },
  { id: 'profile', label: 'Shelf', icon: Library },
]

export default function App() {
  const { state, publish, loading, error, clearError } = useStore()
  const online = useOnline()
  // Home-screen shortcuts open a tab directly (?tab=add / ?tab=profile).
  const [tab, setTab] = useState<Tab>(() => {
    const wanted = new URLSearchParams(window.location.search).get('tab')
    return NAV.some(n => n.id === wanted) ? (wanted as Tab) : 'fyp'
  })
  const [scope, setScope] = useState<FeedScope>('mine')
  const [currentId, setCurrentId] = useState<string | null>(null)
  const [previewId, setPreviewId] = useState<string | null>(null)
  const [prefillCourse, setPrefillCourse] = useState('')
  const [profileTab, setProfileTab] = useState<ProfileTab>('drafts')

  const openVideo = (id: string) => {
    const video = state.videos.find((v) => v.id === id)
    if (!video) return
    if (video.status === 'draft') {
      setPreviewId(id)
    } else {
      setPreviewId(null)
      // Stay in My Courses when the reel is part of it; otherwise widen the feed.
      if (!state.myCourses.includes(video.courseCode)) setScope('all')
    }
    setCurrentId(id)
    setTab('fyp')
  }

  const pendingDrafts = state.videos.filter((v) => v.status === 'draft').length
  const dark = tab === 'fyp'

  return (
    <div className={`relative flex h-dvh flex-col ${dark ? 'theatre' : 'bg-cream'}`}>
      {!online && (
        <div role="status" className="flex items-center justify-center gap-2 bg-butter px-4 py-1.5 pt-[max(0.375rem,env(safe-area-inset-top))] text-sm font-bold text-white">
          <WifiOff className="h-4 w-4" /> You’re offline. Reels will load again when you reconnect.
        </div>
      )}
      {error && (
        <div role="alert" className="absolute inset-x-3 top-[max(0.75rem,env(safe-area-inset-top))] z-50 mx-auto flex max-w-md items-start gap-3 rounded-2xl bg-paper px-4 py-3 text-sm font-semibold text-rose shadow-soft ring-2 ring-rose/30">
          <span className="flex-1">{error}</span>
          <button onClick={clearError} aria-label="Dismiss message" className="text-faint hover:text-ink"><X className="h-4 w-4" /></button>
        </div>
      )}

      <main className="min-h-0 flex-1 pt-[env(safe-area-inset-top)]">
        {loading ? (
          <div className="grid h-full place-items-center paper">
            <div className="flex flex-col items-center gap-2">
              <Buddy size={80} className="bob" />
              <p className="font-display text-lg font-semibold text-soft">Opening your shelf…</p>
            </div>
          </div>
        ) : tab === 'fyp' && (
          <Feed
            scope={scope}
            setScope={setScope}
            currentId={currentId}
            setCurrentId={setCurrentId}
            previewId={previewId}
            onExitPreview={() => {
              setPreviewId(null)
              setProfileTab('drafts')
              setTab('profile')
            }}
            onPublish={(id) => {
              void publish(id).then(ok => {
                if (!ok) return
                setPreviewId(null)
                setScope('all')
                setCurrentId(id)
              })
            }}
            onOpenVideo={openVideo}
            onAddVideo={() => setTab('add')}
          />
        )}
        {!loading && tab === 'search' && (
          <Search onOpen={openVideo} onGenerate={(code) => { setPrefillCourse(code); setTab('add') }} />
        )}
        {!loading && tab === 'add' && (
          <AddVideo prefillCourse={prefillCourse} onViewDrafts={() => { setProfileTab('drafts'); setTab('profile') }} />
        )}
        {!loading && tab === 'profile' && (
          <Profile tab={profileTab} setTab={setProfileTab} onOpen={openVideo} onCreate={() => setTab('add')} onAdmin={() => setTab('admin')} />
        )}
        {!loading && tab === 'admin' && state.user?.isAdmin && <Admin onBack={() => setTab('profile')} />}
      </main>

      <nav aria-label="Main"
        className="pointer-events-none absolute inset-x-0 bottom-0 z-30 flex justify-center px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div className={`pointer-events-auto grid w-full max-w-md grid-cols-4 gap-1 rounded-[28px] p-1.5 shadow-soft ring-1 backdrop-blur-md ${dark ? 'bg-[#2a2547]/85 ring-white/10' : 'bg-paper/90 ring-line'}`}>
          {NAV.map(({ id, label, icon: Icon }) => {
            const active = tab === id
            return (
              <button
                key={id}
                onClick={() => { if (id === 'fyp') setPreviewId(null); setTab(id) }}
                aria-current={active ? 'page' : undefined}
                className={`relative flex h-14 flex-col items-center justify-center gap-1 rounded-[22px] text-[11px] font-extrabold transition active:scale-95 ${
                  active ? (dark ? 'bg-white/15 text-white' : 'bg-lilac-soft text-lilac-deep') : dark ? 'text-white/55 hover:text-white/80' : 'text-faint hover:text-soft'}`}
              >
                <Icon className={`h-5 w-5 ${active && id === 'fyp' ? 'fill-current' : ''}`} strokeWidth={id === 'add' ? 3 : 2.5} />
                <span>{label}</span>
                {id === 'profile' && pendingDrafts > 0 && (
                  <span className="absolute right-[calc(50%-1.4rem)] top-1 grid h-4 min-w-4 place-items-center rounded-full bg-peach px-1 text-[10px] font-extrabold text-white" aria-label={`${pendingDrafts} drafts waiting`}>
                    {pendingDrafts}
                  </span>
                )}
              </button>
            )
          })}
        </div>
      </nav>
    </div>
  )
}
