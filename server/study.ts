import type { Express } from 'express'
import { randomUUID } from 'node:crypto'
import { z } from 'zod'
import type { Database } from './db.js'
import { httpError, startOfToday, userById, type User } from './auth.js'
import { buildFeed, normalizeCourseCode, orderByHook } from '../src/lib/engine.js'
import { ensureCourse, majorSubjects, subjectOf } from './catalog.js'
import { UBC, isUbc, universityOf } from '../src/lib/universities.js'
import type { Video } from '../src/types.js'
import { keywordMatch, toCards, toMatches, type Candidate, type StudyAI } from './study-ai.js'
import {
  TERM, adjacentCourses, isoDay, nearDuplicate, normalizeQuizName, quizKey, scoreOf, termOf, termOrder, topicKey, winningDate,
} from './study-lib.js'

/** A reel that counts: published, not removed, not replaced by a newer version. */
const LIVE = "v.status='published' AND v.removed_at IS NULL AND v.replaced_by IS NULL"
const DAY_MS = 86400000
const QUIZZES_PER_DAY = 10

export interface QuizView {
  id: string; courseCode: string; term: string; name: string; label: string; date: string
  members: number; joined: boolean; myDate: string | null; upcoming: boolean
}
export interface ReelScore { videoId: string; voters: number; score: number | null; tagged: boolean }
export interface CardView { id: string; videoId: string; beatIndex: number; kind: 'mc' | 'tf' | 'short'; prompt: string; choices: string[] | null; answer: string; explanation: string }
/** why: on a quiz's picks, the reason it's suggested ("Covers caches"). */
export type FeedItem = { kind: 'reel'; videoId: string; quizId?: string; why?: string } | { kind: 'card'; card: CardView; quizId?: string }

