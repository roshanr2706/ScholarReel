import express from 'express'
import { randomUUID } from 'node:crypto'
import { existsSync } from 'node:fs'
import { resolve, join } from 'node:path'
import { z } from 'zod'
import { Database } from './db.js'
import { HOOKS, buildFeed, normalizeCourseCode, searchVideos, selectNextHookStyle } from '../src/lib/engine.js'
import { mountUploadRoutes } from './uploads.js'
import { mountAdminRoutes, requestsOf } from './admin.js'
import { can, ensureAdmin, entitlement, usedToday, userById, type User } from './auth.js'
import { mountFeedbackRoutes } from './feedback.js'
import { backfillCourseTitles, courseTitle, ensureCourse, isMajor, mountCatalogRoutes, renameCourse } from './catalog.js'
import { deepseekPlanner, type PlanFixes } from './fix-preview.js'
import { mountPublicAuthRoutes, mountSessionAuthRoutes, publicUser, sessionGate } from './auth-routes.js'
import { moveStudyLinks, mountStudyRoutes, quizRow } from './study.js'
import { deepseek, deepseekStudyAI, type StudyAI } from './study-ai.js'
import { MAX_PARTS, SPLIT_PROMPT, planParts, type SplitPlanner } from './split.js'
import { UBC, isUbc, normalizeUniversity, universityOf } from '../src/lib/universities.js'
import { mountSuggestionRoutes } from './suggestions.js'

const voice = z.enum(['af_heart', 'am_adam'])
const courseCode = z.string().transform((s, ctx) => {
  const code = normalizeCourseCode(s)
  if (!code) { ctx.addIssue({ code: 'custom', message: 'Enter a course code like CPSC 221.' }); return z.NEVER }
  return code
})
/** Metadata only: the quiz and topic a reel is made for. The worker never reads it, so it never reaches a prompt. */
const studyFor = z.object({ quizId: z.string().min(1).max(64), topic: z.string().trim().min(1).max(80).optional() }).strict()
const jobInput = z.object({ courseCode, courseTitle: z.string().trim().max(160).default(''),
  rawNotes: z.string().trim().min(40).max(50000), voice, hookStyle: z.enum(HOOKS as ['problem', 'puzzle', 'question', 'analogy', 'surprising_number']).optional(),
  studyFor: studyFor.optional(),
  /** A suggested reel's title, when long notes were split; otherwise the notes' first line names the job. */
  title: z.string().trim().min(1).max(80).optional() })
const fixReport = z.object({ kind: z.string(), sentence: z.string().optional(), note: z.string(), reply: z.string().optional() })
/** A "regenerate with fixes" job: the worker rewrites only these beats of the source reel's script. */
export const regenInput = z.object({ kind: z.literal('regenerate'), sourceVideoId: z.string().min(1), courseCode, courseTitle: z.string().default(''),
  voice, hookStyle: z.enum(HOOKS as ['problem', 'puzzle', 'question', 'analogy', 'surprising_number']), title: z.string().min(1).max(200),
  fixes: z.array(z.object({ action: z.enum(['fix', 'clarify']), change: z.string().min(1).max(200),
    beats: z.array(z.number().int().min(0)).min(1), reports: z.array(fixReport) })).min(1).max(20) })
export type RegenInput = z.infer<typeof regenInput>
const settingsInput = z.object({ myCourses: z.array(courseCode).max(100).optional(), voice: voice.optional(),
  hiddenFeeds: z.array(z.enum(['foryou', 'upcoming', 'mine'])).max(3).optional(), showSource: z.boolean().optional(),
  major: z.string().trim().max(120).refine(name => name === '' || isMajor(name), 'Pick a major from the list.').optional(),
  university: z.string().transform((s, ctx) => {
    const name = normalizeUniversity(s)
    if (!name) { ctx.addIssue({ code: 'custom', message: 'Name your university.' }); return z.NEVER }
    return name
  }).optional(),
  onboarded: z.literal(true).optional() }).strict()

