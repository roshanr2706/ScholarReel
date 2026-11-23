import { useState } from 'react'
import { Play, PlusSquare, Search as SearchIcon, User } from 'lucide-react'
import type { FeedScope } from './types'
import { useStore } from './store'
import { Feed } from './components/Feed'
import { Search } from './components/Search'
import { AddVideo } from './components/AddVideo'
import { Profile, type ProfileTab } from './components/Profile'

type Tab = 'search' | 'add' | 'fyp' | 'profile'

const NAV: { id: Tab; label: string; icon: typeof Play }[] = [
  { id: 'search', label: 'Search', icon: SearchIcon },
  { id: 'add', label: 'Add Video', icon: PlusSquare },
  { id: 'fyp', label: 'For You', icon: Play },
  { id: 'profile', label: 'Profile', icon: User },
]

export default function App() {
  const { state, publish, loading, error, clearError } = useStore()
  const [tab, setTab] = useState<Tab>('fyp')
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

  return (
    <div className="flex h-dvh flex-col bg-stage">
      {error && <div role="alert" className="flex items-center justify-between gap-3 bg-rose-950 px-4 py-2 text-sm text-rose-100">
        <span>{error}</span><button onClick={clearError} aria-label="Dismiss error">×</button>
      </div>}
      <main className="min-h-0 flex-1 pt-[env(safe-area-inset-top)]">
        {loading ? <p className="p-6 text-center text-sm text-slate-400">Connecting to your library…</p> : tab === 'fyp' && (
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
        {tab === 'search' && (
          <Search
            onOpen={openVideo}
            onGenerate={(code) => {
              setPrefillCourse(code)
              setTab('add')
            }}
          />
        )}
        {tab === 'add' && (
          <AddVideo
            prefillCourse={prefillCourse}
            onViewDrafts={() => {
              setProfileTab('drafts')
              setTab('profile')
            }}
          />
        )}
        {tab === 'profile' && <Profile tab={profileTab} setTab={setProfileTab} onOpen={openVideo} />}
      </main>

      <nav className="grid shrink-0 grid-cols-4 border-t border-line bg-stage pb-[env(safe-area-inset-bottom)]">
        {NAV.map(({ id, label, icon: Icon }) => {
          const active = tab === id
          return (
            <button
              key={id}
              onClick={() => {
                if (id === 'fyp') setPreviewId(null)
                setTab(id)
              }}
              aria-current={active ? 'page' : undefined}
              className={`relative flex h-14 flex-col items-center justify-center gap-0.5 text-[11px] ${active ? 'text-white' : 'text-slate-500'}`}
            >
              <Icon className={`h-5 w-5 ${active && id === 'fyp' ? 'fill-accent text-accent' : ''}`} />
              {label}
              {id === 'profile' && pendingDrafts > 0 && (
                <span className="absolute right-[calc(50%-1.25rem)] top-2 h-2 w-2 rounded-full bg-accent" aria-label={`${pendingDrafts} drafts`} />
              )}
            </button>
          )
        })}
      </nav>
    </div>
  )
}
