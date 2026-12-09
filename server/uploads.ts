import type { Express } from 'express'
import multer from 'multer'
import { randomUUID } from 'node:crypto'
import { unlinkSync } from 'node:fs'
import { join } from 'node:path'
import { z } from 'zod'
import type { Database } from './db.js'
import { userById, type User } from './auth.js'
import { HOOKS, normalizeCourseCode } from '../src/lib/engine.js'
import { ensureCourse } from './catalog.js'
import { UBC, isUbc, universityOf } from '../src/lib/universities.js'
import { MAX_UPLOAD_MB, uploadTooLarge } from '../src/lib/uploads.js'

export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
/** A reel holds at most this many topics, each this long: the same bounds as generated topics (scene-spec schema). */
export const MAX_TOPICS = 8, MAX_TOPIC_LENGTH = 60

/**
 * Topics the uploader names, sent as one form field: "greedy; exchange argument" or "greedy, exchange argument".
 * Entries are trimmed with inner spaces collapsed; empty ones and repeats (ignoring case) are dropped, the first
 * spelling kept. The worker puts these first and adds topics heard in the transcript only while there is room
 * (MAX_TOPICS in all), so an upload that names none gets only transcript topics, as before.
 */
export const uploadTopics = z.string().max(2000).transform((value, ctx) => {
  const seen = new Set<string>(), topics: string[] = []
  for (const raw of value.split(/[,;]/)) {
    const topic = raw.trim().replace(/\s+/g, ' ')
    if (!topic || seen.has(topic.toLowerCase())) continue
    if (topic.length > MAX_TOPIC_LENGTH) {
      ctx.addIssue({ code: 'custom', message: `Keep each topic to ${MAX_TOPIC_LENGTH} characters: "${topic.slice(0, 30)}…" is too long.` })
      return z.NEVER
    }
    seen.add(topic.toLowerCase())
    topics.push(topic)
  }
  if (topics.length > MAX_TOPICS) {
    ctx.addIssue({ code: 'custom', message: `Give at most ${MAX_TOPICS} topics.` })
    return z.NEVER
  }
  return topics
})

const metadata = z.object({
  courseCode: z.string().transform((value, ctx) => {
    const code = normalizeCourseCode(value)
    if (!code) { ctx.addIssue({ code: 'custom', message: 'Enter a course code like CPSC 221.' }); return z.NEVER }
    return code
  }),
  courseTitle: z.string().trim().max(160).default(''),
  title: z.string().trim().min(1).max(100),
  series: z.string().trim().max(100).default(''),
  episode: z.coerce.number().int().min(1).max(100).default(1),
  total: z.coerce.number().int().min(1).max(100).default(1),
  hookStyle: z.enum(HOOKS as ['problem', 'puzzle', 'question', 'analogy', 'surprising_number']).default('question'),
  /** A fixed version of one of the uploader's reels: publishing it retires that reel and addresses its reports. */
  replaces: z.string().uuid().optional(),
  topics: uploadTopics.optional(),
}).refine(input => input.episode <= input.total, { message: 'Episode cannot exceed the series total.' })

export function mountUploadRoutes(app: Express, db: Database, maxBytes = MAX_UPLOAD_BYTES,
  mayUpload: (user: User) => boolean = () => false) {
  const upload = multer({
    storage: multer.diskStorage({
      destination: join(db.dataDir, 'uploads'),
      filename: (_req, _file, done) => done(null, `${randomUUID()}.mp4`),
    }),
    limits: { fileSize: maxBytes, files: 1, fields: 9, fieldSize: 2048, parts: 10 },
    fileFilter: (_req, file, done) => {
      if (!/\.mp4$/i.test(file.originalname)) { done(Object.assign(new Error('Choose an MP4 video.'), { status: 400 })); return }
      done(null, true)
    },
  }).single('video')

  app.post('/api/videos/upload', (req, res, next) => {
    if (!mayUpload(req.user!)) { res.status(403).json({ error: "Your account can't upload videos yet. Ask the admin." }); return }
    upload(req, res, error => {
      if (error) {
        if (error instanceof multer.MulterError) {
          res.status(error.code === 'LIMIT_FILE_SIZE' ? 413 : 400).json({ error: error.code === 'LIMIT_FILE_SIZE'
            ? uploadTooLarge(Math.round(maxBytes / 1024 / 1024 * 100) / 100)
            : 'Upload one MP4 and its title and course.' })
          return
        }
        next(error)
        return
      }
      let queued = false
      try {
        if (!req.file) { res.status(400).json({ error: 'Choose an MP4 video to upload.' }); return }
        if (!req.file.size) { res.status(400).json({ error: 'This file is empty. Choose a playable MP4.' }); return }
        const input = metadata.parse(req.body)
        const id = randomUUID(), now = Date.now()
        db.transaction(() => {
          const pending = Number(db.sql.prepare("SELECT COUNT(*) AS n FROM jobs WHERE state NOT IN ('draft','failed')").get()!.n)
          if (pending >= 20) throw Object.assign(new Error('The processing queue is full. Try again after a job finishes.'), { status: 429 })
          let version: number | undefined
          if (input.replaces) {
            const old = db.sql.prepare('SELECT metadata FROM videos WHERE id=? AND owner_id=? AND removed_at IS NULL AND replaced_by IS NULL')
              .get(input.replaces, req.user!.id)
            if (!old) throw Object.assign(new Error('You can only replace a current reel of yours.'), { status: 409 })
            if (db.sql.prepare("SELECT 1 FROM jobs WHERE json_extract(input,'$.replaces')=? AND state != 'failed' AND dismissed=0")
              .get(input.replaces)) throw Object.assign(new Error('A new version of this reel is already on its way.'), { status: 409 })
            version = (Number(JSON.parse(old.metadata as string).version) || 1) + 1
          }
          const owner = userById(db, req.user!.id)!
          // The reel belongs to the uploader's university; a fixed version stays where the reel it replaces is.
          const school = input.replaces ? (db.sql.prepare('SELECT school FROM videos WHERE id=?').get(input.replaces)?.school as string | null) || UBC
            : universityOf(owner.settings)
          ensureCourse(db, input.courseCode, input.courseTitle, school)
          const { topics, ...rest } = input
          // Only named topics go to the worker; without them the job input is exactly as before.
          const jobInput = { ...rest, ...(topics?.length ? { topics } : {}), ...(version ? { version } : {}), ...(isUbc(school) ? {} : { school }), kind: 'upload', voice: owner.settings.voice, uploadFile: req.file!.filename }
          db.sql.prepare("INSERT INTO jobs (id,input,title,state,created_at,updated_at,owner_id) VALUES (?,?,?,'queued',?,?,?)")
            .run(id, JSON.stringify(jobInput), input.title, now, now, owner.id)
        })
        queued = true
        res.status(202).json(db.job(id))
      } catch (error) { next(error) }
      finally {
        if (!queued && req.file) {
          try { unlinkSync(req.file.path) } catch { console.warn('Could not remove a temporary rejected upload.') }
        }
      }
    })
  })
}
