import type { ReactNode } from 'react'
import type { Video } from '../types'
import { hookLabel, totalDuration } from '../lib/engine'
import { ReelHeader } from './ReelStage'

/** 9:16 thumbnail used in search results and the profile grids. */
export function ReelCard({ video, onOpen, footer }: { video: Video; onOpen: () => void; footer?: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <button
        onClick={onOpen}
        className="relative flex aspect-[9/16] w-full flex-col overflow-hidden rounded-lg bg-canvas text-left ring-1 ring-line transition hover:ring-accent/60"
      >
        <ReelHeader video={video} compact />
        <div className="mt-auto flex items-center justify-between px-3 pb-3 font-mono text-[10px] text-slate-400">
          <span className="rounded bg-white/5 px-1.5 py-0.5 text-slate-200">{video.courseCode}</span>
          <span>{Math.round(totalDuration(video))}s</span>
        </div>
        <div className="absolute inset-x-3 top-1/2 -translate-y-1/2 text-center font-mono text-[10px] text-slate-600">
          {hookLabel(video.hookStyle)}
        </div>
        {video.status === 'draft' && (
          <span className="absolute right-2 top-2 rounded bg-amber-400/15 px-1.5 py-0.5 font-mono text-[9px] uppercase text-amber-300">
            Draft
          </span>
        )}
      </button>
      {footer}
    </div>
  )
}

export function ReelGrid({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">{children}</div>
}
