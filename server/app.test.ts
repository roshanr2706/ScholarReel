import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdirSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { Database } from './db.js'
import { addReel, closeFixtures, fixture } from './testkit.js'
import { applySayTable, describeSay, orderByHook, searchVideos, shelf } from '../src/lib/engine.js'
import type { Video } from '../src/types.js'

afterEach(closeFixtures)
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
  db.sql.prepare('INSERT INTO courses (code, title) VALUES (?,?)').run('CPSC 213', 'Systems')
  const video = reel('test-reel')
  db.sql.prepare('INSERT INTO videos (id,course_code,status,metadata,created_at) VALUES (?,?,?,?,?)').run(video.id, video.courseCode, 'draft', JSON.stringify(video), video.createdAt)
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
test('search finds a course by its title as well as its code', () => {
  const reels = [{ ...reel('sys'), status: 'published' as const }]
  const titles = new Map([['CPSC 213', 'Introduction to Computer Systems']])
  assert.deepEqual(searchVideos(reels, 'computer systems', null, titles).map(v => v.id), ['sys'])
  assert.deepEqual(searchVideos(reels, 'cpsc213', null).map(v => v.id), ['sys'])
  assert.deepEqual(searchVideos(reels, 'computer systems', null).map(v => v.id), [])
})
test("the shelf holds only this person's own drafts and posts, and what they saved", () => {
  const theirs = { ...reel('theirs'), status: 'published' as const, mine: false }
  const mine = { ...reel('mine'), status: 'published' as const, mine: true }
  const draft = { ...reel('draft'), mine: true }
  const got = shelf([theirs, mine, draft], ['theirs'])
  assert.deepEqual([got.drafts, got.posted, got.saved].map(list => list.map(v => v.id)), [['draft'], ['mine'], ['theirs']])
})
test("a reel's source is a debug view, off until its setting is on", async () => {
  const { db, dir, userCaller } = await fixture()
  const sam = await userCaller('sam')
  addReel(db, dir, 'gen', sam.user.id, 'published')
  mkdirSync(join(dir, 'source'), { recursive: true })
  writeFileSync(join(dir, 'source', 'gen.py'), 'class Reel: pass\n')
  assert.equal((await (await sam.call('/api/state')).json()).showSource, false)
  assert.equal((await sam.call('/api/videos/gen/source')).status, 404)
  assert.equal((await sam.call('/api/settings', 'PUT', { showSource: true })).status, 200)
  assert.equal((await (await sam.call('/api/state')).json()).showSource, true)
  const shown = await sam.call('/api/videos/gen/source')
  assert.equal(shown.status, 200)
  assert.equal(await shown.text(), 'class Reel: pass\n')
  assert.equal((await sam.call('/api/settings', 'PUT', { showSource: 'yes' })).status, 400)
  addReel(db, dir, 'nosource', sam.user.id, 'published')
  const missing = await sam.call('/api/videos/nosource/source')
  assert.equal(missing.status, 404)
  assert.deepEqual(await missing.json(), { error: 'Not found.' })  // never the server's file path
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
  const large = await upload(form('large.mp4', 2048))
  assert.equal(large.status, 413)
  assert.match((await large.json()).error, /not full lecture recordings/)
  assert.deepEqual(readdirSync(join(dir, 'uploads')), [])
  assert.deepEqual(db.jobs(), [])
})
test('SAY uses shared substitutions; feed alternates hooks', () => {
  assert.equal(applySayTable('MESI uses %rax and irmovq at 0x01020304.'), 'M E S I uses register R A X and immediate to register move Q at hex 01 02 03 04.')
  assert.deepEqual(orderByHook([reel('a'), reel('b'), reel('c', 'puzzle')]).map(v => v.id), ['a', 'c', 'b'])
  const ordered = orderByHook([reel('a', 'question'), reel('b', 'puzzle'), reel('c'), reel('d'), reel('e')])
  assert.ok(ordered.every((video, i) => i === 0 || video.hookStyle !== ordered[i - 1].hookStyle))
})

test('describeSay shows phoneme overrides in plain words', () => {
  assert.equal(describeSay('Read [endianness](/ˈɛndiənnəs/) first.'), 'Read endianness (ˈɛndiənnəs) first.')
  assert.equal(describeSay('Use H to N L.'), 'Use H to N L.')
})

test("a member can't rename a course that already has a title; an admin can", async () => {
  const { call, userCaller } = await fixture()
  const maya = await userCaller('maya')
  const title = async (code: string) => (await (await call('/api/state')).json()).courses.find((c: { code: string }) => c.code === code)?.title
  await call('/api/courses', 'POST', { code: 'math200', title: 'Calculus' })
  assert.equal((await maya.call('/api/courses', 'POST', { code: 'MATH 200', title: 'Defaced' })).status, 201)
  assert.equal(await title('MATH 200'), 'Calculus')
  await call('/api/courses', 'POST', { code: 'MATH 200', title: 'Calculus I' })
  assert.equal(await title('MATH 200'), 'Calculus I')
  await maya.call('/api/courses', 'POST', { code: 'ZZZZ 999', title: 'A new course' })  // a new course: the member names it
  assert.equal(await title('ZZZZ 999'), 'A new course')
})