const titleOf = (notes: string) =>
  (notes.split('\n').map(s => s.replace(/^[#>\-*\s]+/, '').trim()).find(Boolean) || 'Untitled').slice(0, 80)

export interface AppOptions {
  apiKey?: string; allowedOrigins?: string[]; staticDir?: string; maxUploadBytes?: number
  admin?: { username: string; password: string }
  /** DeepSeek settings for the fix preview; tests pass planFixes instead. */
  deepseekBaseUrl?: string; deepseekModel?: string; planFixes?: PlanFixes
  /** Topic matching and quiz cards; tests pass stubs. */
  studyAI?: StudyAI
  /** Splits too-long notes into suggested reels; tests pass a stub. Without one, notes split at their headings. */
  splitNotes?: SplitPlanner
}

export function createApp(db: Database, options: AppOptions = {}) {
  if (options.admin) ensureAdmin(db, options.admin.username, options.admin.password)
  backfillCourseTitles(db)
  const app = express()
  app.disable('x-powered-by')
  // Nginx Proxy Manager on the LAN supplies the client IP and https.
  app.set('trust proxy', 'loopback, linklocal, uniquelocal')
  app.use((req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff')
    const origin = req.get('origin')
    const sameHost = origin && (() => { try { return new URL(origin).host === req.get('host') } catch { return false } })()
    if (origin && !sameHost && !options.allowedOrigins?.includes(origin)) { res.status(403).json({ error: 'Origin is not allowed.' }); return }
    if (origin) { res.setHeader('Access-Control-Allow-Origin', origin); res.vary('Origin') }
    res.setHeader('Access-Control-Allow-Methods', 'GET,POST,PUT,DELETE,OPTIONS')
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type')
    if (req.method === 'OPTIONS') { res.sendStatus(204); return }
    next()
  })
  app.use(express.json({ limit: '256kb' }))
  const capabilities = () => ({ generationEnabled: Boolean(options.apiKey?.trim()),
    generationReason: options.apiKey?.trim() ? undefined : 'Generation is disabled. Set DEEPSEEK_API_KEY on the backend.' })
  const snapshot = (user: User) => ({ videos: db.visibleVideos(user), jobs: db.userJobs(user.id), courses: db.courses(universityOf(user.settings)),
    myCourses: user.settings.myCourses, voice: user.settings.voice, hiddenFeeds: user.settings.hiddenFeeds ?? [], showSource: !!user.settings.showSource,
    major: user.settings.major ?? '', university: universityOf(user.settings), universityChosen: !!user.settings.university, onboarded: user.settings.onboarded !== false,
    liked: db.reactionsOf(user.id, 'like'), saved: db.reactionsOf(user.id, 'save'), disliked: db.dislikesOf(user.id),
    requests: requestsOf(db, user.id), user: publicUser(db, user, capabilities().generationEnabled), ...capabilities() })
  const fresh = (req: express.Request) => userById(db, req.user!.id)!
  app.get('/healthz', (_req, res) => { db.sql.prepare('SELECT 1').get(); res.json({ ok: true }) })
  app.get('/readyz', (_req, res) => {
    const row = db.sql.prepare('SELECT heartbeat_at FROM worker_health WHERE id=1').get()
    const workerReady = !!row && Date.now() - Number(row.heartbeat_at) < 60000
    res.status(workerReady ? 200 : 503).json({ ok: workerReady, workerReady, ...capabilities() })
  })
  const generationEnabled = () => capabilities().generationEnabled
  mountPublicAuthRoutes(app, db, generationEnabled)
  const gate = sessionGate(db)
  app.use('/api', gate)
  app.use('/media', gate)
  mountSessionAuthRoutes(app, db, generationEnabled)
  const key = options.apiKey?.trim()
  const study = mountStudyRoutes(app, db, { generationEnabled: () => capabilities().generationEnabled,
    studyAI: options.studyAI ?? (key ? deepseekStudyAI({ apiKey: key, baseUrl: options.deepseekBaseUrl, model: options.deepseekModel }) : {}) })
  mountCatalogRoutes(app)
  mountSuggestionRoutes(app, db)
  app.get('/api/state', (req, res) => { res.setHeader('Cache-Control', 'no-store'); res.json(snapshot(fresh(req))) })
  app.get('/api/settings', (req, res) => { const settings = fresh(req).settings; res.json({ ...settings, courses: db.courses(universityOf(settings)) }) })
  app.put('/api/settings', (req, res) => {
    const input = settingsInput.parse(req.body)
    const next = db.transaction(() => {
      const before = fresh(req).settings
      const next = { ...before, ...input }
      // Courses belong to a university: moving to another one starts the list over, unless new courses came along.
      if (input.university && universityOf(before) !== input.university && !input.myCourses) next.myCourses = []
      next.myCourses = [...new Set(next.myCourses)]
      // Majors are UBC's: someone at another university has none.
      if (!isUbc(next.university)) next.major = ''
      for (const code of next.myCourses) ensureCourse(db, code, undefined, universityOf(next))
      db.saveUserSettings(req.user!.id, next)
      return next
    })
    res.json(next)
  })
  app.post('/api/courses', (req, res) => {
    const input = z.object({ code: courseCode, title: z.string().trim().max(160).optional() }).parse(req.body)
    db.transaction(() => {
      // Courses are shared by everyone at a university: a member only names a course that is new or still has no
      // title (title = code). Only an admin may rename one that already has a title.
      const settings = fresh(req).settings, university = universityOf(settings)
      if (req.user!.isAdmin && input.title && input.title.toUpperCase() !== input.code) renameCourse(db, input.code, input.title, university)
      else ensureCourse(db, input.code, input.title || (isUbc(university) ? courseTitle(input.code) : undefined), university)
      settings.myCourses = [...new Set([...settings.myCourses, input.code])]
      db.saveUserSettings(req.user!.id, settings)
    })
    res.status(201).json(snapshot(fresh(req)))
  })
  app.get('/api/feed', (req, res) => {
    const scope = z.enum(['mine', 'all']).default('all').parse(req.query.scope)
    const user = fresh(req)
    res.json(buildFeed(db.visibleVideos(user), scope, user.settings.myCourses))
  })
  app.get('/api/search', (req, res) => {
    const q = z.string().max(200).default('').parse(req.query.q)
    const squash = (s: string) => s.toLowerCase().replace(/\s+/g, '')
    const courses = db.courses(universityOf(fresh(req).settings))
    res.json({ videos: searchVideos(db.visibleVideos(req.user!), q, null, new Map(courses.map(c => [c.code, c.title]))), courses: courses.filter(c => squash(c.code + c.title).includes(squash(q))) })
  })
  app.get('/api/jobs', (req, res) => res.json(db.userJobs(req.user!.id)))
  const splitNotes = options.splitNotes ?? (key ? (input => deepseek({ apiKey: key, baseUrl: options.deepseekBaseUrl, model: options.deepseekModel }, SPLIT_PROMPT, input)) as SplitPlanner : undefined)
  const QUEUE_LIMIT = 20, REQUEST_LIMIT = 5
  // Before a reel is made: are the notes too long for one, and how many reels may this person start right now?
  app.post('/api/jobs/plan', async (req, res) => {
    const input = jobInput.pick({ courseCode: true, courseTitle: true, rawNotes: true }).parse(req.body)
    const user = fresh(req)
    const mode = entitlement(db, user, generationEnabled())
    let left = 0
    if (mode === 'generate') {
      const queued = Number(db.sql.prepare("SELECT COUNT(*) AS n FROM jobs WHERE state NOT IN ('draft','failed')").get()!.n)
      const perDay = user.limits.generationsPerDay
      left = Math.min(QUEUE_LIMIT - queued, perDay === null ? MAX_PARTS : perDay - usedToday(db, user))
    } else if (mode === 'request') {
      left = REQUEST_LIMIT - Number(db.sql.prepare("SELECT COUNT(*) n FROM requests WHERE owner_id=? AND state='pending'").get(user.id)!.n)
    }
    const reels = await planParts(input.rawNotes, input, splitNotes)
    res.json({ reels, mode, left: Math.max(0, left) })
  })
  mountUploadRoutes(app, db, options.maxUploadBytes, user => can(db, user, 'generate'))
  const enqueue = (raw: unknown, ownerId: string) => {
    const regen = (raw as { kind?: string })?.kind === 'regenerate'
    const input: z.infer<typeof jobInput> | RegenInput = regen ? regenInput.parse(raw) : jobInput.parse(raw)
    if ('studyFor' in input && input.studyFor && !quizRow(db, input.studyFor.quizId)) throw Object.assign(new Error('That quiz no longer exists.'), { status: 400 })
    const id = randomUUID(), now = Date.now()
    db.transaction(() => {
      const pending = Number(db.sql.prepare("SELECT COUNT(*) AS n FROM jobs WHERE state NOT IN ('draft','failed')").get()!.n)
      if (pending >= QUEUE_LIMIT) { const error = new Error('The generation queue is full. Try again after a job finishes.'); Object.assign(error, { status: 429 }); throw error }
      if (!input.hookStyle) {
        const previous = db.sql.prepare('SELECT input FROM jobs ORDER BY created_at DESC,rowid DESC LIMIT 1').get()
        input.hookStyle = selectNextHookStyle(previous ? [JSON.parse(previous.input as string).hookStyle] : [])
      }
      // The reel belongs to its maker's university; a new version stays where the reel it fixes is.
      const owner = userById(db, ownerId)
      const source = 'sourceVideoId' in input ? db.sql.prepare('SELECT school FROM videos WHERE id=?').get(input.sourceVideoId) : undefined
      const school = source ? (source.school as string | null) || UBC : owner ? universityOf(owner.settings) : UBC
      if (!isUbc(school)) (input as { school?: string }).school = school
      ensureCourse(db, input.courseCode, input.courseTitle, school)
      const title = 'fixes' in input ? `Fix: ${input.title}` : input.title ?? titleOf(input.rawNotes)
      db.sql.prepare("INSERT INTO jobs (id,input,title,state,created_at,updated_at,owner_id) VALUES (?,?,?,'queued',?,?,?)").run(id, JSON.stringify(input), title, now, now, ownerId)
    })
    return db.job(id)
  }
  app.post('/api/jobs', (req, res) => {
    if (!capabilities().generationEnabled) { res.status(503).json({ error: capabilities().generationReason }); return }
    if (!can(db, fresh(req), 'generate')) { res.status(403).json({ error: 'Your account sends requests instead. Use Request a reel.' }); return }
    // A new version of a reel goes through /api/videos/:id/regenerate, which checks the author, the reports and the preview.
    if ((req.body as { kind?: unknown })?.kind !== undefined) { res.status(400).json({ error: "Use the reel's Fix button to make a new version." }); return }
    res.status(202).json(enqueue(req.body, req.user!.id))
  })
  app.post('/api/requests', (req, res) => {
    const input = jobInput.parse(req.body)
    if (input.studyFor && !quizRow(db, input.studyFor.quizId)) { res.status(400).json({ error: 'That quiz no longer exists.' }); return }
    const id = randomUUID(), now = Date.now()
    db.transaction(() => {
      const waiting = Number(db.sql.prepare("SELECT COUNT(*) n FROM requests WHERE owner_id=? AND state='pending'").get(req.user!.id)!.n)
      if (waiting >= REQUEST_LIMIT) throw Object.assign(new Error(`You already have ${REQUEST_LIMIT} requests waiting.`), { status: 429 })
      db.sql.prepare("INSERT INTO requests (id,owner_id,input,title,state,created_at,quiz_id,topic) VALUES (?,?,?,?,'pending',?,?,?)")
        .run(id, req.user!.id, JSON.stringify(input), input.title ?? titleOf(input.rawNotes), now, input.studyFor?.quizId ?? null, input.studyFor?.topic ?? null)
    })
    res.status(202).json(requestsOf(db, req.user!.id).find(r => r.id === id))
  })
  mountAdminRoutes(app, db, enqueue)
  const ownJob = (req: express.Request) => {
    const id = req.params.id as string
    return db.jobOwner(id) === req.user!.id || req.user!.isAdmin ? db.job(id) : undefined
  }
  app.get('/api/jobs/:id', (req, res) => { const job = ownJob(req); res.status(job ? 200 : 404).json(job ?? { error: 'Job not found.' }) })
  app.delete('/api/jobs/:id', (req, res) => {
    const job = ownJob(req)
    if (!job) { res.status(404).json({ error: 'Job not found.' }); return }
    if (!['failed', 'draft'].includes(job.state)) { res.status(409).json({ error: 'A running job cannot be dismissed.' }); return }
    db.sql.prepare('UPDATE jobs SET dismissed=1 WHERE id=?').run(job.id)
    res.sendStatus(204)
  })
  const seen = (req: express.Request, opts?: { includeRemoved?: boolean }) => db.visibleVideo(req.user!, req.params.id as string, opts)
  const mayChange = (req: express.Request) => db.ownerOf(req.params.id as string) === req.user!.id || req.user!.isAdmin
  app.get('/api/videos/:id', (req, res) => {
    const video = seen(req, { includeRemoved: true })
    res.status(video ? 200 : 404).json(video ?? { error: 'Video not found.' })
  })
  app.get('/api/videos/:id/source', (req, res) => {
    const video = seen(req)
    if (!video) { res.status(404).json({ error: 'Video not found.' }); return }
    // A debug view: off unless this person turns on "Show reel source" in their settings.
    if (!fresh(req).settings.showSource) { res.status(404).json({ error: 'Turn on "Show reel source" in settings to see this.' }); return }
    if (video.origin === 'upload') { res.status(404).json({ error: 'This uploaded video has no generated source export.' }); return }
    res.type('text/plain').sendFile(resolve(db.dataDir, 'source', `${req.params.id}.py`))
  })
  app.post('/api/videos/:id/publish', (req, res) => {
    const video = seen(req)
    if (!video) { res.status(404).json({ error: 'Video not found.' }); return }
    if (!mayChange(req)) { res.status(403).json({ error: 'You can only publish reels you made.' }); return }
    if (!existsSync(join(db.dataDir, 'media', `${video.id}.mp4`))) { res.status(409).json({ error: 'The rendered video is missing.' }); return }
    db.transaction(() => {
      db.sql.prepare("UPDATE videos SET status='published' WHERE id=?").run(video.id)
      db.sql.prepare('UPDATE jobs SET dismissed=1 WHERE video_id=?').run(video.id)
      const old = (video as { replaces?: string }).replaces
      // A new version takes over: the old one leaves feeds (its link still works), its open feedback
      // is marked addressed, and likes and saves move across. Dislikes stay with the old version.
      if (old && db.sql.prepare('UPDATE videos SET replaced_by=? WHERE id=? AND owner_id=? AND replaced_by IS NULL')
        .run(video.id, old, db.ownerOf(video.id) ?? '').changes) {
        // Mispronunciations stay open: a re-render doesn't fix them, the admin's Sounds list does.
        db.sql.prepare("UPDATE reports SET state='addressed', addressed_in=? WHERE video_id=? AND state IN ('open','closed') AND kind<>'mispronounced'").run(video.id, old)
        db.sql.prepare('INSERT OR IGNORE INTO user_reactions SELECT user_id, ?, kind FROM user_reactions WHERE video_id=?').run(video.id, old)
        db.sql.prepare('DELETE FROM user_reactions WHERE video_id=?').run(old)
        moveStudyLinks(db, old, video.id)
      }
    })
    study.onPublished(video.id)
    res.json(seen(req))
  })
  app.delete('/api/videos/:id', (req, res) => {
    if (!seen(req)) { res.status(404).json({ error: 'Video not found.' }); return }
    if (!mayChange(req)) { res.status(403).json({ error: 'You can only remove reels you made.' }); return }
    // Removing only hides the reel. Files and rows stay so the admin can restore it.
    db.transaction(() => {
      db.sql.prepare('UPDATE videos SET removed_at=? WHERE id=?').run(Date.now(), req.params.id)
      db.sql.prepare('UPDATE jobs SET dismissed=1 WHERE video_id=?').run(req.params.id)
      // Removing a new version brings back the one it replaced, with its likes, saves and reports.
      const old = db.sql.prepare('SELECT id FROM videos WHERE replaced_by=?').get(req.params.id) as { id: string } | undefined
      if (old) {
        db.sql.prepare('UPDATE videos SET replaced_by=NULL WHERE id=?').run(old.id)
        db.sql.prepare('INSERT OR IGNORE INTO user_reactions SELECT user_id, ?, kind FROM user_reactions WHERE video_id=?').run(old.id, req.params.id)
        db.sql.prepare('DELETE FROM user_reactions WHERE video_id=?').run(req.params.id)
        moveStudyLinks(db, req.params.id as string, old.id)
        db.sql.prepare("UPDATE reports SET state=CASE WHEN reply IS NULL THEN 'open' ELSE 'closed' END, addressed_in=NULL WHERE video_id=? AND addressed_in=?")
          .run(old.id, req.params.id)
      }
    })
    res.sendStatus(204)
  })
  for (const kind of ['like', 'save'] as const) app.post(`/api/videos/:id/${kind}`, (req, res) => {
    if (!seen(req)) { res.status(404).json({ error: 'Video not found.' }); return }
    const userId = req.user!.id
    // A save made while studying carries the quiz, which counts as a vote for it.
    const quizId = typeof req.body?.quizId === 'string' ? req.body.quizId as string : undefined
    db.transaction(() => {
      const removed = db.sql.prepare('DELETE FROM user_reactions WHERE user_id=? AND video_id=? AND kind=?').run(userId, req.params.id, kind)
      if (!removed.changes) db.sql.prepare('INSERT INTO user_reactions VALUES (?,?,?)').run(userId, req.params.id, kind)
      if (!removed.changes && kind === 'save') study.onSaved(userId, req.params.id as string, quizId)
      // A person either likes or dislikes a reel, never both.
      if (!removed.changes && kind === 'like') db.sql.prepare('DELETE FROM dislikes WHERE user_id=? AND video_id=?').run(userId, req.params.id)
    })
    res.json({ active: db.reactionsOf(userId, kind).includes(req.params.id as string) })
  })
  mountFeedbackRoutes(app, db, { generation: capabilities, enqueue, mayGenerate: user => can(db, user, 'generate'),
    planFixes: options.planFixes ?? (key ? deepseekPlanner({ apiKey: key, baseUrl: options.deepseekBaseUrl, model: options.deepseekModel }) : undefined) })
  app.get('/media/:file', (req, res) => {
    const match = /^([a-zA-Z0-9-]+)\.(mp4|jpg)$/.exec(req.params.file)
    if (!match || !db.visibleVideo(req.user!, match[1])) { res.sendStatus(404); return }
    res.sendFile(resolve(db.dataDir, 'media', req.params.file), { acceptRanges: true, maxAge: '1h' })
  })
  app.use('/api', (_req, res) => res.status(404).json({ error: 'API route not found.' }))
  if (options.staticDir && existsSync(options.staticDir)) {
    app.use(express.static(options.staticDir, { index: false }))
    app.get('/{*path}', (req, res, next) => {
      if (req.path.includes('.')) { next(); return }
      res.setHeader('Cache-Control', 'no-cache').sendFile(resolve(options.staticDir!, 'index.html'))
    })
  }
  app.use((error: unknown, _req: express.Request, res: express.Response, _next: express.NextFunction) => {
    if (error instanceof z.ZodError) { res.status(400).json({ error: error.issues.map(i => `${i.path.join('.')}: ${i.message}`).join('; ') }); return }
    const status = Number((error as { status?: number })?.status) || 500
    if (status >= 500) console.error(error instanceof Error ? error.message : 'Server error')
    const suggestion = (error as { suggestion?: unknown })?.suggestion
    // A file-system error (a missing file from sendFile, say) names paths on the server: never send its message.
    const system = typeof (error as { syscall?: unknown })?.syscall === 'string'
    const message = status >= 500 ? 'The backend could not complete the request.' : system ? 'Not found.' : (error as Error).message
    res.status(status).json({ error: message, ...(suggestion ? { suggestion } : {}) })
  })
  return app
}