type Row = Record<string, unknown>
const dateField = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Pick a date.')
const courseField = z.string().transform((s, ctx) => {
  const code = normalizeCourseCode(s)
  if (!code) { ctx.addIssue({ code: 'custom', message: 'Enter a course code like CPSC 221.' }); return z.NEVER }
  return code
})
const shortDate = (date: string) => new Date(`${date}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })

export function quizRow(db: Database, id: string): Row | undefined {
  return db.sql.prepare('SELECT * FROM quizzes WHERE id=?').get(id)
}

/** The quiz date is the most common member vote; with no votes left it keeps the last one. */
export function recomputeDate(db: Database, quizId: string) {
  const votes = db.sql.prepare('SELECT date_vote FROM quiz_members WHERE quiz_id=? AND date_vote IS NOT NULL ORDER BY joined_at').all(quizId)
    .map(row => row.date_vote as string)
  const date = winningDate(votes)
  if (date) db.sql.prepare('UPDATE quizzes SET date=? WHERE id=?').run(date, quizId)
}

export function quizView(db: Database, row: Row, userId: string): QuizView {
  const members = Number(db.sql.prepare('SELECT COUNT(*) n FROM quiz_members WHERE quiz_id=?').get(row.id as string)!.n)
  const mine = db.sql.prepare('SELECT date_vote FROM quiz_members WHERE quiz_id=? AND user_id=?').get(row.id as string, userId)
  return { id: row.id as string, courseCode: row.course_code as string, term: row.term as string, name: row.name as string,
    label: `${row.course_code} · ${row.name}`, date: row.date as string, members, joined: !!mine,
    myDate: (mine?.date_vote as string | null) ?? null, upcoming: (row.date as string) >= isoDay() }
}

/** Live reels connected to a quiz, most voters first. */
export function quizReels(db: Database, quizId: string, userId: string): ReelScore[] {
  const members = Number(db.sql.prepare('SELECT COUNT(*) n FROM quiz_members WHERE quiz_id=?').get(quizId)!.n)
  return db.sql.prepare(`SELECT c.video_id, COUNT(*) AS voters, MAX(c.user_id = ?) AS mine FROM classifications c
    JOIN videos v ON v.id = c.video_id WHERE c.quiz_id=? AND ${LIVE} GROUP BY c.video_id ORDER BY voters DESC, v.created_at DESC`)
    .all(userId, quizId).map(row => ({ videoId: row.video_id as string, voters: Number(row.voters),
      score: scoreOf(Number(row.voters), members), tagged: !!Number(row.mine) }))
}

function vote(db: Database, userId: string, videoId: string, quizId: string, source: 'notes' | 'save' | 'card' | 'tag') {
  db.sql.prepare('INSERT OR IGNORE INTO classifications VALUES (?,?,?,?,?)').run(userId, videoId, quizId, source, Date.now())
}

/** Moves crowd tags and topic links from one version of a reel to another (publish, or undo by removal). */
export function moveStudyLinks(db: Database, from: string, to: string) {
  db.sql.prepare('INSERT OR IGNORE INTO classifications SELECT user_id, ?, quiz_id, source, created_at FROM classifications WHERE video_id=?').run(to, from)
  db.sql.prepare('DELETE FROM classifications WHERE video_id=?').run(from)
  db.sql.prepare('INSERT OR IGNORE INTO topic_reels SELECT quiz_id, topic_key, ? FROM topic_reels WHERE video_id=?').run(to, from)
  db.sql.prepare('DELETE FROM topic_reels WHERE video_id=?').run(from)
  // Courses at other universities it was added to come along too.
  db.sql.prepare('INSERT OR IGNORE INTO reel_links SELECT ?, school, course_code, added_by, created_at FROM reel_links WHERE video_id=?').run(to, from)
  db.sql.prepare('DELETE FROM reel_links WHERE video_id=?').run(from)
}

/** A quiz's university; NULL (from before universities) is UBC. */
const quizSchool = (row: Row) => (row.school as string | null) || UBC
/** Quiz names are unique per course, term and university: UBC's MATH 100 Quiz 1 isn't SFU's. */
export const quizNameKey = (name: string, school: string) => isUbc(school) ? quizKey(name) : `${school}|${quizKey(name)}`
/** Matches quizzes at one university (bind UBC, then the school). */
const AT_SCHOOL = 'COALESCE(school, ?)=?'

export interface StudyDeps { studyAI: StudyAI; generationEnabled: () => boolean }

export function mountStudyRoutes(app: Express, db: Database, deps: StudyDeps) {
  const me = (req: { user?: User }) => userById(db, req.user!.id)!
  const mustQuiz = (id: string) => { const row = quizRow(db, id); if (!row) throw httpError(404, 'Quiz not found.'); return row }
  const isMember = (quizId: string, userId: string) => !!db.sql.prepare('SELECT 1 FROM quiz_members WHERE quiz_id=? AND user_id=?').get(quizId, userId)
  const join = (quizId: string, userId: string, date: string | undefined) => {
    db.sql.prepare(`INSERT INTO quiz_members VALUES (?,?,?,?) ON CONFLICT(quiz_id,user_id) DO UPDATE SET date_vote=COALESCE(excluded.date_vote, date_vote)`)
      .run(quizId, userId, date ?? null, Date.now())
    recomputeDate(db, quizId)
  }
  const liveVideo = (id: string) => db.sql.prepare(`SELECT v.id, v.course_code FROM videos v WHERE v.id=? AND ${LIVE}`).get(id)

  // ---- Quizzes ----
  app.get('/api/study/quizzes', (req, res) => {
    const q = z.object({ course: courseField, term: z.string().regex(TERM).optional() }).parse(req.query)
    const rows = db.sql.prepare(`SELECT * FROM quizzes WHERE course_code=? AND term=? AND ${AT_SCHOOL} ORDER BY date, name`)
      .all(q.course, q.term ?? termOf(), UBC, universityOf(me(req).settings))
    res.json(rows.map(row => quizView(db, row, req.user!.id)))
  })

  app.post('/api/study/quizzes', (req, res) => {
    const input = z.object({ courseCode: courseField, term: z.string().regex(TERM, 'Terms look like 2026W1.').optional(),
      name: z.string().trim().min(1).max(60), date: dateField, force: z.boolean().optional() }).parse(req.body)
    const name = normalizeQuizName(input.name), term = input.term ?? termOf()
    if (!name) throw httpError(400, 'Name the quiz, like Quiz 4.')
    const userId = req.user!.id
    const school = universityOf(me(req).settings)
    const result = db.transaction(() => {
      const same = db.sql.prepare('SELECT * FROM quizzes WHERE course_code=? AND term=? AND name_key=?').get(input.courseCode, term, quizNameKey(name, school))
      if (same) { join(same.id as string, userId, input.date); return { status: 200, id: same.id as string } }
      const existing = db.sql.prepare(`SELECT * FROM quizzes WHERE course_code=? AND term=? AND ${AT_SCHOOL}`).all(input.courseCode, term, UBC, school)
        .map(row => ({ row, name: row.name as string }))
      const near = input.force ? undefined : nearDuplicate(name, existing)
      if (near) throw Object.assign(httpError(409, `Did you mean ${near.name} (${shortDate(near.row.date as string)})?`),
        { suggestion: quizView(db, near.row, userId) })
      const made = Number(db.sql.prepare('SELECT COUNT(*) n FROM quizzes WHERE created_by=? AND created_at>=?').get(userId, startOfToday())!.n)
      if (made >= QUIZZES_PER_DAY) throw httpError(429, 'You can add up to 10 quizzes a day.')
      const id = randomUUID()
      ensureCourse(db, input.courseCode, undefined, school)
      db.sql.prepare('INSERT INTO quizzes (id, course_code, term, name, name_key, date, created_by, created_at, school) VALUES (?,?,?,?,?,?,?,?,?)')
        .run(id, input.courseCode, term, name, quizNameKey(name, school), input.date, userId, Date.now(), isUbc(school) ? null : school)
      join(id, userId, input.date)
      return { status: 201, id }
    })
    res.status(result.status).json(quizView(db, quizRow(db, result.id)!, userId))
  })

  app.get('/api/study/mine', (req, res) => {
    const rows = db.sql.prepare(`SELECT q.* FROM quizzes q JOIN quiz_members m ON m.quiz_id = q.id
      WHERE m.user_id=? AND q.date>=? ORDER BY q.date, q.course_code, q.name`).all(req.user!.id, isoDay())
    res.json(rows.map(row => quizView(db, row, req.user!.id)))
  })

  app.post('/api/study/quizzes/:id/join', (req, res) => {
    const { date } = z.object({ date: dateField.optional() }).parse(req.body ?? {})
    const row = mustQuiz(req.params.id)
    db.transaction(() => join(row.id as string, req.user!.id, date))
    res.json(quizView(db, quizRow(db, row.id as string)!, req.user!.id))
  })

  app.put('/api/study/quizzes/:id/date', (req, res) => {
    const { date } = z.object({ date: dateField }).parse(req.body)
    const row = mustQuiz(req.params.id)
    if (!isMember(row.id as string, req.user!.id)) throw httpError(403, 'Join the quiz to vote on its date.')
    db.transaction(() => {
      db.sql.prepare('UPDATE quiz_members SET date_vote=? WHERE quiz_id=? AND user_id=?').run(date, row.id as string, req.user!.id)
      recomputeDate(db, row.id as string)
    })
    res.json(quizView(db, quizRow(db, row.id as string)!, req.user!.id))
  })

  /** Leaving drops your automatic signals for this quiz; tags you added by hand stay. */
  app.delete('/api/study/quizzes/:id/membership', (req, res) => {
    const row = mustQuiz(req.params.id)
    db.transaction(() => {
      db.sql.prepare('DELETE FROM quiz_members WHERE quiz_id=? AND user_id=?').run(row.id as string, req.user!.id)
      db.sql.prepare("DELETE FROM classifications WHERE quiz_id=? AND user_id=? AND source<>'tag'").run(row.id as string, req.user!.id)
      recomputeDate(db, row.id as string)
    })
    res.sendStatus(204)
  })

  const topicsOf = (quizId: string) => db.sql.prepare('SELECT topic, topic_key FROM quiz_topics WHERE quiz_id=? ORDER BY created_at, topic').all(quizId)
    .map(row => ({ topic: row.topic as string, key: row.topic_key as string,
      reelIds: db.sql.prepare(`SELECT t.video_id FROM topic_reels t JOIN videos v ON v.id = t.video_id
        WHERE t.quiz_id=? AND t.topic_key=? AND ${LIVE} ORDER BY v.created_at DESC`).all(quizId, row.topic_key as string).map(r => r.video_id as string) }))

  /** Earlier terms of the same course, ranked by name match and topic overlap. */
  const pastTerms = (row: Row, userId: string) => {
    const mine = new Set(topicsOf(row.id as string).map(t => t.key))
    return db.sql.prepare(`SELECT * FROM quizzes WHERE course_code=? AND term<>? AND date<? AND ${AT_SCHOOL}`)
      .all(row.course_code as string, row.term as string, isoDay(), UBC, quizSchool(row))
      .filter(old => termOrder(old.term as string) < termOrder(row.term as string))
      .map(old => {
        const theirs = new Set(db.sql.prepare('SELECT topic_key FROM quiz_topics WHERE quiz_id=?').all(old.id as string).map(t => t.topic_key as string))
        const overlap = mine.size ? [...mine].filter(key => theirs.has(key)).length / mine.size : 0
        const nameMatch = old.name_key === row.name_key ? 1 : 0
        return { quiz: quizView(db, old, userId), nameMatch: !!nameMatch, overlap: Math.round(overlap * 100) / 100,
          match: 0.5 * nameMatch + 0.5 * overlap, reels: quizReels(db, old.id as string, userId) }
      })
      .filter(entry => entry.match > 0)
      .sort((a, b) => b.match - a.match || termOrder(b.quiz.term) - termOrder(a.quiz.term))
  }

  const detail = (id: string, userId: string) => {
    const row = mustQuiz(id)
    return { quiz: quizView(db, row, userId), reels: quizReels(db, id, userId),
      topics: topicsOf(id).map(({ topic, reelIds }) => ({ topic, reelIds })), pastTerms: pastTerms(row, userId) }
  }
  app.get('/api/study/quizzes/:id', (req, res) => { res.json(detail(req.params.id, req.user!.id)) })

  // ---- Tags ----
  app.put('/api/study/quizzes/:id/tags/:videoId', (req, res) => {
    const row = mustQuiz(req.params.id)
    if (!liveVideo(req.params.videoId)) throw httpError(404, 'Video not found.')
    db.sql.prepare(`INSERT INTO classifications VALUES (?,?,?,'tag',?) ON CONFLICT(user_id,video_id,quiz_id) DO UPDATE SET source='tag'`)
      .run(req.user!.id, req.params.videoId, row.id as string, Date.now())
    res.json({ tagged: true })
  })
  app.delete('/api/study/quizzes/:id/tags/:videoId', (req, res) => {
    db.sql.prepare('DELETE FROM classifications WHERE user_id=? AND video_id=? AND quiz_id=?').run(req.user!.id, req.params.videoId, req.params.id)
    res.json({ tagged: false })
  })
  /** Your upcoming quizzes, each saying whether you've connected this reel to it. */
  app.get('/api/study/videos/:id/tags', (req, res) => {
    if (!liveVideo(req.params.id)) throw httpError(404, 'Video not found.')
    const rows = db.sql.prepare(`SELECT q.* FROM quizzes q JOIN quiz_members m ON m.quiz_id = q.id
      WHERE m.user_id=? AND q.date>=? ORDER BY q.date`).all(req.user!.id, isoDay())
    res.json(rows.map(row => ({ quiz: quizView(db, row, req.user!.id),
      tagged: !!db.sql.prepare('SELECT 1 FROM classifications WHERE user_id=? AND video_id=? AND quiz_id=?').get(req.user!.id, req.params.id, row.id as string) })))
  })

  // ---- Topics ----
  app.post('/api/study/quizzes/:id/topics', async (req, res) => {
    const { topics } = z.object({ topics: z.array(z.string().trim().min(1).max(80)).min(1).max(30) }).parse(req.body)
    const row = mustQuiz(req.params.id)
    const quizId = row.id as string
    db.transaction(() => {
      for (const topic of topics) db.sql.prepare('INSERT OR IGNORE INTO quiz_topics VALUES (?,?,?,?,?)')
        .run(quizId, topic.replace(/\s+/g, ' '), topicKey(topic), req.user!.id, Date.now())
    })
    // Match the new topics and any older ones that still have no reels.
    const unmatched = topicsOf(quizId).filter(t => !t.reelIds.length).map(t => t.topic)
    if (unmatched.length) {
      const reels: Candidate[] = db.reelsInCourse(quizSchool(row), row.course_code as string, LIVE).map(r => { const m = JSON.parse(r.metadata as string); return { id: r.id as string, title: m.title ?? '', series: m.series ?? '', topics: m.topics ?? [] } })
      let matches: Map<string, string[]>
      try {
        matches = deps.studyAI.matchTopics && reels.length ? toMatches(await deps.studyAI.matchTopics({ topics: unmatched, reels }), unmatched, reels)
          : keywordMatch(unmatched, reels)
      } catch { matches = keywordMatch(unmatched, reels) }
      db.transaction(() => {
        for (const [key, ids] of matches) for (const id of ids) db.sql.prepare('INSERT OR IGNORE INTO topic_reels VALUES (?,?,?)').run(quizId, key, id)
      })
    }
    res.json(detail(quizId, req.user!.id))
  })

  // ---- Quiz cards ----
  const runs = new Map<string, Promise<void>>()
  /** Makes a reel's cards once, in the background. Failed runs retry after an hour, at most 3 times. */
  const ensureCards = (videoId: string): Promise<void> | undefined => {
    if (!deps.studyAI.makeCards || runs.has(videoId)) return runs.get(videoId)
    const video = db.sql.prepare(`SELECT v.metadata FROM videos v WHERE v.id=? AND ${LIVE}`).get(videoId)
    if (!video) return
    const meta = JSON.parse(video.metadata as string) as Video
    if (!meta.beats?.length) return  // a transcribed upload has beats too; one with no speech has none
    const run = db.sql.prepare('SELECT * FROM card_runs WHERE video_id=?').get(videoId)
    const now = Date.now()
    if (run && (run.state === 'done' || (run.state === 'failed' && (Number(run.attempts) >= 3 || now - Number(run.updated_at) < 3600000))
      || (run.state === 'running' && now - Number(run.updated_at) < 600000))) return
    db.sql.prepare(`INSERT INTO card_runs VALUES (?, 'running', 1, ?) ON CONFLICT(video_id) DO UPDATE SET state='running', attempts=attempts+1, updated_at=excluded.updated_at`).run(videoId, now)
    const input = { title: meta.title, beats: meta.beats.map((beat, index) => ({ index, narration: beat.narration })) }
    const promise = (async () => {
      try {
        const cards = toCards(await deps.studyAI.makeCards!(input), input)
        if (!cards.length) throw new Error('no usable cards')
        db.transaction(() => {
          db.sql.prepare('DELETE FROM quiz_cards WHERE video_id=?').run(videoId)
          for (const card of cards) db.sql.prepare('INSERT INTO quiz_cards VALUES (?,?,?,?,?,?,?,?,?)').run(randomUUID(), videoId, card.beatIndex, card.kind,
            card.prompt, card.choices ? JSON.stringify(card.choices) : null, card.answer, card.explanation, Date.now())
          db.sql.prepare("UPDATE card_runs SET state='done', updated_at=? WHERE video_id=?").run(Date.now(), videoId)
        })
      } catch {
        try { db.sql.prepare("UPDATE card_runs SET state='failed', updated_at=? WHERE video_id=?").run(Date.now(), videoId) } catch { /* closed */ }
      } finally { runs.delete(videoId) }
    })()
    runs.set(videoId, promise)
    db.track(promise)
    return promise
  }

  const toCard = (row: Row): CardView => ({ id: row.id as string, videoId: row.video_id as string, beatIndex: Number(row.beat_index),
    kind: row.kind as CardView['kind'], prompt: row.prompt as string, choices: row.choices ? JSON.parse(row.choices as string) : null,
    answer: row.answer as string, explanation: row.explanation as string })
  /** Cards for a reel that are due for this person: never seen, or due and not retired. */
  const dueCards = (videoId: string, userId: string, max: number) => db.sql.prepare(`SELECT c.* FROM quiz_cards c
    LEFT JOIN card_reviews r ON r.card_id = c.id AND r.user_id = ?
    WHERE c.video_id=? AND (r.card_id IS NULL OR (r.retired=0 AND r.due_at<=?)) ORDER BY COALESCE(r.due_at, 0), c.beat_index LIMIT ?`)
    .all(userId, videoId, Date.now(), max).map(toCard)

  app.post('/api/study/cards/:id/answer', (req, res) => {
    const input = z.object({ correct: z.boolean(), quizId: z.string().optional() }).parse(req.body)
    const card = db.sql.prepare('SELECT * FROM quiz_cards WHERE id=?').get(req.params.id)
    if (!card || !liveVideo(card.video_id as string)) throw httpError(404, 'Card not found.')
    const userId = req.user!.id, now = Date.now()
    const result = db.transaction(() => {
      const old = db.sql.prepare('SELECT streak FROM card_reviews WHERE user_id=? AND card_id=?').get(userId, card.id as string)
      const streak = input.correct ? Number(old?.streak ?? 0) + 1 : 0
      const retired = streak >= 2
      db.sql.prepare(`INSERT INTO card_reviews VALUES (?,?,?,?,?,?) ON CONFLICT(user_id,card_id) DO UPDATE SET streak=excluded.streak,
        due_at=excluded.due_at, retired=excluded.retired, updated_at=excluded.updated_at`).run(userId, card.id as string, streak, now + DAY_MS, retired ? 1 : 0, now)
      if (input.correct && input.quizId && isMember(input.quizId, userId)) vote(db, userId, card.video_id as string, input.quizId, 'card')
      return { streak, retired }
    })
    res.json(result)
  })

  // ---- Feeds ----
  const upcomingQuizzes = (userId: string) => db.sql.prepare(`SELECT q.* FROM quizzes q JOIN quiz_members m ON m.quiz_id = q.id
    WHERE m.user_id=? AND q.date>=? ORDER BY q.date`).all(userId, isoDay())

  /** Reels of these quizzes, best first, each followed by up to two due cards. */
  const studyItems = (quizIds: string[], userId: string): FeedItem[] => {
    const seen = new Set<string>(), items: FeedItem[] = []
    const ranked = quizIds.flatMap(quizId => quizReels(db, quizId, userId).map(reel => ({ ...reel, quizId })))
      .sort((a, b) => (b.score ?? 0) - (a.score ?? 0) || b.voters - a.voters)
    for (const reel of ranked) {
      if (seen.has(reel.videoId)) continue
      seen.add(reel.videoId)
      items.push({ kind: 'reel', videoId: reel.videoId, quizId: reel.quizId })
      void ensureCards(reel.videoId)
      for (const card of dueCards(reel.videoId, userId, 2)) items.push({ kind: 'card', card, quizId: reel.quizId })
    }
    return items
  }

  /**
   * Reels to add to a quiz, best reason first: classmates added it, it covers one of the quiz's topics, it was on
   * this quiz in a past term, or it's just in the course. Reels this person already connected to the quiz drop out.
   */
  const quizPicks = (row: Row, userId: string, published: Video[]): FeedItem[] => {
    const quizId = row.id as string
    const visible = new Set(published.map(v => v.id))
    const mine = new Set(db.sql.prepare('SELECT video_id FROM classifications WHERE user_id=? AND quiz_id=?').all(userId, quizId).map(r => r.video_id as string))
    const why = new Map<string, string>()
    const add = (id: string, reason: string) => { if (visible.has(id) && !mine.has(id) && !why.has(id)) why.set(id, reason) }
    for (const reel of quizReels(db, quizId, userId)) add(reel.videoId, `${reel.voters} classmate${reel.voters === 1 ? '' : 's'} added it`)
    for (const topic of topicsOf(quizId)) for (const id of topic.reelIds) add(id, `Covers ${topic.topic}`)
    for (const old of pastTerms(row, userId)) for (const reel of old.reels) add(reel.videoId, `Used for ${old.quiz.name} in ${old.quiz.term}`)
    const byId = new Map(published.map(v => [v.id, v]))
    const rest = db.reelsInCourse(quizSchool(row), row.course_code as string, LIVE).map(r => byId.get(r.id as string)).filter((v): v is Video => !!v)
    for (const video of orderByHook(rest)) add(video.id, `In ${row.course_code}`)
    return [...why].map(([videoId, reason]) => ({ kind: 'reel', videoId, quizId, why: reason }))
  }

  /** One course, start to finish: series in the order they were started, episodes in order, nothing in between. */
  const courseItems = (code: string, published: Video[]): FeedItem[] => {
    const reels = published.filter(v => v.courseCode === code).sort((a, b) => a.createdAt - b.createdAt)
    const started = new Map<string, number>()
    reels.forEach((v, i) => { if (!started.has(v.series)) started.set(v.series, i) })
    return reels.sort((a, b) => started.get(a.series)! - started.get(b.series)! || a.episode - b.episode || a.createdAt - b.createdAt)
      .map(v => ({ kind: 'reel', videoId: v.id }))
  }

  app.get('/api/study/feed', (req, res) => {
    const q = z.object({ tab: z.enum(['foryou', 'upcoming', 'mine', 'quiz', 'picks', 'course']), quizId: z.string().optional(), course: z.string().optional() }).parse(req.query)
    const user = me(req)
    const published = db.visibleVideos(user).filter(v => v.status === 'published' && !v.replacedBy)
    if (q.tab === 'quiz' || q.tab === 'picks') {
      const row = mustQuiz(q.quizId ?? '')
      const items = q.tab === 'quiz' ? studyItems([row.id as string], user.id) : quizPicks(row, user.id, published)
      res.json({ items, quiz: quizView(db, row, user.id) }); return
    }
    if (q.tab === 'course') {
      const { course } = z.object({ course: courseField }).parse({ course: q.course ?? '' })
      res.json({ items: courseItems(course, published), course }); return
    }
    if (q.tab === 'upcoming') {
      const quizzes = upcomingQuizzes(user.id)
      const courses = [...new Set(quizzes.map(row => row.course_code as string))]
      const course = q.course && normalizeCourseCode(q.course)
      const chosen = quizzes.filter(row => !course || row.course_code === course).map(row => row.id as string)
      res.json({ items: studyItems(chosen, user.id), courses }); return
    }
    if (q.tab === 'mine') {
      const reels = buildFeed(published, 'mine', user.settings.myCourses)
      const items: FeedItem[] = []
      reels.forEach((video, i) => {
        items.push({ kind: 'reel', videoId: video.id })
        // Light recall: one card every 5 reels, from one of the last five, without a schedule.
        if ((i + 1) % 5 === 0) {
          const recent = reels.slice(i - 4, i + 1).map(v => v.id)
          for (const id of recent) void ensureCards(id)
          const cards = db.sql.prepare(`SELECT * FROM quiz_cards WHERE video_id IN (${recent.map(() => '?').join(',')}) ORDER BY created_at, id`).all(...recent)
          if (cards.length) items.push({ kind: 'card', card: toCard(cards[(Math.floor(Date.now() / DAY_MS) + i) % cards.length]) })
        }
      })
      res.json({ items }); return
    }
    // For You ranks every reel, so it is never empty: this person's courses (taken, quizzed on, reacted to) first,
    // then adjacent courses (classmates' and the same department's), then their major's subjects, then the rest.
    // Everything here is at this person's university: its reels (published, by the codes used there) and classmates.
    const school = universityOf(user.settings)
    const interests = new Set(user.settings.myCourses)
    for (const row of upcomingQuizzes(user.id)) interests.add(row.course_code as string)
    const reacted = new Set(db.sql.prepare('SELECT video_id FROM user_reactions WHERE user_id=?').all(user.id).map(row => row.video_id as string))
    for (const video of published) if (reacted.has(video.id)) interests.add(video.courseCode)
    const others = db.sql.prepare('SELECT settings FROM users WHERE id<>? AND disabled=0').all(user.id)
      .map(row => JSON.parse(row.settings as string)).filter(settings => universityOf(settings) === school)
      .map(settings => (settings.myCourses ?? []) as string[])
    const adjacent = new Set(adjacentCourses([...interests], others, db.courses(school).map(c => c.code)))
    const major = new Set(majorSubjects(user.settings.major))
    const tier = (v: Video) => interests.has(v.courseCode) ? 0 : adjacent.has(v.courseCode) ? 1 : major.has(subjectOf(v.courseCode)) ? 2 : 3
    const tiers: Video[][] = [[], [], [], []]
    for (const video of published) tiers[tier(video)].push(video)
    const courses = [...new Set([...interests, ...adjacent, ...tiers[2].map(v => v.courseCode)])]
    res.json({ items: tiers.flatMap(orderByHook).map(v => ({ kind: 'reel', videoId: v.id })), courses })
  })

  /** Called after a reel is published: the creator's vote and topic link for the quiz it was made for, then its cards. */
  const onPublished = (videoId: string) => {
    const job = db.sql.prepare('SELECT input, owner_id FROM jobs WHERE video_id=? ORDER BY created_at DESC LIMIT 1').get(videoId)
    const studyFor = job ? (JSON.parse(job.input as string).studyFor as { quizId?: string; topic?: string } | undefined) : undefined
    const owner = db.ownerOf(videoId)
    if (studyFor?.quizId && owner && quizRow(db, studyFor.quizId)) db.transaction(() => {
      vote(db, owner, videoId, studyFor.quizId!, 'notes')
      if (studyFor.topic) {
        const key = topicKey(studyFor.topic)
        db.sql.prepare('INSERT OR IGNORE INTO quiz_topics VALUES (?,?,?,?,?)').run(studyFor.quizId!, studyFor.topic.replace(/\s+/g, ' '), key, owner, Date.now())
        db.sql.prepare('INSERT OR IGNORE INTO topic_reels VALUES (?,?,?)').run(studyFor.quizId!, key, videoId)
      }
    })
    void ensureCards(videoId)
  }
  /** Saving a reel while studying for a quiz counts as a vote for it. */
  const onSaved = (userId: string, videoId: string, quizId: string | undefined) => {
    if (quizId && isMember(quizId, userId) && liveVideo(videoId)) vote(db, userId, videoId, quizId, 'save')
  }
  return { onPublished, onSaved, ensureCards }
}
