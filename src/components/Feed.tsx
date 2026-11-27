import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeft, Bookmark, Check, ChevronDown, ChevronUp, Compass, Heart, Layers, Link2, Send, Sparkles, ThumbsDown } from 'lucide-react'
import type { FeedScope, Video } from '../types'
import { useStore } from '../store'
import { buildFeed, sentenceIndexAt } from '../lib/engine'
import { ReelStage } from './ReelStage'
import { SeeMoreDrawer, type DrawerView } from './SeeMoreDrawer'
import { ReportSheet, Sheet } from './ReportSheet'
import { apiUrl } from '../lib/api'
import { EmptyState, btn } from './ui'

interface Props {
  scope: FeedScope
  setScope: (s: FeedScope) => void
  currentId: string | null
  setCurrentId: (id: string) => void
  /** When set, the feed shows only this reel: a draft, or a reel opened from a link. */
  preview: Video | null
  onExitPreview: () => void
  onPublish: (id: string) => void
  onOpenVideo: (id: string) => void
  onAddVideo: () => void
}

export function Feed({ scope, setScope, currentId, setCurrentId, preview, onExitPreview, onPublish, onOpenVideo, onAddVideo }: Props) {
  const { state, toggleLike, toggleSave, removeDislike } = useStore()
  const [dir, setDir] = useState(1)
  const [more, setMore] = useState<DrawerView | null>(null)
  const [reporting, setReporting] = useState<{ sentenceIndex: number; atSec: number } | null>(null)
  const [reportsSent, setReportsSent] = useState(0)
  const [copied, setCopied] = useState(false)
  const [keptOld, setKeptOld] = useState<string | null>(null)
  const time = useRef(0)
  const onTime = useCallback((t: number) => { time.current = t }, [])
  const previewId = preview?.id ?? null
  const lastWheel = useRef(0)
  const touchY = useRef<number | null>(null)

  const list = useMemo(
    () => (preview ? [state.videos.find((v) => v.id === preview.id) ?? preview] : buildFeed(state.videos, scope, state.myCourses)),
    [preview, state.videos, scope, state.myCourses],
  )
  const idx = Math.max(0, list.findIndex((v) => v.id === currentId))
  const video = list[idx]

  const go = useCallback(
    (d: number) => {
      const next = list[idx + d]
      if (!next) return
      setDir(d)
      setCurrentId(next.id)
    },
    [list, idx, setCurrentId],
  )

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (more) return
      if (e.key === 'ArrowDown') (e.preventDefault(), go(1))
      if (e.key === 'ArrowUp') (e.preventDefault(), go(-1))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [go, more])

  const onWheel = (e: React.WheelEvent) => {
    if (more || Math.abs(e.deltaY) < 20) return
    const now = Date.now()
    if (now - lastWheel.current < 600) return
    lastWheel.current = now
    go(e.deltaY > 0 ? 1 : -1)
  }

  const switcher = !previewId && (
    <div className="absolute left-1/2 top-2 z-20 flex -translate-x-1/2 gap-1 rounded-full bg-white/10 p-1 text-sm font-extrabold ring-1 ring-white/15 backdrop-blur-md sm:left-4 sm:top-4 sm:translate-x-0">
      {(['mine', 'all'] as const).map((s) => (
        <button
          key={s}
          onClick={() => setScope(s)}
          aria-pressed={scope === s}
          className={`whitespace-nowrap rounded-full px-3.5 py-1.5 transition ${scope === s ? 'bg-white text-lilac-deep shadow-soft' : 'text-white/70 hover:text-white'}`}
        >
          {s === 'mine' ? `My courses · ${state.myCourses.length}` : 'For you'}
        </button>
      ))}
    </div>
  )

  if (!video) {
    return (
      <div className="relative grid h-full place-items-center px-4 pb-24">
        {switcher}
        <div className="w-full max-w-sm rounded-[32px] bg-paper shadow-soft">
          <EmptyState
            title={scope === 'mine' ? 'No reels for your courses yet' : 'No reels yet'}
            action={<>
              <button onClick={onAddVideo} className={btn('primary')}><Sparkles className="h-4 w-4" /> Make a reel</button>
              {scope === 'mine' && <button onClick={() => setScope('all')} className={btn('ghost')}><Compass className="h-4 w-4" /> See all reels</button>}
            </>}
          >
            Turn your notes into a short video you can watch on the go.
          </EmptyState>
        </div>
      </div>
    )
  }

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
  const railBtn = 'grid h-12 w-12 place-items-center rounded-2xl bg-white/12 text-white ring-1 ring-white/15 backdrop-blur-md transition hover:bg-white/20 active:scale-90 disabled:opacity-30'

  return (
    <div
      className="relative flex h-full items-center justify-center pb-[5.5rem] sm:pb-24"
      onWheel={onWheel}
      onTouchStart={(e) => (touchY.current = e.touches[0].clientY)}
      onTouchEnd={(e) => {
        if (touchY.current === null || more) return
        const dy = e.changedTouches[0].clientY - touchY.current
        touchY.current = null
        if (Math.abs(dy) > 50) go(dy < 0 ? 1 : -1)
      }}
    >
      {switcher}

      {list[idx + 1]?.mediaUrl && <video key={list[idx + 1].id} src={apiUrl(list[idx + 1].mediaUrl!)} preload="auto" muted className="hidden" aria-hidden="true" />}

      {previewId && (
        <div className="absolute inset-x-0 top-2 z-20 flex items-center justify-center gap-2 px-3 text-sm">
          <button onClick={onExitPreview} className="inline-flex items-center gap-1 rounded-full bg-white/12 px-3 py-2 font-bold text-white ring-1 ring-white/15 backdrop-blur-md">
            <ArrowLeft className="h-4 w-4" /> Back
          </button>
          {video.status === 'draft' ? (
            <>
              <span className="rounded-full bg-butter px-3 py-2 font-extrabold text-white">Draft{video.version ? ` · version ${video.version}` : ''} · only you can see this</span>
              <button onClick={() => onPublish(video.id)} className={btn('primary', 'sm')}>
                <Send className="h-4 w-4" /> Post
              </button>
            </>
          ) : (
            <span className="rounded-full bg-white/12 px-3 py-2 font-extrabold text-white ring-1 ring-white/15 backdrop-blur-md">Shared reel</span>
          )}
        </div>
      )}

      {/* On phones the top strip is reserved for the switcher so it never covers the reel's header. */}
      <div className="relative h-full w-full px-2 pt-14 sm:px-0 sm:h-[calc(100%-1.5rem)] sm:w-auto sm:pt-0 sm:aspect-[9/16]">
        <div key={video.id} className={`h-full w-full ${dir > 0 ? 'reel-next' : 'reel-prev'}`}>
          <ReelStage video={video} onTime={onTime} />
        </div>

        <div className="absolute bottom-5 right-4 z-10 flex flex-col items-center gap-3 sm:-right-16 sm:bottom-2">
          <button className={`${railBtn} hidden sm:grid`} onClick={() => go(-1)} disabled={idx === 0} aria-label="Previous reel">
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
          <button className={railBtn} onClick={() => toggleSave(video.id)} aria-label="Save" aria-pressed={saved}>
            <Bookmark key={String(saved)} className={`h-6 w-6 ${saved ? 'pop fill-butter text-butter' : ''}`} />
          </button>
          <button className={railBtn} onClick={() => setMore('series')} aria-label="See more">
            <Layers className="h-6 w-6" />
          </button>
          {video.status === 'published' && (
            <button className={railBtn} onClick={copyLink} aria-label={copied ? 'Link copied' : 'Copy link'}>
              {copied ? <Check className="h-6 w-6" /> : <Link2 className="h-6 w-6" />}
            </button>
          )}
          <button className={`${railBtn} hidden sm:grid`} onClick={() => go(1)} disabled={idx === list.length - 1} aria-label="Next reel">
            <ChevronDown className="h-5 w-5" />
          </button>
        </div>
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
