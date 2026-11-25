import { Check, X } from 'lucide-react'
import { useStore } from '../store'
import { jobSteps } from '../lib/labels'
import { Buddy, CourseTag } from './ui'

/** Jobs that have not produced a draft yet, with friendly step names. */
export function JobList() {
  const { state, dismissJob } = useStore()
  const jobs = state.jobs.filter((j) => j.state !== 'draft')
  if (jobs.length === 0) return null

  return (
    <ul className="space-y-2.5" aria-label="Videos being made">
      {jobs.map((job) => {
        const steps = jobSteps(job)
        const at = steps.findIndex(s => s.state === job.state)
        const failed = job.state === 'failed'
        return (
          <li key={job.id} className={`rounded-3xl p-4 shadow-soft ring-1 ${failed ? 'bg-rose-soft ring-rose/20' : 'bg-paper ring-line/70'}`}>
            <div className="flex items-center gap-3">
              <Buddy size={40} mood={failed ? 'sleepy' : 'wow'} className={failed ? '' : 'bob'} />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2"><CourseTag code={job.courseCode} /></div>
                <p className="mt-0.5 truncate font-display text-[15px] font-semibold text-ink">{job.title}</p>
              </div>
              {failed && (
                <button onClick={() => dismissJob(job.id)} className="grid h-8 w-8 place-items-center rounded-full text-rose hover:bg-rose/10" aria-label="Dismiss">
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
            {failed ? (
              <p className="mt-2 text-sm font-semibold text-rose">That one didn’t work out: {job.error}</p>
            ) : (
              <>
                <div className="mt-3 flex gap-1.5">
                  {steps.map((s, i) => (
                    <div key={s.state} className={`relative h-2 flex-1 overflow-hidden rounded-full ${i < at ? 'bg-mint' : i === at ? 'bg-lilac' : 'bg-line'}`}>
                      {i === at && <div className="shimmer absolute inset-0" />}
                    </div>
                  ))}
                </div>
                <p className="mt-2 flex items-center gap-1.5 text-sm font-bold text-lilac-deep">
                  {steps[at]?.label ?? job.state}…
                  <span className="ml-auto text-xs font-semibold text-faint">step {Math.max(1, at + 1)} of {steps.length}</span>
                </p>
                {at > 0 && <p className="mt-0.5 flex items-center gap-1 text-xs font-semibold text-[#25936a]"><Check className="h-3.5 w-3.5" /> {steps[at - 1].label}</p>}
              </>
            )}
          </li>
        )
      })}
    </ul>
  )
}
