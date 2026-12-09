import type { Express } from 'express'
import { z } from 'zod'
import type { Database } from './db.js'
import { userById } from './auth.js'
import { ensureCourse } from './catalog.js'
import { words } from './study-ai.js'
import { normalizeCourseCode, searchVideos } from '../src/lib/engine.js'
import { UBC, universityOf } from '../src/lib/universities.js'
import type { Video } from '../src/types.js'

/** Suggestions shown at most, and how many words a reel must share with someone's courses to be suggested. */
export const MAX_SUGGESTIONS = 12, MIN_SHARED_WORDS = 2

const courseCode = z.string().transform((s, ctx) => {
  const code = normalizeCourseCode(s)
  if (!code) { ctx.addIssue({ code: 'custom', message: 'Pick one of your courses.' }); return z.NEVER }
  return code
})

/**
 * Reels made at other universities, suggested by topic. A reel shows only at the university it was made at; once
 * someone at another university adds it to one of their courses, it shows there too, under that course.
 */
export function mountSuggestionRoutes(app: Express, db: Database) {
  const homeTitle = (video: Video) => (db.sql.prepare('SELECT title FROM school_courses WHERE school=? AND code=?')
    .get(video.school ?? UBC, video.courseCode)?.title as string | undefined) ?? ''

  /**
   * With q: other universities' reels matching it, like search. Without: the ones sharing the most words with this
   * person's courses (their titles, the reels in them, and their quizzes' topics), at least MIN_SHARED_WORDS.
   */
  app.get('/api/suggestions', (req, res) => {
    const q = z.string().max(200).default('').parse(req.query.q).trim()
    const user = userById(db, req.user!.id)!
    const school = universityOf(user.settings)
    const candidates = db.elsewhereVideos(user)
    if (q) {
      res.json({ videos: searchVideos(candidates, q, null, new Map(candidates.map(v => [v.courseCode, homeTitle(v)]))).slice(0, MAX_SUGGESTIONS) })
      return
    }
    const mine = new Set(user.settings.myCourses)
    const wanted = new Set<string>()
    const add = (text: string) => { for (const w of words(text)) wanted.add(w) }
    for (const c of db.courses(school)) if (mine.has(c.code) && c.title !== c.code) add(c.title)
    for (const v of db.visibleVideos(user)) if (mine.has(v.courseCode) && v.status === 'published') add([v.title, ...v.topics].join(' '))
    for (const row of db.sql.prepare(`SELECT t.topic FROM quiz_topics t JOIN quiz_members m ON m.quiz_id = t.quiz_id WHERE m.user_id=?`).all(user.id))
      add(row.topic as string)
    const scored = candidates.map(video => {
      const have = new Set(words([video.title, video.series, ...video.topics, homeTitle(video)].join(' ')))
      return { video, shared: [...have].filter(w => wanted.has(w)).length }
    }).filter(s => s.shared >= MIN_SHARED_WORDS)
    scored.sort((a, b) => b.shared - a.shared)
    res.json({ videos: scored.slice(0, MAX_SUGGESTIONS).map(s => s.video) })
  })

  /** Adds another university's reel to one of this person's courses, so it shows at their university under it. */
  app.post('/api/videos/:id/courses', (req, res) => {
    const { courseCode: code } = z.object({ courseCode }).parse(req.body)
    const user = userById(db, req.user!.id)!
    const video = db.visibleVideo(user, req.params.id)
    if (!video || video.status !== 'published' || video.removedAt || video.replacedBy) { res.status(404).json({ error: 'Video not found.' }); return }
    if (!video.elsewhere) { res.status(409).json({ error: `This reel is already in ${video.courseCode} here.` }); return }
    const school = universityOf(user.settings)
    db.transaction(() => {
      ensureCourse(db, code, undefined, school)
      db.sql.prepare('INSERT INTO reel_links (video_id, school, course_code, added_by, created_at) VALUES (?,?,?,?,?)')
        .run(video.id, school, code, user.id, Date.now())
    })
    res.status(201).json(db.visibleVideo(user, video.id))
  })

  /** Takes a reel added from another university back out: whoever added it, or the admin. */
  app.delete('/api/videos/:id/courses', (req, res) => {
    const user = userById(db, req.user!.id)!
    const school = universityOf(user.settings)
    const link = db.sql.prepare('SELECT added_by FROM reel_links WHERE video_id=? AND school=?').get(req.params.id, school)
    if (!link) { res.status(404).json({ error: 'This reel wasn’t added here.' }); return }
    if (link.added_by !== user.id && !user.isAdmin) { res.status(403).json({ error: 'Only whoever added it can take it out.' }); return }
    db.sql.prepare('DELETE FROM reel_links WHERE video_id=? AND school=?').run(req.params.id, school)
    res.sendStatus(204)
  })
}
