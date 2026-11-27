import type { Express, Request, Response } from 'express'
import { randomUUID } from 'node:crypto'
import { z } from 'zod'
import type { Database } from './db.js'
import type { ReportView, Video } from '../src/types.js'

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

const REPORT_SELECT = `SELECT p.*, u.username FROM reports p JOIN users u ON u.id = p.user_id`

export function toReport(row: Record<string, unknown>, viewerId: string): ReportView {
  return {
    id: row.id as string, kind: row.kind as ReportView['kind'],
    ...(row.sentence != null ? { sentence: row.sentence as string, sentenceIndex: Number(row.sentence_index) } : {}),
    ...(row.at_sec != null ? { atSec: Number(row.at_sec) } : {}),
    note: row.note as string, username: row.username as string, mine: row.user_id === viewerId,
    ...(row.reply != null ? { reply: row.reply as string, replyBy: row.reply_by as string } : {}),
    state: row.state as ReportView['state'], ...(row.addressed_in ? { addressedIn: row.addressed_in as string } : {}),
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

export function mountFeedbackRoutes(app: Express, db: Database) {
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
    const input = reportInput.parse(req.body)
    let pin: { sentence_index: number | null; beat_index: number | null; sentence: string | null; at_sec: number | null }
    if (video.origin === 'upload') {
      if (input.atSec === undefined) return fail(res, 400, 'Pick the moment in the video.')
      pin = { sentence_index: null, beat_index: null, sentence: null, at_sec: input.atSec }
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

  app.post('/api/videos/:id/dislike', (req, res) => {
    if (!seen(req)) return fail(res, 404, 'Video not found.')
    db.sql.prepare('DELETE FROM dislikes WHERE user_id=? AND video_id=?').run(req.user!.id, req.params.id)
    res.json({ active: false })
  })
}
