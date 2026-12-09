import type { Beat, FeedScope, HookStyle, Segment, Video } from '../types'
import sayTable from '../../shared/say-table.json'

export const HOOKS: HookStyle[] = ['problem', 'puzzle', 'question', 'analogy', 'surprising_number']
export const SEGMENTS: Segment[] = ['hook', 'concept', 'walkthrough', 'takeaway']
export const FADE_OUT_SEC = 1.5

export const hookLabel = (h: HookStyle) => h.replace('_', ' ')

/** One sentence per TTS clip and per animation beat. */
export function sentences(text: string): string[] {
  return text
    .split(/(?<=[.?!])\s+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

/** What the TTS engine is given instead of the on-screen notation. */
export function applySayTable(sentence: string): string {
  let result = sentence
    .replace(/0x([0-9a-fA-F]+)/g, (_, hex: string) =>
      'hex ' + (hex.length > 2 && hex.length % 2 === 0 ? hex.match(/../g)!.join(' ') : hex),
    )
    .replace(/%([a-z0-9]+)/g, (_, reg: string) => 'register ' + reg.toUpperCase().split('').join(' '))
  for (const table of [sayTable.instructions, sayTable.words]) {
    for (const [word, replacement] of Object.entries(table)) result = result.replace(new RegExp(`\\b${word}\\b`, 'g'), () => replacement)
  }
  return result
}

export function totalDuration(video: Video): number {
  if (video.durationSec !== undefined) return video.durationSec
  return video.beats.reduce((sum, b) => sum + b.durationSec, 0) + FADE_OUT_SEC
}

/** Index of the beat playing at time t, or -1 during the closing fade. */
export function beatIndexAt(video: Video, t: number): number {
  let start = 0
  for (let i = 0; i < video.beats.length; i++) {
    start += video.beats[i].durationSec
    if (t < start) return i
  }
  return -1
}

/** Index into video.sayRows of the sentence spoken at time t (the last one during the fade). */
export function sentenceIndexAt(video: Video, t: number): number {
  const rows = video.sayRows ?? []
  let start = 0
  for (let i = 0; i < rows.length; i++) {
    start += rows[i].durationSec
    if (t < start) return i
  }
  return Math.max(0, rows.length - 1)
}

/** Plain-words view of a spoken string: `[term](/phonemes/)` becomes `term (phonemes)`. */
export function describeSay(say: string): string {
  return say.replace(/\[([^\]]+)\]\(\/([^/)]+)\/\)/g, '$1 ($2)')
}

export interface SayRow {
  segment: Segment
  beatIndex: number
  sentence: string
  say: string
  durationSec: number
  pacing: number
}

/** One row per sentence; a beat's duration is shared out by sentence length. */
export function sayRows(video: Video): SayRow[] {
  if (video.sayRows) return video.sayRows
  return video.beats.flatMap((beat, beatIndex) => {
    const parts = sentences(beat.narration)
    const chars = parts.reduce((n, s) => n + s.length, 0) || 1
    return parts.map((sentence) => ({
      segment: beat.segment,
      beatIndex,
      sentence,
      say: applySayTable(sentence),
      durationSec: (beat.durationSec * sentence.length) / chars,
      pacing: beat.pacing,
    }))
  })
}

export const pacingHealthy = (p: number) => p >= 0.9 && p <= 1.4

/** Next hook in the rotation after the most recent one used. */
export function selectNextHookStyle(previous: HookStyle[]): HookStyle {
  if (previous.length === 0) return HOOKS[0]
  return HOOKS[(HOOKS.indexOf(previous[previous.length - 1]) + 1) % HOOKS.length]
}

/** Reorder so no two adjacent reels share a hook style, where possible. */
export function orderByHook(videos: Video[]): Video[] {
  const groups = new Map<HookStyle, Video[]>()
  for (const video of videos) groups.set(video.hookStyle, [...(groups.get(video.hookStyle) || []), video])
  const out: Video[] = []
  while (out.length < videos.length) {
    const last = out[out.length - 1]?.hookStyle
    const available = [...groups.entries()].filter(([, list]) => list.length)
    const candidates = available.filter(([hook]) => hook !== last)
    const [, list] = (candidates.length ? candidates : available).sort((a, b) => b[1].length - a[1].length)[0]
    out.push(list.shift()!)
  }
  return out
}

export function buildFeed(videos: Video[], scope: FeedScope, myCourses: string[]): Video[] {
  const published = videos.filter((v) => v.status === 'published')
  return orderByHook(scope === 'mine' ? published.filter((v) => myCourses.includes(v.courseCode)) : published)
}

const squash = (s: string) => s.toLowerCase().replace(/\s+/g, '')

/**
 * "cpsc213" / "CPSC 213" → "CPSC 213"; returns null if it is not a course code. Numbers have 3 or 4 digits, then
 * optionally a letter and up to 2 more letters or digits, so other universities' codes fit too ("COMP 1405", "CSC 108H1").
 */
export const COURSE_NUMBER = /^\d{3,4}(?:[A-Za-z][A-Za-z0-9]{0,2})?$/
export function normalizeCourseCode(input: string): string | null {
  const m = input.trim().match(/^([A-Za-z]{2,5})[\s-]*(\d{3,4}(?:[A-Za-z][A-Za-z0-9]{0,2})?)$/)
  return m ? `${m[1].toUpperCase()} ${m[2].toUpperCase()}` : null
}

/** courseTitles lets "computer systems" find CPSC 213's reels. */
export function searchVideos(videos: Video[], query: string, courseCode: string | null, courseTitles?: Map<string, string>): Video[] {
  const q = squash(query)
  return videos.filter((v) => {
    if (v.status !== 'published') return false
    if (courseCode && v.courseCode !== courseCode) return false
    if (!q) return true
    return [v.courseCode, courseTitles?.get(v.courseCode) ?? '', v.title, v.series, ...v.topics].some((field) => squash(field).includes(q))
  })
}

const estimateDuration = (text: string) => {
  const words = text.split(/\s+/).filter(Boolean).length
  return Math.round((words / 2 + 0.8) * 10) / 10
}

export function makeBeat(segment: Segment, narration: string, primitive: string, pacing = 1): Beat {
  return { segment, narration, primitive, durationSec: estimateDuration(narration), pacing }
}

/** The profile shelf: this person's own drafts and posted reels, and every published reel they saved. */
export function shelf(videos: Video[], saved: string[]) {
  const published = videos.filter((v) => v.status === 'published')
  return { drafts: videos.filter((v) => v.status === 'draft' && v.mine), posted: published.filter((v) => v.mine),
    saved: published.filter((v) => saved.includes(v.id)) }
}
