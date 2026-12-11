import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { ArrowLeft, BookOpen, Bookmark, Check, ChevronDown, ChevronUp, Compass, GraduationCap, Heart, Layers, Link2, Plus, Send, Settings2, Sparkles, ThumbsDown, X } from 'lucide-react'
import type { FeedFocus, FeedItem, FeedTab, Video } from '../types'
import { useStore } from '../store'
import { sentenceIndexAt } from '../lib/engine'
import { shortSchool } from '../lib/universities'
import { ReelStage } from './ReelStage'
import { SeeMoreDrawer, type DrawerView } from './SeeMoreDrawer'
import { ReportSheet, Sheet } from './ReportSheet'
import { QuizCard } from './QuizCard'
import { QuizTagSheet } from './QuizTagSheet'
import { apiUrl, request } from '../lib/api'
import { EmptyState, btn } from './ui'

const TABS: FeedTab[] = ['foryou', 'upcoming', 'mine']
type Entry = FeedItem & { key: string }
type CardEntry = Entry & { kind: 'card' }

interface Props {
  tab: FeedTab
  setTab: (t: FeedTab) => void
  /** Set while the feed is narrowed: studying a quiz, scrolling a quiz's suggested reels, or one course. */
  focus: FeedFocus | null
  onExitFocus: () => void
  onGoStudy: () => void
  currentId: string | null
  setCurrentId: (id: string) => void
  /** When set, the feed shows only this reel: a draft, or a reel opened from a link. */
  preview: Video | null
  onExitPreview: () => void
  onPublish: (id: string) => void
  onOpenVideo: (id: string) => void
  onAddVideo: () => void
}

