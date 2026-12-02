/** Pure helpers for Study For: terms, quiz names, scores, the content rule and adjacency. */

/** UBC-style term: YYYYW1 (Sep–Dec), YYYYW2 (Jan–Apr, the year the session started), YYYYS (May–Aug). */
export function termOf(date: Date = new Date()): string {
  const year = date.getFullYear(), month = date.getMonth() + 1
  if (month >= 9) return `${year}W1`
  if (month <= 4) return `${year - 1}W2`
  return `${year}S`
}

/** Sort key so terms compare in time order: 2026W1 < 2026W2 < 2027S < 2027W1. */
export function termOrder(term: string): number {
  const m = /^(\d{4})(W1|W2|S)$/.exec(term)
  if (!m) return 0
  return Number(m[1]) * 3 + { W1: 0, W2: 1, S: 2 }[m[2] as 'W1' | 'W2' | 'S'] + (m[2] === 'S' ? -3 : 0)
}
export const TERM = /^\d{4}(W1|W2|S)$/

const WORDS: [RegExp, string][] = [[/^(q|quiz)$/, 'Quiz'], [/^(mt|midterm|mid)$/, 'Midterm'], [/^(final|finals)$/, 'Final']]

/** "Q4", "quiz4" → "Quiz 4"; "mt1" → "Midterm 1"; "final exam" → "Final"; anything else trimmed and title-cased. */
export function normalizeQuizName(raw: string): string {
  let text = raw.trim().replace(/\s+/g, ' ').replace(/([a-z])(\d)/gi, '$1 $2')
  if (/^final exam$/i.test(text)) text = 'final'
  return text.split(' ').filter(Boolean).map(word => {
    const lower = word.toLowerCase()
    for (const [pattern, name] of WORDS) if (pattern.test(lower)) return name
    return /^\d/.test(word) ? word.toUpperCase() : lower[0].toUpperCase() + lower.slice(1)
  }).join(' ').slice(0, 40)
}
export const quizKey = (name: string) => name.toLowerCase().replace(/\s+/g, '')
export const topicKey = (topic: string) => topic.trim().toLowerCase().replace(/\s+/g, ' ')

export function editDistance(a: string, b: string): number {
  const row = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    let previous = row[0]
    row[0] = i
    for (let j = 1; j <= b.length; j++) {
      const kept = row[j]
      row[j] = Math.min(row[j] + 1, row[j - 1] + 1, previous + (a[i - 1] === b[j - 1] ? 0 : 1))
      previous = kept
    }
  }
  return row[b.length]
}

const numberIn = (name: string) => /(\d+)\s*$/.exec(name)?.[1]

/** An existing quiz the new name probably means: same number with another word, or a small typo. Different numbers never match. */
export function nearDuplicate<T extends { name: string }>(name: string, existing: T[]): T | undefined {
  const key = quizKey(name), number = numberIn(name)
  for (const quiz of existing) {
    if (quizKey(quiz.name) === key) return quiz
    const other = numberIn(quiz.name)
    if (number && other && number !== other) continue
    if (number && other === number) return quiz
    if (editDistance(key, quizKey(quiz.name)) <= 2) return quiz
  }
}

/** Most common date vote; the earliest wins a tie. Dates are YYYY-MM-DD so they sort as strings. */
export function winningDate(votes: string[]): string | null {
  const counts = new Map<string, number>()
  for (const vote of votes) counts.set(vote, (counts.get(vote) ?? 0) + 1)
  return [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0]?.[0] ?? null
}

export const SCORE_MIN_MEMBERS = 6
/** Share of people studying the quiz who connected the reel to it; null until more than 5 people study it. */
export function scoreOf(voters: number, members: number): number | null {
  if (members < SCORE_MIN_MEMBERS) return null
  return Math.min(1, voters / Math.max(members, voters))
}

/** The worker's generic-content rule (worker/engine.py), plus quiz names such as "Quiz 4". */
const FORBIDDEN = /\b[A-Z]{2,5}\s*\d{3}[A-Z]?\b/
const FORBIDDEN_WORDS = /\blecture\s*\d+|\bslide\s*\d+|\bexams?\b|\bmidterm\w*|\bfinal\s+exam|\bprofessor\b|\bquiz\s*\d+/i
export const breaksContentRule = (text: string) => FORBIDDEN.test(text) || FORBIDDEN_WORDS.test(text)

const department = (code: string) => code.split(' ')[0]

/**
 * Courses next to the person's interests: courses other people who share an interest also follow, by overlap,
 * then same-department courses, up to `limit` in all.
 */
export function adjacentCourses(interests: string[], others: string[][], allCourses: string[], limit = 5): string[] {
  if (!interests.length) return []
  const mine = new Set(interests), score = new Map<string, number>()
  for (const theirs of others) {
    const shared = theirs.filter(code => mine.has(code)).length
    if (!shared) continue
    for (const code of theirs) if (!mine.has(code)) score.set(code, (score.get(code) ?? 0) + shared)
  }
  const out = [...score].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([code]) => code).slice(0, limit)
  const departments = new Set(interests.map(department))
  for (const code of allCourses) {
    if (out.length >= limit) break
    if (!mine.has(code) && !out.includes(code) && departments.has(department(code))) out.push(code)
  }
  return out
}

/** YYYY-MM-DD for a local date. */
export const isoDay = (date: Date = new Date()) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
