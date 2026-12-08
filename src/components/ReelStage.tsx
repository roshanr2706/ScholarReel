import { useEffect, useRef, useState } from 'react'
import { FastForward, Lock, Play, Volume2, VolumeX } from 'lucide-react'
import type { Video } from '../types'
import { beatIndexAt, sentences, totalDuration } from '../lib/engine'
import { apiUrl } from '../lib/api'
import { justUnlocked, soundBlocked, useSound } from '../lib/sound'

/** Static 9:16 header in the format standard: series label, serif title, rule. */
export function ReelHeader({ video, compact = false }: { video: Video; compact?: boolean }) {
  return (
    <div className={compact ? 'px-3 pt-3' : 'px-[7%] pt-[9%]'}>
      <div className={`font-serif uppercase tracking-[0.18em] text-slate-400 ${compact ? 'text-[9px]' : 'text-xs sm:text-sm'}`}>
        {video.series} {video.episode} / {video.total}
      </div>
      <div className={`font-serif text-white leading-tight ${compact ? 'mt-0.5 text-base' : 'mt-1 text-3xl sm:text-4xl'}`}>
        {video.title}
      </div>
      <div className={`h-px bg-gradient-to-r from-accent/70 to-slate-700 ${compact ? 'mt-1.5' : 'mt-3'}`} />
    </div>
  )
}

/**
 * The 9:16 frame. Plays media/<id>.mp4 when it exists; otherwise shows a
 * timeline preview (header, current sentence, progress bar) driven by a clock.
 */