export function Feed({ tab, setTab, focus, onExitFocus, onGoStudy, currentId, setCurrentId, preview, onExitPreview, onPublish, onOpenVideo, onAddVideo }: Props) {
  const { state, toggleLike, toggleSave, removeDislike, setHiddenFeeds } = useStore()
  const [dir, setDir] = useState(1)
  // Swiping: the reel follows the finger (drag, in px), then the old one slides away while the new one slides in.
  const [drag, setDrag] = useState(0)
  const [settling, setSettling] = useState(false)
  const [enterFrom, setEnterFrom] = useState(0)
  // Only an item someone moved to slides in; the first one on load (or after a tab change) just appears.
  const [entering, setEntering] = useState<string | null>(null)
  const [leaving, setLeaving] = useState<{ key: string; poster?: string; dir: number; from: number } | null>(null)
  const touchStart = useRef<{ y: number; at: number } | null>(null)
  const [more, setMore] = useState<DrawerView | null>(null)
  const [reporting, setReporting] = useState<{ sentenceIndex: number; atSec: number } | null>(null)
  const [reportsSent, setReportsSent] = useState(0)
  const [copied, setCopied] = useState(false)
  const [keptOld, setKeptOld] = useState<string | null>(null)
  const [entries, setEntries] = useState<Entry[] | null>(null)
  const [chips, setChips] = useState<string[]>([])
  const [course, setCourse] = useState('')
  const [pos, setPos] = useState(0)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [tagging, setTagging] = useState(false)
  // Reels added to the quiz while scrolling its suggestions.
  const [added, setAdded] = useState<Set<string>>(new Set())
  const time = useRef(0)
  const onTime = useCallback((t: number) => { time.current = t }, [])
  const previewId = preview?.id ?? null
  const lastWheel = useRef(0)
  const touchY = useRef<number | null>(null)
  const lastCurrent = useRef(currentId)

  // Hidden tabs stay hidden; with every tab hidden the feed falls back to For You.
  const visibleTabs = TABS.filter(t => !state.hiddenFeeds.includes(t))
  const allHidden = visibleTabs.length === 0
  const activeTab: FeedTab = allHidden ? 'foryou' : visibleTabs.includes(tab) ? tab : visibleTabs[0]
  const studying = focus?.kind === 'study' ? focus.quiz : null
  const picking = focus?.kind === 'picks' ? focus.quiz : null
  const focusKey = !focus ? '' : focus.kind === 'course' ? `course:${focus.code}` : `${focus.kind}:${focus.quiz.id}`
  const studyMode = !!studying || (!focus && activeTab === 'upcoming')
  // One course start to finish: picked from the chips on For you or My courses, or from Explore.
  // For you: the person's own and nearby courses first, then every other course that has reels.
  const reelCourses = useMemo(() => [...new Set(state.videos.filter(v => v.status === 'published').map(v => v.courseCode))].sort(), [state.videos])
  const chipSource = useMemo(() => activeTab === 'mine' ? state.myCourses : activeTab === 'foryou'
    ? [...new Set([...chips, ...reelCourses])].filter(c => reelCourses.includes(c)) : chips, [activeTab, state.myCourses, chips, reelCourses])
  const scopedCourse = focus?.kind === 'course' ? focus.code
    : !focus && activeTab !== 'upcoming' && course && chipSource.includes(course) ? course : ''
  const byId = useMemo(() => new Map(state.videos.map(v => [v.id, v])), [state.videos])
  const publishedCount = useMemo(() => state.videos.filter(v => v.status === 'published').length, [state.videos])

  // Feed lists come from their own endpoint, fetched when the tab changes, never from the polled snapshot.
  useEffect(() => {
    if (previewId) return
    let live = true
    const query = studying ? `tab=quiz&quizId=${encodeURIComponent(studying.id)}`
      : picking ? `tab=picks&quizId=${encodeURIComponent(picking.id)}`
      : scopedCourse ? `tab=course&course=${encodeURIComponent(scopedCourse)}`
      : `tab=${activeTab}${activeTab === 'upcoming' && course ? `&course=${encodeURIComponent(course)}` : ''}`
    request<{ items: FeedItem[]; courses?: string[] }>(`/api/study/feed?${query}`).then(body => {
      if (!live) return
      const items = body.items.filter(item => item.kind === 'card' || byId.has(item.videoId)).map((item, i) => ({ ...item, key: `${i}` }))
      setEntries(items)
      if (!focus && !scopedCourse && activeTab !== 'mine') setChips(body.courses ?? [])
      setPos(Math.max(0, items.findIndex(e => e.kind === 'reel' && e.videoId === lastCurrent.current)))
    }).catch(() => { if (live) setEntries([]) })
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previewId, activeTab, course, focusKey, scopedCourse, publishedCount])
  useEffect(() => { setAdded(new Set()) }, [focusKey])

  // A reel opened from a link, Explore or the Study page always shows, even if this tab wouldn't include it.
  useEffect(() => {
    if (previewId || !entries || !currentId || byId.get(currentId)?.status !== 'published') return
    if (entries.some(e => e.kind === 'reel' && e.videoId === currentId)) return
    setEntries([{ kind: 'reel', videoId: currentId, key: `opened-${currentId}` }, ...entries])
    setPos(0)
  }, [previewId, entries, currentId, byId])

  const list: Entry[] = useMemo(() => preview ? [{ kind: 'reel', videoId: preview.id, key: 'preview' }] : entries ?? [], [preview, entries])
  const idx = Math.min(pos, Math.max(0, list.length - 1))
  const entry = list[idx]

  // Follow currentId when it changes from outside (opening a reel); our own moves update lastCurrent first.
  useEffect(() => {
    if (currentId === lastCurrent.current) return
    lastCurrent.current = currentId
    const i = list.findIndex(e => e.kind === 'reel' && e.videoId === currentId)
    if (i >= 0) setPos(i)
  }, [currentId, list])

  const go = useCallback(
    (d: number, fromPx = 0) => {
      const next = list[idx + d]
      if (!next) return
      const now = list[idx]
      const nowVideo = now?.kind === 'reel' ? byId.get(now.videoId) ?? preview : undefined
      setLeaving(now ? { key: `${now.key}:${Date.now()}`, poster: nowVideo?.posterUrl ? apiUrl(nowVideo.posterUrl) : undefined, dir: d, from: fromPx } : null)
      setEnterFrom(fromPx)
      setEntering(next.key)
      setDrag(0)
      setSettling(false)
      setDir(d)
      setPos(idx + d)
      if (next.kind === 'reel') { lastCurrent.current = next.videoId; setCurrentId(next.videoId) }
    },
    [list, idx, setCurrentId, byId, preview],
  )

  const pickTab = (t: FeedTab) => { lastCurrent.current = ''; setCurrentId(''); setCourse(''); setPos(0); setEntries(null); setTab(t) }
  const answer = (card: CardEntry, correct: boolean) => {
    if (!studyMode) return
    void request(`/api/study/cards/${card.card.id}/answer`, { method: 'POST', body: JSON.stringify({ correct, quizId: card.quizId ?? studying?.id }) }).catch(() => {})
    // A missed card comes back a few reels later.
    if (!correct) setEntries(old => {
      if (!old) return old
      const at = Math.min(old.length, old.indexOf(card) + 4)
      return [...old.slice(0, at), { ...card, key: `${card.key}+${Date.now()}` }, ...old.slice(at)]
    })
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (more || settingsOpen || tagging) return
      if (e.key === 'ArrowDown') (e.preventDefault(), go(1))
      if (e.key === 'ArrowUp') (e.preventDefault(), go(-1))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go, more, settingsOpen, tagging])

  const onWheel = (e: React.WheelEvent) => {
    if (more || Math.abs(e.deltaY) < 20) return
    const now = Date.now()
    if (now - lastWheel.current < 600) return
    lastWheel.current = now
    go(e.deltaY > 0 ? 1 : -1)
  }
  const swipe = {
    onWheel,
    onTouchStart: (e: React.TouchEvent) => {
      touchY.current = e.touches[0].clientY
      touchStart.current = { y: e.touches[0].clientY, at: performance.now() }
      setSettling(false)
      setDrag(0)
    },
    onTouchMove: (e: React.TouchEvent) => {
      if (touchY.current === null || more) return
      let dy = e.touches[0].clientY - touchY.current
      // A small wobble is a tap (or the start of a hold for 2x), not a swipe.
      if (Math.abs(dy) < 10) { if (drag) setDrag(0); return }
      // Past the first or last item the reel resists instead of following.
      if ((dy > 0 && idx === 0) || (dy < 0 && idx >= list.length - 1)) dy *= 0.3
      setDrag(dy)
    },
    onTouchEnd: (e: React.TouchEvent) => {
      if (touchY.current === null || more) return
      const dy = e.changedTouches[0].clientY - touchY.current
      const speed = Math.abs(dy) / Math.max(1, performance.now() - (touchStart.current?.at ?? 0))
      touchY.current = null
      touchStart.current = null
      const height = (e.currentTarget as HTMLElement).clientHeight || 700
      const d = dy < 0 ? 1 : -1
      // Far enough, or a quick flick: move on. Otherwise spring back.
      if ((Math.abs(dy) > height * 0.18 || (speed > 0.45 && Math.abs(dy) > 30)) && list[idx + d]) go(d, dy)
      else { setSettling(true); setDrag(0) }
    },
  }
  /** One item in the swipe track: the outgoing item slides off as this one slides in, then it follows the finger. */
  const posterOf = (item: Entry | undefined) => {
    const found = item?.kind === 'reel' ? byId.get(item.videoId) : undefined
    return found?.posterUrl ? apiUrl(found.posterUrl) : undefined
  }
  // While dragging, the item the finger is pulling in peeks from the edge, right where it will slide in from.
  const peek = drag < 0 ? list[idx + 1] : drag > 0 ? list[idx - 1] : undefined
  const slide = (key: string, content: ReactNode) => (
    <div className="relative h-full w-full overflow-hidden rounded-[28px]">
      {peek && (
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 z-0 overflow-hidden rounded-[28px] bg-canvas"
          style={{ transform: `translateY(calc(${drag < 0 ? '100%' : '-100%'} + ${drag}px))` }}>
          {posterOf(peek) && <img src={posterOf(peek)} alt="" className="h-full w-full object-contain" />}
        </div>
      )}
      {leaving && (
        <div key={leaving.key} aria-hidden="true" onAnimationEnd={() => setLeaving(null)}
          className="reel-leave pointer-events-none absolute inset-0 z-0 overflow-hidden rounded-[28px] bg-canvas"
          style={{ '--from': `${leaving.from}px`, '--to': leaving.dir > 0 ? '-100%' : '100%' } as CSSProperties}>
          {leaving.poster && <img src={leaving.poster} alt="" className="h-full w-full object-contain" />}
        </div>
      )}
      <div key={key} className={`${key === entering ? 'reel-enter' : ''} relative z-[1] h-full w-full ${settling ? 'transition-transform duration-300 ease-out' : ''}`}
        style={{ '--from': `calc(${dir > 0 ? '100%' : '-100%'} + ${enterFrom}px)`, transform: drag ? `translateY(${drag}px)` : undefined } as CSSProperties}>
        {content}
      </div>
    </div>
  )

  const tabLabel = (t: FeedTab) => t === 'foryou' ? 'For you' : t === 'upcoming' ? 'Upcoming' : `My courses · ${state.myCourses.length}`
  const pill = (on: boolean) => `whitespace-nowrap rounded-full px-3 py-1.5 transition ${on ? 'bg-white text-lilac-deep shadow-soft' : 'text-white/70 hover:text-white'}`
  const showChips = !previewId && !focus && (activeTab === 'upcoming' ? chips.length > 1 : chipSource.length > 0)
  const pickEntry = picking && !previewId && entry?.kind === 'reel' ? entry : null
  const topPad = showChips || pickEntry || (allHidden && !previewId) ? 'pt-24' : 'pt-14'
  // A second row (course chips, or why a pick is suggested) needs room above the reel on wider screens too.
  const wideTop = showChips || pickEntry ? 'sm:pt-[5.5rem] lg:pt-[6rem]' : 'lg:pt-[4.5rem]'
  const toggleAdded = (videoId: string) => {
    if (!picking) return
    const on = added.has(videoId)
    const flip = (old: Set<string>) => { const next = new Set(old); if (on) next.delete(videoId); else next.add(videoId); return next }
    setAdded(flip)
    void request(`/api/study/quizzes/${picking.id}/tags/${encodeURIComponent(videoId)}`, { method: on ? 'DELETE' : 'PUT' }).catch(() => setAdded(flip))
  }
  const focusLabel = studying ? `Studying ${studying.label}` : picking ? `Suggested for ${picking.label}` : focus?.kind === 'course' ? `All of ${focus.code}` : ''
  const FocusIcon = focus?.kind === 'course' ? BookOpen : picking ? Sparkles : GraduationCap
  const switcher = !previewId && (
    <div className="absolute inset-x-0 top-2 z-20 flex flex-col items-center gap-1.5 px-2 sm:top-4">
      <div className="flex max-w-full items-center gap-1.5">
        {focus ? (
          <button onClick={onExitFocus} className="inline-flex max-w-[80vw] items-center gap-1.5 rounded-full bg-white px-3.5 py-2 text-sm font-extrabold text-lilac-deep shadow-soft"
            aria-label={picking ? `Back to ${picking.label}` : `Stop: ${focusLabel}`}>
            <FocusIcon className="h-4 w-4 shrink-0" /> <span className="truncate">{focusLabel}</span> <X className="h-4 w-4 shrink-0" />
          </button>
        ) : (
          <div role="tablist" aria-label="Feeds" className="no-scrollbar flex gap-0.5 overflow-x-auto rounded-full bg-white/10 p-1 text-sm font-extrabold ring-1 ring-white/15 backdrop-blur-md">
            {(allHidden ? ['foryou' as const] : visibleTabs).map(t => (
              <button key={t} role="tab" aria-selected={activeTab === t} onClick={() => pickTab(t)} className={pill(activeTab === t)}>{tabLabel(t)}</button>
            ))}
          </div>
        )}
        <button onClick={() => setSettingsOpen(true)} aria-label="Feed settings"
          className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white/10 text-white ring-1 ring-white/15 backdrop-blur-md hover:bg-white/20">
          <Settings2 className="h-4 w-4" />
        </button>
      </div>
      {showChips && (
        <div className="no-scrollbar flex max-w-full gap-1 overflow-x-auto text-xs font-extrabold" aria-label="Courses">
          {['', ...(activeTab === 'upcoming' ? chips : chipSource)].map(c => (
            <button key={c || 'all'} onClick={() => { setCourse(c); setPos(0) }} aria-pressed={course === c}
              className={`whitespace-nowrap rounded-full px-2.5 py-1 ring-1 ring-white/20 ${course === c ? 'bg-white text-lilac-deep' : 'bg-white/10 text-white/80'}`}>
              {c || 'All'}
            </button>
          ))}
        </div>
      )}
      {pickEntry && (
        <div className="flex max-w-full items-center gap-1.5 text-xs font-extrabold">
          {pickEntry.why && <span className="truncate rounded-full bg-white/10 px-2.5 py-1.5 text-white/85 ring-1 ring-white/20">{pickEntry.why}</span>}
          <button onClick={() => toggleAdded(pickEntry.videoId)} aria-pressed={added.has(pickEntry.videoId)}
            className={`inline-flex shrink-0 items-center gap-1 rounded-full px-3 py-1.5 shadow-soft transition active:scale-95 ${added.has(pickEntry.videoId) ? 'bg-mint text-white' : 'bg-white text-lilac-deep'}`}>
            {added.has(pickEntry.videoId) ? <><Check className="h-3.5 w-3.5" /> On {picking!.name}</> : <><Plus className="h-3.5 w-3.5" /> Add to {picking!.name}</>}
          </button>
        </div>
      )}
      {allHidden && <p className="rounded-full bg-white/10 px-3 py-1 text-xs font-bold text-white/85">All feeds are hidden. Turn one back on in feed settings.</p>}
    </div>
  )
  const settings = settingsOpen && (
    <Sheet title="Feeds" onClose={() => setSettingsOpen(false)}>
      <p className="text-[15px] text-soft">Choose which feeds show at the top of Watch.</p>
      <ul className="mt-3 space-y-2">
        {TABS.map(t => {
          const on = !state.hiddenFeeds.includes(t)
          return (
            <li key={t}>
              <button type="button" role="switch" aria-checked={on}
                onClick={() => void setHiddenFeeds(on ? [...state.hiddenFeeds, t] : state.hiddenFeeds.filter(h => h !== t))}
                className="flex w-full items-center gap-3 rounded-2xl bg-cream px-4 py-3 text-left font-bold text-ink">
                <span className="flex-1">{t === 'foryou' ? 'For you' : t === 'upcoming' ? 'Upcoming quizzes' : 'My courses'}</span>
                <span className={`relative h-6 w-11 rounded-full transition ${on ? 'bg-lilac' : 'bg-line'}`}>
                  <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition ${on ? 'left-[22px]' : 'left-0.5'}`} />
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </Sheet>
  )

  if (!entry) {
    const quizTab = !!studying || (!focus && activeTab === 'upcoming')
    const scoped = picking ? picking.courseCode : scopedCourse
    return (
      <div className="relative grid h-full place-items-center px-4 pb-24 lg:pb-0">
        {switcher}
        {settings}
        {entries !== null && (
          <div className="w-full max-w-sm rounded-[32px] bg-paper shadow-soft">
            {quizTab ? (
              <EmptyState title="No quiz reels yet" action={<button onClick={onGoStudy} className={btn('primary')}><GraduationCap className="h-4 w-4" /> Go to Study</button>}>
                Pick a quiz on the Study tab, or tag reels to your quizzes, and they show up here.
              </EmptyState>
            ) : scoped ? (
              <EmptyState title={picking ? `Nothing new to add from ${scoped}` : `No reels in ${scoped} yet`}
                action={<button onClick={onAddVideo} className={btn('primary')}><Sparkles className="h-4 w-4" /> Make a reel</button>}>
                {picking ? 'You’ve seen every reel in the course. Make one for a topic that’s missing.' : 'Turn your notes into the first one.'}
              </EmptyState>
            ) : (
              <EmptyState
                title={activeTab === 'mine' ? 'No reels for your courses yet' : 'No reels yet'}
                action={<>
                  <button onClick={onAddVideo} className={btn('primary')}><Sparkles className="h-4 w-4" /> Make a reel</button>
                  {activeTab === 'mine' && !state.hiddenFeeds.includes('foryou') &&
                    <button onClick={() => pickTab('foryou')} className={btn('ghost')}><Compass className="h-4 w-4" /> See For you</button>}
                </>}
              >
                Turn your notes into a short video you can watch on the go.
              </EmptyState>
            )}
          </div>
        )}
      </div>
    )
  }

  if (entry.kind === 'card') {
    return (
      <div className={`relative flex h-full items-center justify-center pb-[5.5rem] sm:pb-24 lg:pb-6 ${wideTop}`} {...swipe}>
        {switcher}
        {settings}
        <div className={`relative h-full w-full px-2 ${topPad} sm:h-[calc(100%-1.5rem)] sm:w-auto sm:px-0 sm:pt-0 sm:aspect-[9/16] lg:h-full`}>
          {slide(entry.key, <QuizCard card={entry.card} onAnswer={correct => answer(entry, correct)} onNext={() => go(1)} />)}
        </div>
      </div>
    )
  }

  const video = byId.get(entry.videoId) ?? preview
  if (!video) return <div className="relative grid h-full place-items-center" {...swipe}>{switcher}<p className="text-white/80">That reel isn’t available.</p></div>

  const liked = state.liked.includes(video.id)
  const saved = state.saved.includes(video.id)
  const disliked = state.disliked.includes(video.id)
  // Nobody reports their own reels, drafts or older versions.
  const canReport = video.status === 'published' && !video.mine && !video.replacedBy
  const openReport = () => setReporting({ sentenceIndex: sentenceIndexAt(video, time.current), atSec: time.current })
  const copyLink = () => {
    const url = `${window.location.origin}/?v=${encodeURIComponent(video.id)}`
    void navigator.clipboard?.writeText(url).then(() => { setCopied(true); window.setTimeout(() => setCopied(false), 2000) })
  }
  const nextEntry = list.slice(idx + 1).find(e => e.kind === 'reel')
  const nextVideo = nextEntry?.kind === 'reel' ? byId.get(nextEntry.videoId) : undefined
  // A save made while studying counts as a vote that the reel is on that quiz.
  const saveQuiz = studyMode ? entry.quizId ?? studying?.id : undefined
  const railBtn = 'grid h-12 w-12 place-items-center rounded-2xl bg-white/12 text-white ring-1 ring-white/15 backdrop-blur-md transition hover:bg-white/20 active:scale-90 disabled:opacity-30'

  return (
    <div className={`relative flex h-full items-center justify-center pb-[5.5rem] sm:pb-24 lg:pb-6 ${wideTop}`} {...swipe}>
      {switcher}
      {settings}

      {nextVideo?.mediaUrl && <video key={nextVideo.id} src={apiUrl(nextVideo.mediaUrl)} preload="auto" muted className="hidden" aria-hidden="true" />}

      {previewId && (
        <div className="absolute inset-x-0 top-2 z-20 flex items-center justify-center gap-2 px-3 text-sm lg:top-5">
          <button onClick={onExitPreview} className="inline-flex items-center gap-1 rounded-full bg-white/12 px-3 py-2 font-bold text-white ring-1 ring-white/15 backdrop-blur-md">
            <ArrowLeft className="h-4 w-4" /> Back
          </button>
          {video.status === 'draft' ? (
            <>
              <span className="rounded-full bg-butter px-3 py-2 font-extrabold text-white">Draft</span>
              <button onClick={() => onPublish(video.id)} className={btn('primary', 'sm')}>
                <Send className="h-4 w-4" /> Post
              </button>
            </>
          ) : video.elsewhere ? (
            <AddToCourse video={video} />
          ) : video.school && video.school !== state.university ? (
            <span className="rounded-full bg-white/12 px-3 py-2 font-extrabold text-white ring-1 ring-white/15 backdrop-blur-md">
              From {shortSchool(video.school)} · in {video.courseCode}
            </span>
          ) : (
            <span className="rounded-full bg-white/12 px-3 py-2 font-extrabold text-white ring-1 ring-white/15 backdrop-blur-md">Shared reel</span>
          )}
        </div>
      )}

      {/* On phones the top strip is reserved for the switcher so it never covers the reel's header. */}
      <div className={`relative h-full w-full px-2 ${topPad} sm:px-0 sm:h-[calc(100%-1.5rem)] sm:w-auto sm:pt-0 sm:aspect-[9/16] lg:h-full`}>
        {slide(entry.key, <ReelStage video={video} onTime={onTime} />)}

        <div className="absolute bottom-5 right-4 z-10 flex flex-col items-center gap-3 sm:-right-16 sm:bottom-2 lg:-right-[4.75rem] lg:bottom-0">
          <button className={`${railBtn} hidden sm:grid lg:hidden`} onClick={() => go(-1)} disabled={idx === 0} aria-label="Previous reel">
            <ChevronUp className="h-5 w-5" />
          </button>
          <div className="flex flex-col items-center">
            <button className={railBtn} onClick={() => toggleLike(video.id)} aria-label="Like" aria-pressed={liked}>
              <Heart key={String(liked)} className={`h-6 w-6 ${liked ? 'pop fill-peach text-peach' : ''}`} />
            </button>
            {video.feedback && <span className="mt-0.5 text-xs font-extrabold text-white/85">{video.feedback.likes}</span>}
          </div>
          {canReport && (
            <button className={railBtn} aria-label="Dislike" aria-pressed={disliked}
              onClick={() => (disliked ? void removeDislike(video.id) : openReport())}>
              <ThumbsDown key={String(disliked)} className={`h-6 w-6 ${disliked ? 'pop fill-sky text-sky' : ''}`} />
            </button>
          )}
          <button className={railBtn} onClick={() => toggleSave(video.id, saveQuiz)} aria-label="Save" aria-pressed={saved}>
            <Bookmark key={String(saved)} className={`h-6 w-6 ${saved ? 'pop fill-butter text-butter' : ''}`} />
          </button>
          {video.status === 'published' && !video.replacedBy && (
            <button className={railBtn} onClick={() => setTagging(true)} aria-label="Add to a quiz">
              <GraduationCap className="h-6 w-6" />
            </button>
          )}
          <button className={railBtn} onClick={() => setMore('series')} aria-label="See more">
            <Layers className="h-6 w-6" />
          </button>
          {video.status === 'published' && (
            <button className={railBtn} onClick={copyLink} aria-label={copied ? 'Link copied' : 'Copy link'}>
              {copied ? <Check className="h-6 w-6" /> : <Link2 className="h-6 w-6" />}
            </button>
          )}
          <button className={`${railBtn} hidden sm:grid lg:hidden`} onClick={() => go(1)} disabled={idx === list.length - 1} aria-label="Next reel">
            <ChevronDown className="h-5 w-5" />
          </button>
        </div>
      </div>

      <div className="absolute right-6 top-1/2 z-10 hidden -translate-y-1/2 flex-col gap-3 lg:flex">
        <button className={railBtn} onClick={() => go(-1)} disabled={idx === 0} aria-label="Previous reel"><ChevronUp className="h-6 w-6" /></button>
        <button className={railBtn} onClick={() => go(1)} disabled={idx === list.length - 1} aria-label="Next reel"><ChevronDown className="h-6 w-6" /></button>
      </div>

      {copied && <p role="status" className="absolute bottom-28 left-1/2 z-30 -translate-x-1/2 rounded-full bg-paper px-4 py-2 text-sm font-bold text-ink shadow-soft">Link copied</p>}

      {more && (
        <SeeMoreDrawer
          video={video}
          initialView={more}
          reloadKey={reportsSent}
          onReport={canReport ? (i) => setReporting({ sentenceIndex: i, atSec: time.current }) : undefined}
          onClose={() => setMore(null)}
          onOpenVideo={(id) => {
            setMore(null)
            onOpenVideo(id)
          }}
        />
      )}

      {tagging && <QuizTagSheet video={video} onClose={() => setTagging(false)} onGoStudy={() => { setTagging(false); onGoStudy() }} />}

      {reporting && (
        <ReportSheet video={video} sentenceIndex={reporting.sentenceIndex} atSec={reporting.atSec}
          onClose={() => setReporting(null)} onSent={() => setReportsSent(n => n + 1)} />
      )}

      {video.replacedBy && keptOld !== video.id && (
        <Sheet title="A new version of this video is available" onClose={() => setKeptOld(video.id)}>
          <p className="text-[15px] text-soft">The author fixed problems people reported. This older version stays here for reference.</p>
          <div className="mt-4 flex flex-col gap-2">
            <button type="button" className={`${btn('primary', 'lg')} w-full`} onClick={() => onOpenVideo(video.replacedBy!)}>Watch the new version</button>
            <button type="button" className={`${btn('ghost', 'lg')} w-full`} onClick={() => setKeptOld(video.id)}>Keep watching</button>
          </div>
        </Sheet>
      )}
    </div>
  )
}

/**
 * A reel from another university, suggested by topic: it shows only there until someone here adds it to one of
 * their courses. Then it shows here too, under that course.
 */
function AddToCourse({ video }: { video: Video }) {
  const { state, addToCourse } = useStore()
  const [course, setCourse] = useState(state.myCourses[0] ?? '')
  const [added, setAdded] = useState('')
  const [busy, setBusy] = useState(false)
  const pill = 'rounded-full bg-white/12 px-3 py-2 font-extrabold text-white ring-1 ring-white/15 backdrop-blur-md'
  const from = <span className={pill}>From {shortSchool(video.school ?? '')}</span>
  if (added) return <>{from}<span className={pill}><Check className="mr-1 inline h-4 w-4" />In {added}</span></>
  if (!state.myCourses.length) return <>{from}<span className={`${pill} !font-bold text-white/80`}>Add your courses to keep it</span></>
  const add = async () => {
    setBusy(true)
    if (await addToCourse(video.id, course)) setAdded(course)
    setBusy(false)
  }
  return (
    <>
      {from}
      <select value={course} onChange={e => setCourse(e.target.value)} aria-label="Your course to add it to"
        className="rounded-full bg-white/12 px-3 py-2 font-extrabold text-white ring-1 ring-white/15 backdrop-blur-md [&>option]:text-ink">
        {state.myCourses.map(code => <option key={code} value={code}>{code}</option>)}
      </select>
      <button onClick={() => void add()} disabled={busy || !course} className={btn('primary', 'sm')}>
        <Check className="h-4 w-4" /> {busy ? 'Adding…' : 'Add to my course'}
      </button>
    </>
  )
}
