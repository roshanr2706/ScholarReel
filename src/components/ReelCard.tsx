import type { ReactNode } from 'react'
import { Play } from 'lucide-react'
import type { Video } from '../types'
import { totalDuration } from '../lib/engine'
import { hookInfo } from '../lib/labels'
import { apiUrl } from '../lib/api'
import { CourseTag, TONES, courseTone } from './ui'

/** 9:16 thumbnail used in search results and the library grids. */
export function ReelCard({ video, onOpen, footer }: { video: Video; onOpen: () => void; footer?: ReactNode }) {
  const tone = TONES[courseTone(video.courseCode)]
  const hook = hookInfo(video.hookStyle)
  return (
    <div className="flex flex-col gap-2">
      <button
        onClick={onOpen}
        aria-label={`Play ${video.title}`}
        className="group relative aspect-[9/16] w-full overflow-hidden rounded-3xl bg-stage text-left shadow-soft ring-1 ring-line/70 transition active:scale-[0.98] hover:-translate-y-0.5"
      >
        {video.posterUrl ? (
          <img src={apiUrl(video.posterUrl)} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-cover" />
        ) : (
          <div className={`absolute inset-0 ${tone.soft}`}>
            <hook.icon className={`absolute left-1/2 top-[38%] h-10 w-10 -translate-x-1/2 ${tone.text} opacity-60`} />
          </div>
        )}
        <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-[#1a1730]/90 via-[#1a1730]/50 to-transparent p-3 pt-10">
          <p className="line-clamp-2 font-display text-[15px] font-semibold leading-snug text-white">{video.title}</p>
          <div className="mt-1.5 flex items-center justify-between gap-1">
            <CourseTag code={video.courseCode} className="!text-[10px]" />
            <span className="text-[11px] font-bold text-white/80">{Math.round(totalDuration(video))}s</span>
          </div>
        </div>
        <span className="absolute left-1/2 top-1/2 grid h-11 w-11 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-white/85 text-lilac-deep opacity-0 shadow-soft transition group-hover:opacity-100">
          <Play className="h-5 w-5 translate-x-0.5 fill-current" />
        </span>
        {video.status === 'draft' && (
          <span className="absolute right-2 top-2 rounded-full bg-butter px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide text-white shadow-soft">Draft</span>
        )}
      </button>
      {footer}
    </div>
  )
}

export function ReelGrid({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">{children}</div>
}