export function ReelStage({ video, onTime }: { video: Video; onTime?: (t: number) => void }) {
  const total = totalDuration(video)
  const ref = useRef<HTMLVideoElement>(null)
  const [hasMp4, setHasMp4] = useState(true)
  const [playing, setPlaying] = useState(true)
  const sound = useSound()
  const [t, setT] = useState(0)
  // Hold the right side for 2x; while holding, drag down to keep it. Tap the pill to go back to 1x.
  const [fast, setFast] = useState<'off' | 'held' | 'locked'>('off')
  const rate = fast === 'off' ? 1 : 2
  const hold = useRef<{ timer: number; x: number; y: number; active: boolean } | null>(null)
  const skipClick = useRef(false)
  useEffect(() => { if (ref.current) ref.current.playbackRate = rate }, [rate, hasMp4])

  // Start with sound when allowed. A browser that won't start sound before a tap gets a muted start instead.
  useEffect(() => {
    const el = ref.current
    if (!el || !hasMp4) return
    el.muted = sound.muted
    void el.play().catch((error: unknown) => {
      if ((error as { name?: string })?.name !== 'NotAllowedError' || el.muted) return
      soundBlocked()
      el.muted = true
      void el.play().catch(() => {})
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasMp4, video.id])
  // Later changes (the mute button, or the tap that lets sound through) apply to the playing reel.
  useEffect(() => { if (ref.current) ref.current.muted = sound.muted }, [sound.muted])

  // Clock for the timeline preview.
  useEffect(() => {
    if (hasMp4 || !playing || video.mediaUrl || video.measured) return
    let last = performance.now()
    let raf = requestAnimationFrame(function tick(now) {
      const dt = ((now - last) / 1000) * rate
      last = now
      setT((prev) => (prev + dt >= total ? 0 : prev + dt))
      raf = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(raf)
  }, [hasMp4, playing, total, video.mediaUrl, video.measured, rate])

  const HOLD_MS = 350, LOCK_DRAG_PX = 60
  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    skipClick.current = false
    if (!e.isPrimary || e.button !== 0) return
    const box = e.currentTarget.getBoundingClientRect()
    if (e.clientX < box.left + box.width * 0.6) return
    const start = { x: e.clientX, y: e.clientY, active: false, timer: 0 }
    start.timer = window.setTimeout(() => {
      start.active = true
      setFast(f => (f === 'locked' ? f : 'held'))
    }, HOLD_MS)
    hold.current = start
  }
  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const h = hold.current
    if (!h) return
    if (!h.active) {
      // Moving before the hold kicks in is a swipe, not a hold.
      if (Math.hypot(e.clientX - h.x, e.clientY - h.y) > 10) { clearTimeout(h.timer); hold.current = null }
      return
    }
    if (e.clientY - h.y > LOCK_DRAG_PX) setFast('locked')
  }
  const endHold = () => {
    const h = hold.current
    hold.current = null
    if (!h) return
    clearTimeout(h.timer)
    if (!h.active) return
    skipClick.current = true
    setFast(f => (f === 'locked' ? f : 'off'))
  }

  const togglePlay = () => {
    if (skipClick.current) { skipClick.current = false; return }
    if (justUnlocked()) return  // that tap turned the sound on; keep playing
    const el = ref.current
    if (hasMp4 && el) {
      if (el.paused) void el.play().catch(() => {})
      else el.pause()
    } else {
      setPlaying((p) => !p)
    }
  }

  useEffect(() => { onTime?.(t) }, [t, onTime])

  const beatIndex = beatIndexAt(video, t)
  const beat = beatIndex >= 0 ? video.beats[beatIndex] : null

  // Which sentence of the current beat is being spoken.
  let caption = ''
  if (beat) {
    const beatStart = video.beats.slice(0, beatIndex).reduce((s, b) => s + b.durationSec, 0)
    const parts = sentences(beat.narration)
    const chars = parts.reduce((n, s) => n + s.length, 0) || 1
    let acc = 0
    const frac = (t - beatStart) / beat.durationSec
    caption = parts.find((s) => (acc += s.length / chars) >= frac) ?? parts[parts.length - 1] ?? ''
  }

  return (
    <div
      className="relative h-full w-full cursor-pointer touch-none select-none overflow-hidden rounded-[28px] bg-canvas shadow-[0_20px_60px_-20px_rgb(0_0_0/0.6)] ring-1 ring-white/10"
      onClick={togglePlay}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={endHold}
      onPointerCancel={endHold}
      onContextMenu={(e) => e.preventDefault()}
      // A hold (and its drag down) must not also swipe to another reel.
      onTouchMove={(e) => { if (hold.current?.active) e.stopPropagation() }}
      onTouchEnd={(e) => { if (hold.current?.active || skipClick.current) e.stopPropagation() }}
      role="button"
      aria-label={playing ? 'Pause' : 'Play'}
    >
      {hasMp4 ? (
        <video
          ref={ref}
          src={apiUrl(video.mediaUrl || `/media/${video.id}.mp4`)}
          poster={video.posterUrl ? apiUrl(video.posterUrl) : undefined}
          className="h-full w-full object-contain"
          loop
          playsInline
          muted
          onError={() => setHasMp4(false)}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onTimeUpdate={(e) => setT(e.currentTarget.currentTime)}
        />
      ) : video.mediaUrl || video.measured ? (
        <p role="alert" className="grid h-full place-items-center px-6 text-center text-sm font-semibold text-peach">This video didn’t load. Check your connection and try again.</p>
      ) : (
        <div className={`flex h-full flex-col transition-opacity duration-700 ${beat ? 'opacity-100' : 'opacity-0'}`}>
          <ReelHeader video={video} />
          <div className="flex flex-1 flex-col justify-center gap-6 px-[7%]">
            <div className="rounded-lg border border-dashed border-line px-4 py-8 text-center">
              <div className="font-mono text-sm text-accent">{beat?.primitive ?? ''}()</div>
              <div className="mt-1 text-xs text-slate-500">Not rendered yet — timeline preview</div>
            </div>
            <div className="min-h-[5.5rem]">
              <div className="font-mono text-[10px] uppercase tracking-widest text-slate-500">{beat?.segment}</div>
              <p className="mt-1 font-serif text-lg leading-snug text-slate-100 sm:text-xl">{caption}</p>
            </div>
          </div>
          <div className="h-10" />
        </div>
      )}

      {fast !== 'off' && (
        <button
          type="button"
          className="absolute left-1/2 top-3 z-10 inline-flex -translate-x-1/2 items-center gap-1.5 rounded-full bg-black/55 px-3 py-1.5 text-sm font-extrabold text-white ring-1 ring-white/20 backdrop-blur-md"
          onPointerDown={(e) => e.stopPropagation()}
          onClick={(e) => { e.stopPropagation(); setFast('off') }}
          aria-label={fast === 'locked' ? 'Playing at 2x. Tap to go back to normal speed' : 'Playing at 2x'}
        >
          {fast === 'locked' ? <Lock className="h-3.5 w-3.5" /> : <FastForward className="h-3.5 w-3.5 fill-white" />}
          2×{fast === 'locked' ? ' locked' : ' · drag down to lock'}
        </button>
      )}

      {!playing && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center bg-black/30">
          <div className="grid h-16 w-16 place-items-center rounded-full bg-white/90 shadow-soft">
            <Play className="h-7 w-7 translate-x-0.5 fill-lilac text-lilac" />
          </div>
        </div>
      )}

      {hasMp4 ? (
        <button
          className={`absolute left-3 top-3 flex h-10 min-w-10 items-center justify-center gap-1.5 rounded-2xl text-white ring-1 ring-white/20 backdrop-blur-md ${sound.waiting ? 'bg-black/55 px-3 text-sm font-extrabold' : 'bg-white/15'}`}
          onClick={(e) => {
            e.stopPropagation()
            if (justUnlocked()) return  // the tap itself let the sound through
            sound.setWanted(!sound.wanted)
          }}
          aria-label={sound.muted ? 'Unmute' : 'Mute'}
        >
          {sound.muted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
          {sound.waiting && 'Tap for sound'}
        </button>
      ) : (
        // The rendered MP4 carries its own progress bar; the preview draws one.
        <div className="absolute inset-x-0 bottom-0 h-1 bg-slate-800">
          <div className="h-full bg-accent" style={{ width: `${Math.min(100, (t / total) * 100)}%` }} />
        </div>
      )}
    </div>
  )
}
