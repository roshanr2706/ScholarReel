import { resolve } from 'node:path'
import { Database } from './db.js'
import { createApp } from './app.js'

const db = new Database(resolve(process.env.DATA_DIR || 'data'))
const app = createApp(db, { apiKey: process.env.DEEPSEEK_API_KEY,
  allowedOrigins: (process.env.ALLOWED_ORIGINS || '').split(',').map(origin => origin.trim()).filter(Boolean), staticDir: resolve('dist') })
const server = app.listen(Number(process.env.PORT || 3000), '0.0.0.0', () => console.log('ScholarReel API listening'))
server.requestTimeout = 30 * 60 * 1000 // Allow large MP4 transfers over slower connections.
for (const signal of ['SIGTERM', 'SIGINT'] as const) process.on(signal, () => {
  server.close(() => { db.close(); process.exit(0) })
  setTimeout(() => process.exit(1), 10000).unref()
})
