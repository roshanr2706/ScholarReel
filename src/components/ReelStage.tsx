import { useEffect, useRef, useState } from 'react'
import { Play, Volume2, VolumeX } from 'lucide-react'
import type { Video } from '../types'
import { beatIndexAt, sentences, totalDuration } from '../lib/engine'
import { apiUrl } from '../lib/api'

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
  const [muted, setMuted] = useState(true)
  const [t, setT] = useState(0)

  // Clock for the timeline preview.
  useEffect(() => {
    if (hasMp4 || !playing || video.mediaUrl || video.measured) return
    let last = performance.now()
    let raf = requestAnimationFrame(function tick(now) {
      const dt = (now - last) / 1000
      last = now
      setT((prev) => (prev + dt >= total ? 0 : prev + dt))
      raf = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(raf)
  }, [hasMp4, playing, total, video.mediaUrl, video.measured])

  const togglePlay = () => {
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
      className="relative h-full w-full cursor-pointer select-none overflow-hidden rounded-[28px] bg-canvas shadow-[0_20px_60px_-20px_rgb(0_0_0/0.6)] ring-1 ring-white/10"
      onClick={togglePlay}
      role="button"
      aria-label={playing ? 'Pause' : 'Play'}
    >
      {hasMp4 ? (
        <video
          ref={ref}
          src={apiUrl(video.mediaUrl || `/media/${video.id}.mp4`)}
          poster={video.posterUrl ? apiUrl(video.posterUrl) : undefined}
          className="h-full w-full object-contain"
          autoPlay
          loop
          playsInline
          muted={muted}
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

      {!playing && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center bg-black/30">
          <div className="grid h-16 w-16 place-items-center rounded-full bg-white/90 shadow-soft">
            <Play className="h-7 w-7 translate-x-0.5 fill-lilac text-lilac" />
          </div>
        </div>
      )}

      {hasMp4 ? (
        <button
          className="absolute left-3 top-3 grid h-10 w-10 place-items-center rounded-2xl bg-white/15 text-white ring-1 ring-white/20 backdrop-blur-md"
          onClick={(e) => {
            e.stopPropagation()
            setMuted((m) => !m)
          }}
          aria-label={muted ? 'Unmute' : 'Mute'}
        >
          {muted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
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
