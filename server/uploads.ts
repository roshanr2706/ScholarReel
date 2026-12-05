import type { Express } from 'express'
import multer from 'multer'
import { randomUUID } from 'node:crypto'
import { unlinkSync } from 'node:fs'
import { join } from 'node:path'
import { z } from 'zod'
import type { Database } from './db.js'
import { userById, type User } from './auth.js'
import { HOOKS, normalizeCourseCode } from '../src/lib/engine.js'

export const MAX_UPLOAD_BYTES = 100 * 1024 * 1024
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
}).refine(input => input.episode <= input.total, { message: 'Episode cannot exceed the series total.' })

export function mountUploadRoutes(app: Express, db: Database, maxBytes = MAX_UPLOAD_BYTES,
  mayUpload: (user: User) => boolean = () => false) {
  const upload = multer({
    storage: multer.diskStorage({
      destination: join(db.dataDir, 'uploads'),
      filename: (_req, _file, done) => done(null, `${randomUUID()}.mp4`),
    }),
    limits: { fileSize: maxBytes, files: 1, fields: 8, fieldSize: 2048, parts: 9 },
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
            ? `The video is too large. Maximum size is ${Math.round(maxBytes / 1024 / 1024)} MB.`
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
          db.sql.prepare('INSERT OR IGNORE INTO courses VALUES (?,?)').run(input.courseCode, input.courseTitle || input.courseCode)
          const owner = userById(db, req.user!.id)!
          const jobInput = { ...input, ...(version ? { version } : {}), kind: 'upload', voice: owner.settings.voice, uploadFile: req.file!.filename }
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
