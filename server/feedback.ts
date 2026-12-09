import type { Express, Request, Response } from 'express'
import { randomUUID } from 'node:crypto'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import type { User } from './auth.js'
import { toPreview, type FixInput, type FixPreview, type PlanFixes } from './fix-preview.js'
import { z } from 'zod'
import type { Database } from './db.js'
import type { Job, ReportView, Video } from '../src/types.js'
import { requestsOf } from './admin.js'
import { regenInput } from './app.js'
import { userById } from './auth.js'

export const REPORT_KINDS = ['wrong_fact', 'confusing', 'mispronounced', 'visual'] as const

export function feedbackThreshold(db: Database): number { return db.feedbackThreshold() }

export function setConfig(db: Database, key: string, value: string) {
  db.sql.prepare('INSERT INTO app_config VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value').run(key, value)
}

/** Different people (never the author) with open or closed reports, not counting mispronunciations. */
export function reporterCount(db: Database, videoId: string): number {
  return Number(db.sql.prepare(`SELECT COUNT(DISTINCT p.user_id) n FROM reports p JOIN videos v ON v.id = p.video_id
    WHERE p.video_id=? AND p.kind != 'mispronounced' AND p.state IN ('open','closed') AND p.user_id IS NOT v.owner_id`)
    .get(videoId)!.n)
}

const DAY_MS = 24 * 3600 * 1000
export const PREVIEWS_PER_DAY = 3

/** Why this person can't regenerate this reel right now, or null when they can. */
export function regenBlock(db: Database, videoId: string, viewer: User): { status: number; error: string } | null {
  const row = db.sql.prepare('SELECT owner_id, replaced_by, metadata FROM videos WHERE id=? AND removed_at IS NULL').get(videoId)
  if (!row) return { status: 404, error: 'Video not found.' }
  if (row.owner_id !== viewer.id) return { status: 403, error: 'Only the author can do that.' }
  if (JSON.parse(row.metadata as string).origin === 'upload') return { status: 409, error: "Uploaded videos can't be regenerated." }
  if (row.replaced_by) return { status: 409, error: 'This reel already has a newer version.' }
  const inFlight = db.sql.prepare(`SELECT 1 FROM jobs j LEFT JOIN videos v ON v.id = j.video_id
      WHERE json_extract(j.input,'$.kind')='regenerate' AND json_extract(j.input,'$.sourceVideoId')=? AND j.state != 'failed'
        AND (j.video_id IS NULL OR v.removed_at IS NULL)
    UNION ALL SELECT 1 FROM requests WHERE state='pending' AND json_extract(input,'$.kind')='regenerate'
        AND json_extract(input,'$.sourceVideoId')=? LIMIT 1`).get(videoId, videoId)
  if (inFlight) return { status: 409, error: 'A new version is already on its way.' }
  const threshold = db.feedbackThreshold()
  if (reporterCount(db, videoId) < threshold) return { status: 409, error: `Needs reports from ${threshold} people.` }
  if (!existsSync(join(db.dataDir, 'work', videoId, 'spec.json'))) return { status: 409, error: "This reel's script isn't available to fix." }
  return null
}

/** What the preview reads: the script's beats and every report that counts (not mispronunciations). */
export function fixInputOf(db: Database, video: Video): FixInput {
  const reports = db.sql.prepare(`SELECT id, kind, sentence, beat_index, note, reply FROM reports
    WHERE video_id=? AND kind != 'mispronounced' AND state IN ('open','closed') ORDER BY created_at`).all(video.id)
  return { title: video.title, beats: video.beats.map((beat, index) => ({ index, narration: beat.narration })),
    reports: reports.map(r => ({ id: r.id as string, kind: r.kind as string, note: r.note as string,
      ...(r.sentence != null ? { sentence: r.sentence as string, beatIndex: Number(r.beat_index) } : {}),
      ...(r.reply != null ? { reply: r.reply as string } : {}) })) }
}

const REPORT_SELECT = `SELECT p.*, u.username, json_extract(av.metadata, '$.version') AS addressed_version FROM reports p
  JOIN users u ON u.id = p.user_id LEFT JOIN videos av ON av.id = p.addressed_in`

export function toReport(row: Record<string, unknown>, viewerId: string): ReportView {
  return {
    id: row.id as string, kind: row.kind as ReportView['kind'],
    ...(row.sentence != null ? { sentence: row.sentence as string, sentenceIndex: Number(row.sentence_index) } : {}),
    ...(row.at_sec != null ? { atSec: Number(row.at_sec) } : {}),
    note: row.note as string, username: row.username as string, mine: row.user_id === viewerId,
    ...(row.reply != null ? { reply: row.reply as string, replyBy: row.reply_by as string } : {}),
    state: row.state as ReportView['state'],
    ...(row.addressed_in ? { addressedIn: row.addressed_in as string, addressedVersion: Number(row.addressed_version) || 2 } : {}),
    createdAt: Number(row.created_at),
  }
}

export function reportById(db: Database, id: string, viewerId: string): ReportView | undefined {
  const row = db.sql.prepare(`${REPORT_SELECT} WHERE p.id=?`).get(id)
  return row ? toReport(row, viewerId) : undefined
}

