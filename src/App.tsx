import { useEffect, useRef, useState } from 'react'
import { Compass, GraduationCap, Library, Play, Plus, WifiOff, X } from 'lucide-react'
import type { CreatePrefill, FeedFocus, FeedTab, Video } from './types'
import { useStore } from './store'
import { request } from './lib/api'
import { useOnline } from './lib/pwa'
import { Onboarding } from './components/Onboarding'
import { UniversityPrompt } from './components/UniversityPicker'
import { Feed } from './components/Feed'
import { Search } from './components/Search'
import { AddVideo } from './components/AddVideo'
import { Admin } from './components/Admin'
import { Profile, type ProfileTab } from './components/Profile'
import { Study } from './components/Study'
import { Buddy } from './components/ui'
import { InstallBanner } from './components/InstallBanner'

type Tab = 'search' | 'study' | 'add' | 'fyp' | 'profile' | 'admin'

const NAV: { id: Tab; label: string; icon: typeof Play }[] = [
  { id: 'fyp', label: 'Watch', icon: Play },
  { id: 'search', label: 'Explore', icon: Compass },
  { id: 'study', label: 'Study', icon: GraduationCap },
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
  const [feedTab, setFeedTab] = useState<FeedTab>('foryou')
  const [focus, setFocus] = useState<FeedFocus | null>(null)
  const [quizId, setQuizId] = useState<string | null>(null)
  const [prefill, setPrefill] = useState<CreatePrefill>({ course: '' })
  const [currentId, setCurrentId] = useState<string | null>(null)
  const [preview, setPreview] = useState<Video | null>(null)
  const [notice, setNotice] = useState('')
  const [profileTab, setProfileTab] = useState<ProfileTab>('drafts')

  const openVideo = (id: string) => {
    const video = state.videos.find((v) => v.id === id)
    if (!video) {
      // Not in the feed: an older version, or a reel opened from a link. The server still checks access.
      request<Video>(`/api/videos/${encodeURIComponent(id)}`)
        .then(found => { setPreview(found); setCurrentId(found.id); setTab('fyp') })
        .catch(() => setNotice('That reel isn’t available.'))
      return
    }
    // A published reel shows in whichever feed is open: the feed puts it first when the tab wouldn't include it.
    setPreview(video.status === 'draft' ? video : null)
    setCurrentId(id)
    setTab('fyp')
  }

  // A shared link (/?v=<id>) opens that reel once the app has loaded. Signed out, AuthGate shows
  // sign-in first and leaves the address alone, so the reel still opens afterwards.
  const linked = useRef(new URLSearchParams(window.location.search).get('v'))
  useEffect(() => {
    if (loading || !linked.current) return
    const id = linked.current
    linked.current = null
    const url = new URL(window.location.href)
    url.searchParams.delete('v')
    window.history.replaceState(null, '', url.pathname + url.search + url.hash)
    openVideo(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading])

  /** Narrows Watch to one quiz or course and opens it from the start. */
  const watchFocus = (next: FeedFocus) => { setFocus(next); setPreview(null); setCurrentId(null); setTab('fyp') }

  const pendingDrafts = state.videos.filter((v) => v.status === 'draft').length
  const dark = tab === 'fyp'
  const pick = (id: Tab) => { if (id === 'fyp') setPreview(null); setTab(id) }
  const draftBadge = (className: string) => pendingDrafts > 0 && (
    <span className={`grid h-4 min-w-4 place-items-center rounded-full bg-peach px-1 text-[10px] font-extrabold text-white ${className}`} aria-label={`${pendingDrafts} drafts waiting`}>
      {pendingDrafts}
    </span>
  )

  if (!loading && !state.onboarded) return <Onboarding />

  return (
    <div className={`relative flex h-dvh ${dark ? 'theatre' : 'bg-cream'}`}>
      {/* Desktop: a side rail, like the web versions of short-video apps. Phones and tablets keep the bottom bar. */}
      <nav aria-label="Main" className={`hidden w-[84px] shrink-0 flex-col gap-1 border-r px-3 py-6 lg:flex xl:w-64 xl:px-4 ${dark ? 'border-white/10' : 'border-line bg-paper/70'}`}>
        <div className="mb-6 flex items-center justify-center gap-2.5 xl:justify-start xl:px-2">
          <Buddy size={40} className="shrink-0" />
          <span className={`hidden font-display text-[22px] font-semibold xl:block ${dark ? 'text-white' : 'text-ink'}`}>ScholarReel</span>
        </div>
        {NAV.map(({ id, label, icon: Icon }) => {
          const active = tab === id
          return (
            <button key={id} onClick={() => pick(id)} aria-current={active ? 'page' : undefined} title={label}
              className={`relative flex h-12 items-center justify-center gap-3.5 rounded-2xl px-3 text-[15px] font-extrabold transition active:scale-[0.97] xl:justify-start ${
                active ? (dark ? 'bg-white/15 text-white' : 'bg-lilac-soft text-lilac-deep') : dark ? 'text-white/60 hover:bg-white/8 hover:text-white' : 'text-soft hover:bg-lilac-soft/60 hover:text-ink'}`}>
              <Icon className={`h-[22px] w-[22px] shrink-0 ${active && id === 'fyp' ? 'fill-current' : ''}`} strokeWidth={id === 'add' ? 3 : 2.5} />
              <span className="hidden xl:inline">{label}</span>
              {id === 'profile' && draftBadge('absolute right-2 top-1.5 xl:static xl:ml-auto')}
            </button>
          )
        })}
      </nav>

      <div className="relative flex min-w-0 flex-1 flex-col">
      {!online && (
        <div role="status" className="flex items-center justify-center gap-2 bg-butter px-4 py-1.5 pt-[max(0.375rem,env(safe-area-inset-top))] text-sm font-bold text-white">
          <WifiOff className="h-4 w-4" /> You’re offline. Reels will load again when you reconnect.
        </div>
      )}
      {(error || notice) && (
        <div role="alert" className="absolute inset-x-3 top-[max(0.75rem,env(safe-area-inset-top))] z-50 mx-auto flex max-w-md items-start gap-3 rounded-2xl bg-paper px-4 py-3 text-sm font-semibold text-rose shadow-soft ring-2 ring-rose/30">
          <span className="flex-1">{error || notice}</span>
          <button onClick={() => { clearError(); setNotice('') }} aria-label="Dismiss message" className="text-faint hover:text-ink"><X className="h-4 w-4" /></button>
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
            tab={feedTab}
            setTab={setFeedTab}
            focus={focus}
            onExitFocus={() => {
              // Suggestions were opened from the quiz page, so leaving them goes back there.
              if (focus?.kind === 'picks') { setQuizId(focus.quiz.id); setTab('study') }
              setFocus(null)
              setCurrentId(null)
            }}
            onGoStudy={() => { setFocus(null); setTab('study') }}
            currentId={currentId}
            setCurrentId={setCurrentId}
            preview={preview}
            onExitPreview={() => {
              const wasDraft = preview?.status === 'draft'
              setPreview(null)
              if (!wasDraft) return
              setProfileTab('drafts')
              setTab('profile')
            }}
            onPublish={(id) => {
              void publish(id).then(ok => {
                if (!ok) return
                setPreview(null)
                setCurrentId(id)
              })
            }}
            onOpenVideo={openVideo}
            onAddVideo={() => setTab('add')}
          />
        )}
        {!loading && tab === 'search' && (
          <Search onOpen={openVideo} onGenerate={(code) => { setPrefill({ course: code }); setTab('add') }}
            onScrollCourse={(code) => watchFocus({ kind: 'course', code })} />
        )}
        {!loading && tab === 'study' && (
          <Study quizId={quizId} setQuizId={setQuizId} onOpenVideo={openVideo}
            onStudy={(quiz) => watchFocus({ kind: 'study', quiz })}
            onScrollPicks={(quiz) => watchFocus({ kind: 'picks', quiz })}
            onCreate={(p) => { setPrefill(p); setTab('add') }} />
        )}
        {!loading && tab === 'add' && (
          <AddVideo prefill={prefill} onClearQuiz={() => setPrefill(p => ({ course: p.course }))}
            onViewDrafts={() => { setProfileTab('drafts'); setTab('profile') }} />
        )}
        {!loading && tab === 'profile' && (
          <Profile tab={profileTab} setTab={setProfileTab} onOpen={openVideo} onCreate={() => setTab('add')} onAdmin={() => setTab('admin')} />
        )}
        {!loading && tab === 'admin' && state.user?.isAdmin && <Admin onBack={() => setTab('profile')} onOpenVideo={openVideo} />}
      </main>

      <nav aria-label="Main"
        className="pointer-events-none absolute inset-x-0 bottom-0 z-30 flex justify-center lg:hidden px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div className={`pointer-events-auto grid w-full max-w-md grid-cols-5 gap-1 rounded-[28px] p-1.5 shadow-soft ring-1 backdrop-blur-md ${dark ? 'bg-[#2a2547]/85 ring-white/10' : 'bg-paper/90 ring-line'}`}>
          {NAV.map(({ id, label, icon: Icon }) => {
            const active = tab === id
            return (
              <button
                key={id}
                onClick={() => pick(id)}
                aria-current={active ? 'page' : undefined}
                className={`relative flex h-14 flex-col items-center justify-center gap-1 rounded-[22px] text-[11px] font-extrabold transition active:scale-95 ${
                  active ? (dark ? 'bg-white/15 text-white' : 'bg-lilac-soft text-lilac-deep') : dark ? 'text-white/55 hover:text-white/80' : 'text-faint hover:text-soft'}`}
              >
                <Icon className={`h-5 w-5 ${active && id === 'fyp' ? 'fill-current' : ''}`} strokeWidth={id === 'add' ? 3 : 2.5} />
                <span>{label}</span>
                {id === 'profile' && draftBadge('absolute right-[calc(50%-1.4rem)] top-1')}
              </button>
            )
          })}
        </div>
      </nav>
      </div>
      {!loading && <InstallBanner />}
      {!loading && !state.universityChosen && <UniversityPrompt />}
    </div>
  )
}
