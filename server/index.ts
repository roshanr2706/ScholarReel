import { resolve } from 'node:path'
import { Database } from './db.js'
import { createApp } from './app.js'
import type { FixInput } from './fix-preview.js'
import { fakeStudyAI } from './study-ai.js'

function adminFromEnv() {
  const username = process.env.ADMIN_USERNAME?.trim(), password = process.env.ADMIN_PASSWORD
  if (username && password) return { username, password }
  if (process.env.NODE_ENV === 'production') {
    console.error('Set ADMIN_USERNAME and ADMIN_PASSWORD in .env.')
    process.exit(1)
  }
  console.warn('ADMIN_USERNAME/ADMIN_PASSWORD not set: using admin / admin-dev-password for local development.')
  return { username: 'admin', password: 'admin-dev-password' }
}

/** Local UI testing only: a canned fix preview, so no DeepSeek call is made. Ignored in production. */
const fakePlanner = process.env.SCHOLARREEL_FAKE_PLANNER === '1' && process.env.NODE_ENV !== 'production'
  ? async (input: FixInput) => ({ items: input.reports.slice(0, 1).map(r => ({ action: 'fix', change: 'Make this sentence clearer and correct.',
      beats: [r.beatIndex ?? 0], reportIds: [r.id] })), notChanging: input.reports.slice(1).map(r => ({ reportIds: [r.id], reason: 'This part looks right.' })) })
  : undefined

/** Local UI testing only: keyword topic matching and canned quiz cards, so no DeepSeek call is made. Ignored in production. */
const fakeStudy = process.env.SCHOLARREEL_FAKE_STUDY_AI === '1' && process.env.NODE_ENV !== 'production' ? fakeStudyAI : undefined

const admin = adminFromEnv()
const db = new Database(resolve(process.env.DATA_DIR || 'data'))
const app = createApp(db, { apiKey: process.env.DEEPSEEK_API_KEY, admin,
  deepseekBaseUrl: process.env.DEEPSEEK_BASE_URL, planFixes: fakePlanner, studyAI: fakeStudy, deepseekModel: process.env.DEEPSEEK_MODEL,
  allowedOrigins: (process.env.ALLOWED_ORIGINS || '').split(',').map(origin => origin.trim()).filter(Boolean), staticDir: resolve('dist') })
const server = app.listen(Number(process.env.PORT || 3000), '0.0.0.0', () => console.log('ScholarReel API listening'))
server.requestTimeout = 30 * 60 * 1000 // Allow large MP4 transfers over slower connections.
for (const signal of ['SIGTERM', 'SIGINT'] as const) process.on(signal, () => {
  server.close(() => { db.close(); process.exit(0) })
  setTimeout(() => process.exit(1), 10000).unref()
})
