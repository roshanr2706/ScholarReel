import type { Express } from 'express'
import { z } from 'zod'
import type { Database } from './db.js'
import type { Job } from '../src/types.js'
import { endAllSessions, httpError, userById } from './auth.js'
import { requireAdmin } from './auth-routes.js'
import { setConfig, toReport } from './feedback.js'
import { normalizeQuizName, topicKey } from './study-lib.js'
import { quizNameKey } from './study.js'
import { UBC } from '../src/lib/universities.js'
import { recomputeDate, quizRow } from './study.js'

export interface ReelRequest { id: string; title: string; state: 'pending' | 'approved' | 'declined'; reason?: string; createdAt: number }

export function requestsOf(db: Database, userId: string): ReelRequest[] {
  return db.sql.prepare('SELECT id,title,state,reason,created_at FROM requests WHERE owner_id=? ORDER BY created_at DESC').all(userId)
    .map(row => ({ id: row.id as string, title: row.title as string, state: row.state as ReelRequest['state'],
      ...(row.reason ? { reason: row.reason as string } : {}), createdAt: Number(row.created_at) }))
}

/** Admin-only routes: people, requests and removed reels. Link makers live in auth-routes.ts. */
export function mountAdminRoutes(app: Express, db: Database, enqueue: (input: unknown, ownerId: string) => Job | undefined) {
  const admin = requireAdmin(db)

  app.get('/api/admin/users', admin, (_req, res) => {
    const rows = db.sql.prepare(`SELECT u.id, u.username, u.is_admin, u.limits, u.disabled, u.created_at, u.last_active_at,
      (SELECT COUNT(*) FROM videos v WHERE v.owner_id = u.id AND v.removed_at IS NULL) AS reels
      FROM users u ORDER BY u.is_admin DESC, u.created_at`).all()
    res.json(rows.map(row => {
      const perDay = JSON.parse(row.limits as string).generationsPerDay as number | null
      return { id: row.id, username: row.username, isAdmin: !!row.is_admin,
      canGenerate: perDay !== 0, dailyLimit: perDay && perDay > 0 ? perDay : null, disabled: !!row.disabled,
      createdAt: Number(row.created_at), lastActiveAt: row.last_active_at == null ? null : Number(row.last_active_at),
      reelCount: Number(row.reels) }
    }))
  })

  app.patch('/api/admin/users/:id', admin, (req, res) => {
    // dailyLimit: reels a person may start per day (null = no limit); people over it send requests instead.
    const input = z.object({ canGenerate: z.boolean().optional(), dailyLimit: z.number().int().min(1).max(100).nullable().optional(),
      disabled: z.boolean().optional() }).strict().parse(req.body)
    const target = userById(db, req.params.id as string)
    if (!target) { res.status(404).json({ error: 'User not found.' }); return }
    if (target.isAdmin && (input.disabled === true || input.canGenerate === false))
      throw httpError(400, "The admin account can't be disabled or lose generation.")
    if (target.isAdmin && input.dailyLimit != null) throw httpError(400, 'The admin account has no daily limit.')
    const limits = target.limits as { generationsPerDay: number | null; offLimit?: number }
    const current = limits.generationsPerDay
    const generating = input.canGenerate ?? current !== 0
    if (input.dailyLimit !== undefined && !generating) throw httpError(400, 'Turn generation on before setting a daily limit.')
    // Switching generation off remembers the person's limit (offLimit) so switching it back on restores it.
    const had = current && current > 0 ? current : current === 0 ? limits.offLimit ?? null : null
    const perDay = input.dailyLimit !== undefined ? input.dailyLimit : had
    const next = generating ? { generationsPerDay: perDay } : { generationsPerDay: 0, ...(perDay ? { offLimit: perDay } : {}) }
    db.transaction(() => {
      if (input.canGenerate !== undefined || input.dailyLimit !== undefined)
        db.sql.prepare('UPDATE users SET limits=? WHERE id=?').run(JSON.stringify(next), target.id)
      if (input.disabled !== undefined) {
        db.sql.prepare('UPDATE users SET disabled=? WHERE id=?').run(input.disabled ? 1 : 0, target.id)
        if (input.disabled) endAllSessions(db, target.id)
      }
    })
    res.json({ ok: true })
  })

  app.get('/api/admin/users/:id/videos', admin, (req, res) => {
    if (!userById(db, req.params.id as string)) throw httpError(404, 'User not found.')
    res.json(db.videosBy(req.user!, req.params.id as string))
  })

  app.get('/api/admin/requests', admin, (req, res) => {
    const state = z.enum(['pending', 'approved', 'declined']).default('pending').parse(req.query.state)
    const rows = db.sql.prepare(`SELECT r.*, u.username, q.course_code || ' · ' || q.name AS quiz_label FROM requests r
      JOIN users u ON u.id = r.owner_id LEFT JOIN quizzes q ON q.id = r.quiz_id
      WHERE r.state=? ORDER BY r.created_at`).all(state)
    // Requests for the same quiz topic are grouped so the admin sees how many people want it.
    const group = (row: Record<string, unknown>) => row.quiz_id && row.topic ? `${row.quiz_id}|${topicKey(row.topic as string)}` : `#${row.id}`
    const wants = new Map<string, number>()
    for (const row of rows) wants.set(group(row), (wants.get(group(row)) ?? 0) + 1)
    res.json(rows.map(row => {
      const input = JSON.parse(row.input as string)
      const regen = input.kind === 'regenerate'
      return { id: row.id, title: row.title, state: row.state, username: row.username, courseCode: input.courseCode,
        kind: regen ? 'regenerate' : 'new', quizLabel: (row.quiz_label as string | null) ?? undefined,
        topic: (row.topic as string | null) ?? undefined, wantCount: wants.get(group(row)) ?? 1,
        notesPreview: regen ? (input.fixes as { action: string; change: string }[]).map(f => `${f.action === 'fix' ? 'Fix' : 'Clarify'}: ${f.change}`).join('\n')
          : String(input.rawNotes).slice(0, 300), createdAt: Number(row.created_at) }
    }))
  })

  const pendingRequest = (id: string) => {
    const row = db.sql.prepare('SELECT * FROM requests WHERE id=?').get(id)
    if (!row) throw httpError(404, 'Request not found.')
    if (row.state !== 'pending') throw httpError(409, 'This request was already handled.')
    return row
  }

  app.post('/api/admin/requests/:id/approve', admin, (req, res) => {
    const job = db.transaction(() => {
      const row = pendingRequest(req.params.id as string)
      const input = JSON.parse(row.input as string)
      if (input.kind === 'regenerate' && !db.sql.prepare('SELECT 1 FROM videos WHERE id=? AND removed_at IS NULL AND replaced_by IS NULL').get(input.sourceVideoId))
        throw httpError(409, 'The reel this fixes was removed or already has a newer version.')
      const job = enqueue(JSON.parse(row.input as string), row.owner_id as string)!
      db.sql.prepare("UPDATE requests SET state='approved', job_id=?, decided_at=? WHERE id=?").run(job.id, Date.now(), row.id as string)
      // Everyone else waiting on the same quiz topic sees this reel being made.
      if (row.quiz_id && row.topic) for (const other of db.sql.prepare("SELECT id, topic FROM requests WHERE state='pending' AND quiz_id=?").all(row.quiz_id as string))
        if (topicKey(other.topic as string ?? '') === topicKey(row.topic as string))
          db.sql.prepare("UPDATE requests SET state='approved', job_id=?, decided_at=? WHERE id=?").run(job.id, Date.now(), other.id as string)
      return job
    })
    res.json({ ok: true, job })
  })

  app.post('/api/admin/requests/:id/decline', admin, (req, res) => {
    const { reason } = z.object({ reason: z.string().trim().max(200).default('') }).parse(req.body ?? {})
    db.transaction(() => {
      const row = pendingRequest(req.params.id as string)
      db.sql.prepare("UPDATE requests SET state='declined', reason=?, decided_at=? WHERE id=?").run(reason || null, Date.now(), row.id)
    })
    res.json({ ok: true })
  })

  app.get('/api/admin/removed', admin, (req, res) => { res.json(db.removedVideos(req.user!)) })

  app.post('/api/admin/videos/:id/restore', admin, (req, res) => {
    const result = db.sql.prepare('UPDATE videos SET removed_at=NULL WHERE id=? AND removed_at IS NOT NULL').run(req.params.id as string)
    if (!result.changes) { res.status(404).json({ error: 'No removed reel with that id.' }); return }
    res.json({ ok: true })
  })

  app.get('/api/admin/pronunciations', admin, (req, res) => {
    res.json(db.sql.prepare(`SELECT p.*, u.username, json_extract(v.metadata,'$.title') AS video_title FROM reports p
      JOIN users u ON u.id = p.user_id JOIN videos v ON v.id = p.video_id
      WHERE p.kind='mispronounced' AND p.state='open' AND v.removed_at IS NULL ORDER BY p.created_at`).all()
      .map(row => ({ ...toReport(row, req.user!.id), videoId: row.video_id as string, videoTitle: row.video_title as string })))
  })

  const plain = (max: number) => z.string().trim().min(1).max(max).regex(/^[^[\]()/]+$/, 'No brackets or slashes.')
  app.post('/api/admin/pronunciations', admin, (req, res) => {
    const input = z.object({ term: plain(60), say: plain(80), reportIds: z.array(z.string()).max(100).default([]) }).parse(req.body)
    db.transaction(() => {
      db.sql.prepare(`INSERT INTO pronunciation_fixes VALUES (?,?,?,?) ON CONFLICT(term) DO UPDATE SET say=excluded.say,
        created_by=excluded.created_by, updated_at=excluded.updated_at`).run(input.term.toLowerCase(), input.say, req.user!.username, Date.now())
      const close = db.sql.prepare(`UPDATE reports SET state='closed', reply=?, reply_by=?, closed_at=? WHERE id=? AND kind='mispronounced' AND state='open'`)
      for (const id of input.reportIds) close.run(`Fixed: ${input.term} now sounds like ${input.say}`, req.user!.username, Date.now(), id)
    })
    res.json({ term: input.term.toLowerCase(), say: input.say })
  })

  app.post('/api/admin/reports/:id/close', admin, (req, res) => {
    const { reason } = z.object({ reason: z.string().trim().max(500).optional() }).parse(req.body ?? {})
    const done = db.sql.prepare(`UPDATE reports SET state='closed', reply=COALESCE(?, reply), reply_by=CASE WHEN ? IS NULL THEN reply_by ELSE ? END,
      closed_at=? WHERE id=? AND state='open' AND kind='mispronounced'`).run(reason || null, reason || null, req.user!.username, Date.now(), req.params.id as string)
    if (!done.changes) throw httpError(404, 'Report not found.')
    res.json({ ok: true })
  })

  app.get('/api/admin/settings', admin, (_req, res) => res.json({ feedbackThreshold: db.feedbackThreshold() }))
  app.put('/api/admin/settings', admin, (req, res) => {
    const input = z.object({ feedbackThreshold: z.number().int().min(1).max(50) }).strict().parse(req.body)
    setConfig(db, 'feedbackThreshold', String(input.feedbackThreshold))
    res.json({ feedbackThreshold: db.feedbackThreshold() })
  })

  // ---- Quizzes: fix what people got wrong ----
  app.get('/api/admin/quizzes', admin, (_req, res) => {
    res.json(db.sql.prepare(`SELECT q.*, u.username,
      (SELECT COUNT(*) FROM quiz_members m WHERE m.quiz_id = q.id) AS members,
      (SELECT COUNT(DISTINCT c.video_id) FROM classifications c WHERE c.quiz_id = q.id) AS reels
      FROM quizzes q LEFT JOIN users u ON u.id = q.created_by ORDER BY q.term DESC, q.course_code, q.date`).all()
      .map(row => ({ id: row.id, courseCode: row.course_code, term: row.term, name: row.name, date: row.date,
        createdBy: row.username ?? '', members: Number(row.members), reels: Number(row.reels) })))
  })

  app.patch('/api/admin/quizzes/:id', admin, (req, res) => {
    const input = z.object({ name: z.string().trim().min(1).max(60).optional(), date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional() }).strict().parse(req.body)
    const quiz = quizRow(db, req.params.id as string)
    if (!quiz) throw httpError(404, 'Quiz not found.')
    db.transaction(() => {
      if (input.name) {
        const name = normalizeQuizName(input.name)
        const clash = db.sql.prepare('SELECT id FROM quizzes WHERE course_code=? AND term=? AND name_key=? AND id<>?')
          .get(quiz.course_code as string, quiz.term as string, quizNameKey(name, (quiz.school as string | null) || UBC), quiz.id as string)
        if (clash) throw httpError(409, 'Another quiz already has that name. Merge them instead.')
        db.sql.prepare('UPDATE quizzes SET name=?, name_key=? WHERE id=?').run(name, quizNameKey(name, (quiz.school as string | null) || UBC), quiz.id as string)
      }
      // The admin's date wins: every member's vote is set to it.
      if (input.date) {
        db.sql.prepare('UPDATE quiz_members SET date_vote=? WHERE quiz_id=?').run(input.date, quiz.id as string)
        db.sql.prepare('UPDATE quizzes SET date=? WHERE id=?').run(input.date, quiz.id as string)
      }
    })
    res.json({ ok: true })
  })

  /** Moves members, votes, topics and requests into another quiz; duplicates collapse. */
  app.post('/api/admin/quizzes/:id/merge', admin, (req, res) => {
    const { into } = z.object({ into: z.string().min(1) }).parse(req.body)
    const from = quizRow(db, req.params.id as string), target = quizRow(db, into)
    if (!from || !target) throw httpError(404, 'Quiz not found.')
    if (from.id === target.id) throw httpError(400, 'Pick a different quiz to merge into.')
    db.transaction(() => {
      const [a, b] = [from.id as string, target.id as string]
      db.sql.prepare('INSERT OR IGNORE INTO quiz_members SELECT ?, user_id, date_vote, joined_at FROM quiz_members WHERE quiz_id=?').run(b, a)
      db.sql.prepare('INSERT OR IGNORE INTO classifications SELECT user_id, video_id, ?, source, created_at FROM classifications WHERE quiz_id=?').run(b, a)
      db.sql.prepare('INSERT OR IGNORE INTO quiz_topics SELECT ?, topic, topic_key, added_by, created_at FROM quiz_topics WHERE quiz_id=?').run(b, a)
      db.sql.prepare('INSERT OR IGNORE INTO topic_reels SELECT ?, topic_key, video_id FROM topic_reels WHERE quiz_id=?').run(b, a)
      db.sql.prepare('UPDATE requests SET quiz_id=? WHERE quiz_id=?').run(b, a)
      db.sql.prepare('DELETE FROM quizzes WHERE id=?').run(a)
      recomputeDate(db, b)
    })
    res.json({ ok: true })
  })

  app.delete('/api/admin/quizzes/:id', admin, (req, res) => {
    if (!db.sql.prepare('DELETE FROM quizzes WHERE id=?').run(req.params.id as string).changes) throw httpError(404, 'Quiz not found.')
    res.sendStatus(204)
  })

  app.delete('/api/admin/users/:id/tags', admin, (req, res) => {
    const removed = db.sql.prepare("DELETE FROM classifications WHERE user_id=? AND source='tag'").run(req.params.id as string)
    res.json({ removed: Number(removed.changes) })
  })
}
