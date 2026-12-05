import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { DEFAULT_SAY_ROWS, ADMIN, addReel, closeFixtures, fixture } from './testkit.js'

afterEach(closeFixtures)

const form = (fields: Record<string, string>) => {
  const body = new FormData()
  body.append('title', 'Fixed lesson')
  body.append('courseCode', 'CPSC 213')
  for (const [key, value] of Object.entries(fields)) body.append(key, value)
  body.append('video', new Blob(['fixture; worker validates its contents'], { type: 'video/mp4' }), 'fixed.mp4')
  return body
}
const adminId = (db: Awaited<ReturnType<typeof fixture>>['db']) =>
  db.sql.prepare('SELECT id FROM users WHERE username=?').get(ADMIN.username)!.id as string

test('a fixed upload replaces its reel as the next version', async () => {
  const { db, dir, upload } = await fixture()
  const id = '11111111-1111-4111-8111-111111111111'
  addReel(db, dir, id, adminId(db), 'published', { origin: 'upload', meta: { version: 2 } })
  const response = await upload(form({ replaces: id }))
  assert.equal(response.status, 202)
  const stored = JSON.parse(db.sql.prepare('SELECT input FROM jobs').get()!.input as string)
  assert.deepEqual([stored.replaces, stored.version], [id, 3])
  // One new version at a time.
  const again = await upload(form({ replaces: id }))
  assert.equal(again.status, 409)
  assert.equal((await again.json()).error, 'A new version of this reel is already on its way.')
})

test("only a current reel of the uploader's can be replaced", async () => {
  const { db, dir, upload, userCaller } = await fixture()
  const sam = await userCaller('sam')
  const theirs = '22222222-2222-4222-8222-222222222222', old = '33333333-3333-4333-8333-333333333333'
  addReel(db, dir, theirs, sam.user.id, 'published', { origin: 'upload' })
  addReel(db, dir, old, adminId(db), 'published', { origin: 'upload' })
  db.sql.prepare('UPDATE videos SET replaced_by=? WHERE id=?').run(theirs, old)
  for (const id of [theirs, old, '44444444-4444-4444-8444-444444444444']) {
    const response = await upload(form({ replaces: id }))
    assert.equal(response.status, 409, id)
  }
  assert.equal((await upload(form({ replaces: 'not-a-uuid' }))).status, 400)
  assert.equal(db.sql.prepare('SELECT COUNT(*) AS n FROM jobs').get()!.n, 0)
})

test('a transcribed upload takes sentence reports like a generated reel', async () => {
  const { db, dir, userCaller } = await fixture()
  const sam = await userCaller('sam'), maya = await userCaller('maya')
  addReel(db, dir, 'heard', sam.user.id, 'published', { origin: 'upload', meta: { sayRows: DEFAULT_SAY_ROWS } })
  const report = await maya.call('/api/videos/heard/reports', 'POST', { kind: 'confusing', sentenceIndex: 1, note: 'Which byte?' })
  assert.equal(report.status, 201)
  assert.equal((await report.json()).sentence, DEFAULT_SAY_ROWS[1].sentence)
})
