import { X } from 'lucide-react'
import { JOB_STAGES, useStore } from '../store'

/** Jobs that have not produced a draft yet, with their pipeline stage. */
export function JobList() {
  const { state, dismissJob } = useStore()
  const jobs = state.jobs.filter((j) => j.state !== 'draft')
  if (jobs.length === 0) return null

  return (
    <ul className="space-y-2">
      {jobs.map((job) => {
        const stages = job.kind === 'upload' ? (['queued', 'rendering', 'muxing', 'draft'] as const) : JOB_STAGES
        const at = (stages as readonly string[]).indexOf(job.state)
        return (
          <li key={job.id} className="rounded-lg bg-panel p-3 ring-1 ring-line">
            <div className="flex items-center gap-2">
              <span className="rounded bg-white/5 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">{job.courseCode}</span>
              <span className="flex-1 truncate text-sm text-white">{job.title}</span>
              {job.state === 'failed' && (
                <button onClick={() => dismissJob(job.id)} className="text-slate-500 hover:text-white" aria-label="Dismiss">
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
            {job.state === 'failed' ? (
              <p className="mt-2 text-xs text-rose-400">Failed: {job.error}</p>
            ) : (
              <>
                <div className="mt-2 flex gap-1">
                  {stages.slice(0, -1).map((stage, i) => (
                    <div key={stage} className={`h-1 flex-1 rounded-full ${i <= at ? 'bg-accent' : 'bg-slate-800'}`} />
                  ))}
                </div>
                <p className="mt-1.5 font-mono text-[11px] text-slate-400">{job.kind === 'upload' && job.state === 'rendering' ? 'Processing video' : job.kind === 'upload' && job.state === 'muxing' ? 'Creating preview' : job.state}…</p>
              </>
            )}
          </li>
        )
      })}
    </ul>
  )
}
