import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Bookmark, ChevronDown, ChevronUp, Heart, Layers } from 'lucide-react'
import type { FeedScope } from '../types'
import { useStore } from '../store'
import { buildFeed } from '../lib/engine'
import { ReelStage } from './ReelStage'
import { SeeMoreDrawer } from './SeeMoreDrawer'
import { apiUrl } from '../lib/api'

interface Props {
  scope: FeedScope
  setScope: (s: FeedScope) => void
  currentId: string | null
  setCurrentId: (id: string) => void
  /** When set, the feed shows only this draft. */
  previewId: string | null
  onExitPreview: () => void
  onPublish: (id: string) => void
  onOpenVideo: (id: string) => void
  onAddVideo: () => void
}

export function Feed({ scope, setScope, currentId, setCurrentId, previewId, onExitPreview, onPublish, onOpenVideo, onAddVideo }: Props) {
  const { state, toggleLike, toggleSave } = useStore()
  const [dir, setDir] = useState(1)
  const [more, setMore] = useState(false)
  const lastWheel = useRef(0)
  const touchY = useRef<number | null>(null)

  const list = useMemo(
    () => (previewId ? state.videos.filter((v) => v.id === previewId) : buildFeed(state.videos, scope, state.myCourses)),
    [previewId, state.videos, scope, state.myCourses],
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
    <div className="absolute left-1/2 top-2 z-20 flex -translate-x-1/2 gap-1 rounded-full bg-black/55 p-1 text-sm backdrop-blur sm:left-4 sm:top-4 sm:translate-x-0">
      {(['mine', 'all'] as const).map((s) => (
        <button
          key={s}
          onClick={() => setScope(s)}
          className={`whitespace-nowrap rounded-full px-3 py-1 ${scope === s ? 'bg-white text-black' : 'text-slate-300'}`}
        >
          {s === 'mine' ? `My Courses (${state.myCourses.length})` : 'For You'}
        </button>
      ))}
    </div>
  )

  if (!video) {
    return (
      <div className="relative grid h-full place-items-center px-6 text-center">
        {switcher}
        <div className="max-w-xs">
          <p className="font-serif text-2xl text-white">No reels for your courses yet</p>
          <p className="mt-2 text-sm text-slate-400">Turn your notes into the first one, or browse everything.</p>
          <div className="mt-4 flex justify-center gap-2">
            <button onClick={onAddVideo} className="rounded-full bg-accent px-4 py-2 text-sm font-medium text-black">
              Add a video
            </button>
            <button onClick={() => setScope('all')} className="rounded-full bg-white/10 px-4 py-2 text-sm text-white">
              For You
            </button>
          </div>
        </div>
      </div>
    )
  }

  const liked = state.liked.includes(video.id)
  const saved = state.saved.includes(video.id)
  const railBtn = 'grid h-11 w-11 place-items-center rounded-full bg-black/45 text-white backdrop-blur transition hover:bg-white/15 disabled:opacity-30 sm:bg-white/10'

  return (
    <div
      className="relative flex h-full items-center justify-center"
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
          <span className="rounded-full bg-amber-400/15 px-3 py-1.5 text-amber-300">Draft preview</span>
          <button
            onClick={() => onPublish(video.id)}
            className="rounded-full bg-accent px-3 py-1.5 font-medium text-black"
          >
            Publish
          </button>
          <button onClick={onExitPreview} className="rounded-full bg-white/10 px-3 py-1.5 text-white">
            Back
          </button>
        </div>
      )}

      {/* On phones the top strip is reserved for the switcher so it never covers the reel's header. */}
      <div className="relative h-full w-full pt-12 sm:h-[calc(100%-1.5rem)] sm:w-auto sm:pt-0 sm:aspect-[9/16]">
        <div key={video.id} className={`h-full w-full ${dir > 0 ? 'reel-next' : 'reel-prev'}`}>
          <ReelStage video={video} />
        </div>

        <div className="absolute bottom-5 right-2 z-10 flex flex-col items-center gap-3 sm:-right-16 sm:bottom-2">
          <button className={`${railBtn} hidden sm:grid`} onClick={() => go(-1)} disabled={idx === 0} aria-label="Previous reel">
            <ChevronUp className="h-5 w-5" />
          </button>
          <div className="flex flex-col items-center">
            <button className={railBtn} onClick={() => toggleLike(video.id)} aria-label="Like" aria-pressed={liked}>
              <Heart className={`h-5 w-5 ${liked ? 'fill-rose-500 text-rose-500' : ''}`} />
            </button>
            <span className="mt-0.5 text-[11px] text-slate-300">{video.likes + (liked ? 1 : 0)}</span>
          </div>
          <button className={railBtn} onClick={() => toggleSave(video.id)} aria-label="Save" aria-pressed={saved}>
            <Bookmark className={`h-5 w-5 ${saved ? 'fill-accent text-accent' : ''}`} />
          </button>
          <button className={railBtn} onClick={() => setMore(true)} aria-label="See more">
            <Layers className="h-5 w-5" />
          </button>
          <button className={`${railBtn} hidden sm:grid`} onClick={() => go(1)} disabled={idx === list.length - 1} aria-label="Next reel">
            <ChevronDown className="h-5 w-5" />
          </button>
        </div>
      </div>

      {more && (
        <SeeMoreDrawer
          video={video}
          onClose={() => setMore(false)}
          onOpenVideo={(id) => {
            setMore(false)
            onOpenVideo(id)
          }}
        />
      )}
    </div>
  )
}
