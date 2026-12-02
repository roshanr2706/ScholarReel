import { useEffect, useState } from 'react'
import { Check, GraduationCap, Plus } from 'lucide-react'
import type { Quiz, Video } from '../types'
import { request } from '../lib/api'
import { shortDate } from '../lib/study'
import { Sheet } from './ReportSheet'
import { btn } from './ui'

/** "Add to a quiz": your upcoming quizzes, each with a toggle for this reel. */
export function QuizTagSheet({ video, onClose, onGoStudy }: { video: Video; onClose: () => void; onGoStudy: () => void }) {
  const [rows, setRows] = useState<{ quiz: Quiz; tagged: boolean }[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    request<{ quiz: Quiz; tagged: boolean }[]>(`/api/study/videos/${video.id}/tags`).then(setRows).catch(err => setError(err.message))
  }, [video.id])
  const toggle = async (quiz: Quiz, tagged: boolean) => {
    setError('')
    try {
      await request(`/api/study/quizzes/${quiz.id}/tags/${video.id}`, { method: tagged ? 'DELETE' : 'PUT' })
      setRows(list => list?.map(r => r.quiz.id === quiz.id ? { ...r, tagged: !tagged } : r) ?? null)
    } catch (err) { setError(err instanceof Error ? err.message : 'That did not work.') }
  }
  return (
    <Sheet title="Add to a quiz" onClose={onClose}>
      <p className="text-[15px] text-soft">Is “{video.title}” on one of your quizzes? Your tag helps classmates find it.</p>
      {error && <p role="alert" className="mt-2 text-sm font-semibold text-rose">{error}</p>}
      {rows === null ? <p className="mt-3 text-sm text-soft">Loading…</p> : rows.length === 0 ? (
        <div className="mt-4">
          <p className="text-sm font-semibold text-ink">You aren’t studying for anything yet.</p>
          <button type="button" className={`${btn('primary')} mt-3`} onClick={onGoStudy}><GraduationCap className="h-4 w-4" /> Pick a quiz</button>
        </div>
      ) : (
        <ul className="mt-3 space-y-2">
          {rows.map(({ quiz, tagged }) => (
            <li key={quiz.id}>
              <button type="button" onClick={() => void toggle(quiz, tagged)} aria-pressed={tagged}
                className={`flex w-full items-center gap-3 rounded-2xl px-4 py-3 text-left ring-2 transition ${tagged ? 'bg-lilac-soft ring-lilac/50' : 'bg-cream ring-line'}`}>
                <span className={`grid h-7 w-7 place-items-center rounded-full ${tagged ? 'bg-lilac text-white' : 'bg-paper text-soft'}`}>
                  {tagged ? <Check className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
                </span>
                <span className="flex-1 font-bold text-ink">{quiz.label}</span>
                <span className="text-sm font-semibold text-soft">{shortDate(quiz.date)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Sheet>
  )
}
