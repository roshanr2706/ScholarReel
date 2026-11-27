import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import type { Database } from './db.js'
import { closeFixtures, fixture } from './testkit.js'

afterEach(closeFixtures)

function addReel(db: Database, dir: string, id: string, owner: string, status: 'draft' | 'published') {
  db.sql.prepare('INSERT OR IGNORE INTO courses VALUES (?,?)').run('CPSC 213', 'Systems')
  const meta = { id, courseCode: 'CPSC 213', series: 'Memory', episode: 1, total: 1, title: id, hookStyle: 'problem',
    topics: [], beats: [], likes: 0, createdAt: Date.now(), mediaUrl: `/media/${id}.mp4` }
  db.sql.prepare('INSERT INTO videos (id,course_code,status,metadata,created_at,owner_id) VALUES (?,?,?,?,?,?)')
    .run(id, 'CPSC 213', status, JSON.stringify(meta), meta.createdAt, owner)
  writeFileSync(join(dir, 'media', `${id}.mp4`), Buffer.alloc(10, 1))
}
const state = async (call: (p: string) => Promise<Response>) => (await call('/api/state')).json()

test('likes, saves, courses and voice belong to each person', async () => {
  const { db, dir, userCaller } = await fixture()
  const a = await userCaller('maya'), b = await userCaller('sam')
  addReel(db, dir, 'pub', a.user.id, 'published')
  await a.call('/api/videos/pub/like', 'POST')
  await a.call('/api/videos/pub/save', 'POST')
  await a.call('/api/courses', 'POST', { code: 'math200', title: 'Calculus' })
  await a.call('/api/settings', 'PUT', { voice: 'am_adam' })
  const sa = await state(a.call), sb = await state(b.call)
  assert.deepEqual([sa.liked, sa.saved, sa.myCourses, sa.voice], [['pub'], ['pub'], ['MATH 200'], 'am_adam'])
  assert.deepEqual([sb.liked, sb.saved, sb.myCourses, sb.voice], [[], [], [], 'af_heart'])
  assert.equal(sb.user.username, 'sam')
  assert.ok(sb.courses.some((c: { code: string }) => c.code === 'MATH 200')) // the catalog stays shared
  const reelOf = (s: { videos: { id: string; authorName: string; mine: boolean }[] }) => s.videos.find(v => v.id === 'pub')!
  assert.deepEqual([reelOf(sa).authorName, reelOf(sa).mine, reelOf(sb).mine], ['maya', true, false])
})

test("someone else's draft is invisible; their published reel can't be removed by you", async () => {
  const { db, dir, userCaller } = await fixture()
  const a = await userCaller('maya'), b = await userCaller('sam')
  addReel(db, dir, 'draft1', a.user.id, 'draft')
  addReel(db, dir, 'pub1', a.user.id, 'published')
  assert.ok((await state(a.call)).videos.some((v: { id: string }) => v.id === 'draft1'))
  assert.ok(!(await state(b.call)).videos.some((v: { id: string }) => v.id === 'draft1'))
  for (const [path, method] of [['/api/videos/draft1', 'GET'], ['/api/videos/draft1/like', 'POST'], ['/api/videos/draft1/publish', 'POST'],
    ['/media/draft1.mp4', 'GET'], ['/api/videos/draft1', 'DELETE']] as const)
    assert.equal((await b.call(path, method)).status, 404, `${method} ${path}`)
  const denied = await b.call('/api/videos/pub1', 'DELETE')
  assert.equal(denied.status, 403)
  assert.equal((await denied.json()).error, 'You can only remove reels you made.')
  assert.equal((await b.call('/media/pub1.mp4')).status, 200)
})

test('removing your own reel hides it from everyone but keeps the files; the admin still sees it', async () => {
  const { db, dir, call, userCaller } = await fixture()
  const a = await userCaller('maya'), b = await userCaller('sam')
  addReel(db, dir, 'gone', a.user.id, 'published')
  assert.equal((await a.call('/api/videos/gone', 'DELETE')).status, 204)
  for (const who of [a.call, b.call]) {
    assert.ok(!(await state(who)).videos.some((v: { id: string }) => v.id === 'gone'))
    assert.equal((await who('/api/videos/gone')).status, 404)
    assert.equal((await who('/media/gone.mp4')).status, 404)
  }
  assert.equal((await call('/api/videos/gone')).status, 200)
  assert.ok(existsSync(join(dir, 'media', 'gone.mp4')))
  assert.ok(db.sql.prepare('SELECT removed_at FROM videos WHERE id=?').get('gone')!.removed_at)
})

test('only the author or the admin publishes a draft', async () => {
  const { db, dir, call, userCaller } = await fixture()
  const a = await userCaller('maya')
  addReel(db, dir, 'd2', a.user.id, 'draft')
  assert.equal((await a.call('/api/videos/d2/publish', 'POST')).status, 200)
  addReel(db, dir, 'd3', a.user.id, 'draft')
  assert.equal((await call('/api/videos/d3/publish', 'POST')).status, 200)
})

test('jobs and uploads are owned by whoever made them; uploads need the generation switch', async () => {
  const { db, userCaller, upload, cookieOf, login } = await fixture('test-key')
  const maker = await userCaller('maker', { canGenerate: true })
  const job = await (await maker.call('/api/jobs', 'POST', { courseCode: 'cpsc213', voice: 'af_heart',
    rawNotes: 'Memory stores bytes in a defined order. Explain how little endian storage works.' })).json()
  assert.equal(db.sql.prepare('SELECT owner_id FROM jobs WHERE id=?').get(job.id)!.owner_id, maker.user.id)
  await maker.call('/api/settings', 'PUT', { voice: 'am_adam' })
  const form = () => {
    const body = new FormData()
    body.append('title', 'Prepared'); body.append('courseCode', 'cpsc213')
    body.append('video', new Blob(['x']), 'ready.mp4')
    return body
  }
  const makerCookie = cookieOf(await login('maker', 'maker-password'))!
  const queued = await (await upload(form(), makerCookie)).json()
  const row = db.sql.prepare('SELECT owner_id,input FROM jobs WHERE id=?').get(queued.id)!
  assert.equal(row.owner_id, maker.user.id)
  assert.equal(JSON.parse(row.input as string).voice, 'am_adam')
  await userCaller('viewer')
  const denied = await upload(form(), cookieOf(await login('viewer', 'viewer-password'))!)
  assert.equal(denied.status, 403)
  assert.equal((await denied.json()).error, "Your account can't upload videos yet. Ask the admin.")
  assert.equal((await state(maker.call)).jobs.length, 2)
  assert.equal((await state((await userCaller('other')).call)).jobs.length, 0)
})