const note = z.string().trim().max(500).default('')
const reportInput = z.object({
  kind: z.enum(REPORT_KINDS), note, sentenceIndex: z.number().int().min(0).optional(), atSec: z.number().min(0).max(36000).optional(),
}).superRefine((input, ctx) => {
  if ((input.kind === 'wrong_fact' || input.kind === 'confusing') && !input.note)
    ctx.addIssue({ code: 'custom', path: ['note'], message: 'Say what is wrong or confusing.' })
})

const fail = (res: Response, status: number, error: string) => { res.status(status).json({ error }) }

export interface FeedbackOptions {
  planFixes?: PlanFixes
  generation: () => { generationEnabled: boolean; generationReason?: string }
  enqueue: (input: unknown, ownerId: string) => Job | undefined
  mayGenerate: (user: User) => boolean
}

export function mountFeedbackRoutes(app: Express, db: Database, options: FeedbackOptions) {
  db.canRegenerate = (videoId, viewer) => regenBlock(db, videoId, viewer) === null
  const seen = (req: Request) => db.visibleVideo(req.user!, req.params.id as string)

  app.get('/api/videos/:id/reports', (req, res) => {
    if (!seen(req)) return fail(res, 404, 'Video not found.')
    res.json(db.sql.prepare(`${REPORT_SELECT} WHERE p.video_id=? ORDER BY p.created_at DESC, p.rowid DESC`)
      .all(req.params.id).map(row => toReport(row, req.user!.id)))
  })

  app.post('/api/videos/:id/reports', (req, res) => {
    const video: Video | undefined = seen(req)
    if (!video) return fail(res, 404, 'Video not found.')
    if (video.authorId === req.user!.id) return fail(res, 403, "You can't report your own reel.")
    if (video.status !== 'published') return fail(res, 409, 'Only posted reels can be reported.')
    if (video.replacedBy) return fail(res, 409, 'This reel has a newer version. Report problems there.')
    const input = reportInput.parse(req.body)
    let pin: { sentence_index: number | null; beat_index: number | null; sentence: string | null; at_sec: number | null }
    if (!video.sayRows?.length) {  // an upload with no transcript: pin the moment instead of a sentence
      if (input.atSec === undefined) return fail(res, 400, 'Pick the moment in the video.')
      pin = { sentence_index: null, beat_index: null, sentence: null, at_sec: input.atSec }
      // No sentence to pin a unique index on, so one open report per person within 2 seconds. The handler is synchronous
      // up to the insert, so a double tap can't slip between this check and it.
      if (db.sql.prepare("SELECT 1 FROM reports WHERE video_id=? AND user_id=? AND state='open' AND ABS(at_sec-?)<2")
        .get(video.id, req.user!.id, input.atSec)) return fail(res, 409, 'You already reported this moment.')
    } else {
      const row = input.sentenceIndex === undefined ? undefined : video.sayRows?.[input.sentenceIndex]
      if (!row) return fail(res, 400, 'Pick the sentence that has the problem.')
      pin = { sentence_index: input.sentenceIndex!, beat_index: row.beatIndex, sentence: row.sentence, at_sec: null }
    }
    const id = randomUUID(), userId = req.user!.id
    try {
      db.transaction(() => {
        db.sql.prepare(`INSERT INTO reports (id,video_id,user_id,kind,sentence_index,beat_index,sentence,at_sec,note,created_at)
          VALUES (?,?,?,?,?,?,?,?,?,?)`).run(id, video.id, userId, input.kind, pin.sentence_index, pin.beat_index, pin.sentence,
          pin.at_sec, input.note, Date.now())
        if (input.kind !== 'mispronounced') {
          // A report is what makes a dislike; it replaces a like.
          db.sql.prepare('INSERT OR IGNORE INTO dislikes VALUES (?,?)').run(userId, video.id)
          db.sql.prepare("DELETE FROM user_reactions WHERE user_id=? AND video_id=? AND kind='like'").run(userId, video.id)
        }
      })
    } catch (error) {
      if (/UNIQUE/.test(String((error as Error).message))) return fail(res, 409, 'You already reported this sentence.')
      throw error
    }
    res.status(201).json(reportById(db, id, userId))
  })

  app.post('/api/reports/:id/reply', (req, res) => {
    const row = db.sql.prepare('SELECT video_id, reply FROM reports WHERE id=?').get(req.params.id)
    if (!row || !db.visibleVideo(req.user!, row.video_id as string)) return fail(res, 404, 'Report not found.')
    if (db.ownerOf(row.video_id as string) !== req.user!.id) return fail(res, 403, 'Only the author can reply.')
    if (row.reply != null) return fail(res, 409, 'You already replied.')
    const { text } = z.object({ text: z.string().trim().min(1).max(500) }).parse(req.body)
    // Replying closes the report. It still counts toward regeneration, and the dislike stays.
    db.sql.prepare(`UPDATE reports SET reply=?, reply_by=?, closed_at=?, state=CASE WHEN state='open' THEN 'closed' ELSE state END
      WHERE id=?`).run(text, req.user!.username, Date.now(), req.params.id)
    res.json(reportById(db, req.params.id as string, req.user!.id))
  })

  app.post('/api/videos/:id/fix-preview', async (req, res) => {
    const video = seen(req)
    if (!video) return fail(res, 404, 'Video not found.')
    const block = regenBlock(db, video.id, req.user!)
    if (block) return fail(res, block.status, block.error)
    const { generationEnabled, generationReason } = options.generation()
    if (!generationEnabled || !options.planFixes) return fail(res, 503, generationReason || 'Generation is disabled.')
    const recent = Number(db.sql.prepare('SELECT COUNT(*) n FROM fix_previews WHERE video_id=? AND created_at>?').get(video.id, Date.now() - DAY_MS)!.n)
    if (recent >= PREVIEWS_PER_DAY) return fail(res, 429, `You've previewed fixes ${PREVIEWS_PER_DAY} times today. Try again tomorrow.`)
    const input = fixInputOf(db, video)
    // Hold the slot before the slow call, so previews fired at once can't all pass the count. A failure gives it back.
    const id = randomUUID()
    db.sql.prepare("INSERT INTO fix_previews (id,video_id,user_id,result,created_at) VALUES (?,?,?,'',?)").run(id, video.id, req.user!.id, Date.now())
    let result
    try { result = toPreview(await options.planFixes(input), input) }
    catch {
      db.sql.prepare('DELETE FROM fix_previews WHERE id=?').run(id)
      return fail(res, 502, "The fix preview didn't work. Try again.")
    }
    db.sql.prepare('UPDATE fix_previews SET result=? WHERE id=?').run(JSON.stringify(result), id)
    res.json({ id, ...result })
  })

  app.post('/api/videos/:id/regenerate', (req, res) => {
    const video = seen(req)
    if (!video) return fail(res, 404, 'Video not found.')
    const body = z.object({ previewId: z.string(), items: z.array(z.string()).max(50) }).parse(req.body)
    const row = db.sql.prepare("SELECT result FROM fix_previews WHERE id=? AND video_id=? AND user_id=? AND used_at IS NULL AND result != '' AND created_at>?")
      .get(body.previewId, video.id, req.user!.id, Date.now() - DAY_MS)
    if (!row) return fail(res, 404, 'Preview not found.')
    if (!body.items.length) return fail(res, 400, 'Pick at least one change.')
    const preview = JSON.parse(row.result as string) as Omit<FixPreview, 'id'>
    const picked = body.items.map(id => preview.items.find(item => item.id === id))
    if (picked.some(item => !item)) return fail(res, 400, 'That change is not in the preview.')
    const block = regenBlock(db, video.id, req.user!)
    if (block) return fail(res, block.status, block.error)
    const reports = new Map(fixInputOf(db, video).reports.map(r => [r.id, r]))
    const sourceJob = db.sql.prepare('SELECT input FROM jobs WHERE video_id=? ORDER BY created_at LIMIT 1').get(video.id)
    const user = userById(db, req.user!.id)!
    // The course it was made in: a viewer at another university may see it under one of their courses instead.
    const homeCourse = db.sql.prepare('SELECT course_code FROM videos WHERE id=?').get(video.id)!.course_code as string
    const input = regenInput.parse({ kind: 'regenerate', sourceVideoId: video.id, courseCode: homeCourse, courseTitle: '',
      voice: sourceJob ? JSON.parse(sourceJob.input as string).voice : user.settings.voice, hookStyle: video.hookStyle, title: video.title,
      fixes: picked.map(item => ({ action: item!.action, change: item!.change, beats: item!.beats,
        reports: item!.reportIds.flatMap(id => { const r = reports.get(id); return r ? [{ kind: r.kind, sentence: r.sentence, note: r.note, reply: r.reply }] : [] }) })) })
    const direct = options.generation().generationEnabled && options.mayGenerate(user)
    const result = db.transaction(() => {
      db.sql.prepare('UPDATE fix_previews SET used_at=? WHERE id=?').run(Date.now(), body.previewId)
      if (direct) return { job: options.enqueue(input, user.id) }
      const waiting = Number(db.sql.prepare("SELECT COUNT(*) n FROM requests WHERE owner_id=? AND state='pending'").get(user.id)!.n)
      if (waiting >= 5) throw Object.assign(new Error('You already have 5 requests waiting.'), { status: 429 })
      const id = randomUUID()
      db.sql.prepare("INSERT INTO requests (id,owner_id,input,title,state,created_at) VALUES (?,?,?,?,'pending',?)")
        .run(id, user.id, JSON.stringify(input), `Fix: ${video.title}`, Date.now())
      return { request: requestsOf(db, user.id).find(r => r.id === id) }
    })
    res.status(202).json(result)
  })

  app.post('/api/videos/:id/dislike', (req, res) => {
    if (!seen(req)) return fail(res, 404, 'Video not found.')
    db.sql.prepare('DELETE FROM dislikes WHERE user_id=? AND video_id=?').run(req.user!.id, req.params.id)
    res.json({ active: false })
  })
}
