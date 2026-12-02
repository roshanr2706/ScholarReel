import type { Quiz, ReelScore } from '../types'

/** UBC-style term, matching server/study-lib.ts: YYYYW1 (Sep–Dec), YYYYW2 (Jan–Apr), YYYYS (May–Aug). */
export function termOf(date: Date = new Date()): string {
  const year = date.getFullYear(), month = date.getMonth() + 1
  if (month >= 9) return `${year}W1`
  if (month <= 4) return `${year - 1}W2`
  return `${year}S`
}

export const isoDay = (date: Date = new Date()) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`

/** "2026-12-03" → "Dec 3". */
export const shortDate = (day: string) => new Date(`${day}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })

/** "in 3 days", "today", "tomorrow". */
export function untilDate(day: string): string {
  const days = Math.round((new Date(`${day}T12:00:00`).getTime() - new Date(`${isoDay()}T12:00:00`).getTime()) / 86400000)
  if (days === 0) return 'today'
  if (days === 1) return 'tomorrow'
  return days > 1 ? `in ${days} days` : `${-days} days ago`
}

export function scoreLabel(reel: ReelScore, quiz: Quiz): string {
  if (reel.score !== null) return `${Math.round(reel.score * 100)}% say this is on ${quiz.name}`
  return `Tagged by ${reel.voters}`
}
