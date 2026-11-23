import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import type { Server } from 'node:http'
import type { AddressInfo } from 'node:net'
import { Database } from './db.js'
import { createApp } from './app.js'
import { applySayTable, orderByHook } from '../src/lib/engine.js'
import type { Video } from '../src/types.js'

const cleanup: (() => Promise<void>)[] = []
afterEach(async () => { for (const action of cleanup.splice(0)) await action() })
async function fixture(apiKey?: string, maxUploadBytes?: number) {
  const dir = mkdtempSync(join(tmpdir(), 'scholarreel-'))
  const db = new Database(dir)
  const server: Server = await new Promise(resolve => {
    const server = createApp(db, { apiKey, maxUploadBytes, allowedOrigins: ['https://frontend.example'] }).listen(0, '127.0.0.1', () => resolve(server))
  })
  cleanup.push(async () => { await new Promise<void>(resolve => server.close(() => resolve())); db.close(); rmSync(dir, { recursive: true, force: true }) })
  const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`
  const call = (path: string, method = 'GET', body?: unknown, headers?: Record<string, string>) => fetch(url + path, {
    method, headers: { 'Content-Type': 'application/json', ...headers }, ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  })
  const upload = (form: FormData) => fetch(url + '/api/videos/upload', { method: 'POST', body: form })
  return { db, dir, call, upload }
}
const input = { courseCode: 'cpsc213', courseTitle: 'Systems', voice: 'af_heart', rawNotes: 'Memory stores bytes in a defined order. Explain how little endian storage works.' }
const reel = (id: string, hookStyle: Video['hookStyle'] = 'problem'): Video => ({ id, courseCode: 'CPSC 213', series: 'Memory', title: 'Byte order',
  episode: 1, total: 1, hookStyle, topics: ['bytes'], beats: [], status: 'draft', likes: 0, createdAt: Date.now() })

test('no key means no simulated jobs or seed videos', async () => {
  const { call } = await fixture()
  const state = await (await call('/api/state')).json()
  assert.deepEqual(state.videos, [])
  assert.equal(state.generationEnabled, false)
  assert.equal((await call('/api/jobs', 'POST', input)).status, 503)
  assert.deepEqual(await (await call('/api/jobs')).json(), [])
})
test('jobs persist across connections; input and hooks are validated', async () => {
  const { call, db, dir } = await fixture('test-key')
  assert.equal((await call('/api/jobs', 'POST', { ...input, voice: 'browser' })).status, 400)
  const first = await (await call('/api/jobs', 'POST', input)).json()
  assert.equal(first.state, 'queued')
  assert.equal(first.courseCode, 'CPSC 213')
  const second = await (await call('/api/jobs', 'POST', input)).json()
  const stored = db.sql.prepare('SELECT input FROM jobs ORDER BY created_at,id').all()
  assert.notEqual(JSON.parse(stored[0].input as string).hookStyle, JSON.parse(stored[1].input as string).hookStyle)
  const reopened = new Database(dir)
  assert.equal(reopened.job(first.id)?.state, 'queued')
  reopened.close()
  assert.equal((await call(`/api/jobs/${second.id}`, 'DELETE')).status, 409)
})
test('draft privacy, explicit publication, ranges, saves and deletion', async () => {
  const { call, db, dir } = await fixture()
  db.sql.prepare('INSERT INTO courses VALUES (?,?)').run('CPSC 213', 'Systems')
  const video = reel('test-reel')
  db.sql.prepare('INSERT INTO videos VALUES (?,?,?,?,?)').run(video.id, video.courseCode, 'draft', JSON.stringify(video), video.createdAt)
  assert.deepEqual(await (await call('/api/feed')).json(), [])
  assert.deepEqual((await (await call('/api/search?q=bytes')).json()).videos, [])
  assert.equal((await call(`/api/videos/${video.id}/publish`, 'POST')).status, 409)
  writeFileSync(join(dir, 'media', `${video.id}.mp4`), Buffer.alloc(100, 42))
  assert.equal((await call(`/api/videos/${video.id}/publish`, 'POST')).status, 200)
  assert.equal((await (await call('/api/feed')).json()).length, 1)
  await call('/api/settings', 'PUT', { myCourses: ['cpsc213', 'CPSC 213'] })
  assert.equal((await (await call('/api/feed?scope=mine')).json()).length, 1)
  const range = await call(`/media/${video.id}.mp4`, 'GET', undefined, { Range: 'bytes=10-19' })
  assert.equal(range.status, 206)
  assert.equal(range.headers.get('content-range'), 'bytes 10-19/100')
  assert.equal((await range.arrayBuffer()).byteLength, 10)
  assert.equal((await call(`/media/${video.id}.mp4`, 'GET', undefined, { Range: 'bytes=200-300' })).status, 416)
  await call(`/api/videos/${video.id}/save`, 'POST')
  await call(`/api/videos/${video.id}/like`, 'POST')
  assert.deepEqual((await (await call('/api/state')).json()).saved, [video.id])
  await call(`/api/videos/${video.id}`, 'DELETE')
  assert.deepEqual((await (await call('/api/state')).json()).liked, [])
  assert.equal((await call(`/media/${video.id}.mp4`)).status, 404)
})
test('settings are normalized and cross-origin writes are restricted', async () => {
  const { call } = await fixture()
  assert.equal((await call('/api/courses', 'POST', { code: 'math200', title: 'Calculus' })).status, 201)
  assert.equal((await (await call('/api/state')).json()).myCourses[0], 'MATH 200')
  assert.equal((await call('/api/settings', 'PUT', { voice: 'am_adam' }, { Origin: 'https://evil.example' })).status, 403)
  const good = await call('/api/settings', 'PUT', { voice: 'am_adam' }, { Origin: 'https://frontend.example' })
  assert.equal(good.status, 200)
  assert.equal(good.headers.get('access-control-allow-origin'), 'https://frontend.example')
  assert.equal((await call('/api/feed?scope=invalid')).status, 400)
})
test('regeneration preserves the original and applies requested voice/hook', async () => {
  const { db, call } = await fixture('test-key')
  const original = await (await call('/api/jobs', 'POST', input)).json()
  const video = reel('original')
  db.sql.prepare('INSERT INTO videos VALUES (?,?,?,?,?)').run(video.id, video.courseCode, 'draft', JSON.stringify(video), video.createdAt)
  db.sql.prepare("UPDATE jobs SET state='draft',video_id=? WHERE id=?").run(video.id, original.id)
  const response = await call(`/api/videos/${video.id}/regenerate`, 'POST', { voice: 'am_adam', hookStyle: 'analogy' })
  assert.equal(response.status, 202)
  const next = await response.json()
  const stored = JSON.parse(db.sql.prepare('SELECT input FROM jobs WHERE id=?').get(next.id)!.input as string)
  assert.equal(stored.rawNotes, input.rawNotes)
  assert.equal(stored.voice, 'am_adam')
  assert.equal(stored.hookStyle, 'analogy')
  assert.equal(db.video(video.id)?.status, 'draft')
})
test('finished videos can be queued without an API key, with metadata and persistent disk storage', async () => {
  const { db, dir, upload } = await fixture()
  const body = new FormData()
  body.append('title', 'Prepared byte order lesson')
  body.append('courseCode', 'cpsc213')
  body.append('series', 'Memory')
  body.append('episode', '2')
  body.append('total', '10')
  body.append('video', new Blob(['fixture; worker validates its contents'], { type: 'video/mp4' }), 'ready.mp4')
  const response = await upload(body)
  assert.equal(response.status, 202)
  const job = await response.json()
  assert.equal(job.kind, 'upload')
  assert.equal(job.state, 'queued')
  assert.equal(job.courseCode, 'CPSC 213')
  const stored = JSON.parse(db.sql.prepare('SELECT input FROM jobs WHERE id=?').get(job.id)!.input as string)
  assert.equal(stored.episode, 2)
  assert.equal(stored.total, 10)
  assert.match(stored.uploadFile, /^[0-9a-f-]{36}\.mp4$/)
  assert.deepEqual(readdirSync(join(dir, 'uploads')), [stored.uploadFile])
})
test('upload validation removes rejected files and enforces the size limit', async () => {
  const { dir, db, upload } = await fixture(undefined, 1024)
  const form = (name: string, bytes: number, code = 'CPSC 213') => {
    const body = new FormData()
    body.append('title', 'Upload test')
    body.append('courseCode', code)
    body.append('video', new Blob([new Uint8Array(bytes)]), name)
    return body
  }
  assert.equal((await upload(form('bad.txt', 10))).status, 400)
  assert.equal((await upload(form('bad.mp4', 10, 'invalid'))).status, 400)
  assert.equal((await upload(form('empty.mp4', 0))).status, 400)
  assert.equal((await upload(form('large.mp4', 2048))).status, 413)
  assert.deepEqual(readdirSync(join(dir, 'uploads')), [])
  assert.deepEqual(db.jobs(), [])
})
test('SAY uses shared substitutions; feed alternates hooks', () => {
  assert.equal(applySayTable('MESI uses %rax and irmovq at 0x01020304.'), 'M E S I uses register R A X and immediate to register move Q at hex 01 02 03 04.')
  assert.deepEqual(orderByHook([reel('a'), reel('b'), reel('c', 'puzzle')]).map(v => v.id), ['a', 'c', 'b'])
  const ordered = orderByHook([reel('a', 'question'), reel('b', 'puzzle'), reel('c'), reel('d'), reel('e')])
  assert.ok(ordered.every((video, i) => i === 0 || video.hookStyle !== ordered[i - 1].hookStyle))
})
