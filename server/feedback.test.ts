import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { DEFAULT_SAY_ROWS, addReel, closeFixtures, fixture } from './testkit.js'
import { reporterCount } from './feedback.js'

afterEach(closeFixtures)

const json = async (r: Response) => r.json()
const state = async (call: (p: string) => Promise<Response>) => json(await call('/api/state'))

async function world() {
  const f = await fixture()
  const sam = await f.userCaller('sam'), maya = await f.userCaller('maya')
  addReel(f.db, f.dir, 'pub', sam.user.id, 'published')
  return { ...f, sam, maya }
}

test('report pins a sentence, sets a dislike and drops a like', async () => {
  const { db, maya } = await world()
  await maya.call('/api/videos/pub/like', 'POST')
  const r = await maya.call('/api/videos/pub/reports', 'POST', { kind: 'confusing', sentenceIndex: 1, note: 'Which byte is low?' })
  assert.equal(r.status, 201)
  const body = await json(r)
  assert.equal(body.sentence, DEFAULT_SAY_ROWS[1].sentence)
  assert.equal(body.username, 'maya')
  assert.equal(body.state, 'open')
  assert.equal(db.sql.prepare('SELECT beat_index FROM reports').get()!.beat_index, 0)
  const s = await state(maya.call)
  assert.deepEqual([s.disliked, s.liked], [['pub'], []])
})

test('note rules and limits', async () => {
  const { db, dir, sam, maya } = await world()
  const post = (id: string, body: object) => maya.call(`/api/videos/${id}/reports`, 'POST', body)
  assert.equal((await post('pub', { kind: 'wrong_fact', sentenceIndex: 0 })).status, 400)
  assert.equal((await post('pub', { kind: 'confusing', sentenceIndex: 0, note: 'x'.repeat(501) })).status, 400)
  assert.equal((await post('pub', { kind: 'confusing', sentenceIndex: 9, note: 'out of range' })).status, 400)
  assert.equal((await post('pub', { kind: 'mispronounced', sentenceIndex: 2 })).status, 201)
  assert.deepEqual((await state(maya.call)).disliked, [])
  addReel(db, dir, 'up', sam.user.id, 'published', { origin: 'upload' })
  assert.equal((await post('up', { kind: 'visual', sentenceIndex: 0 })).status, 400)
  const ok = await post('up', { kind: 'visual', atSec: 4.5 })
  assert.equal(ok.status, 201)
  assert.equal((await json(ok)).atSec, 4.5)
})

test("author can't report own reel; drafts can't be reported", async () => {
  const { db, dir, sam, maya } = await world()
  const own = await sam.call('/api/videos/pub/reports', 'POST', { kind: 'visual', sentenceIndex: 0 })
  assert.equal(own.status, 403)
  assert.equal((await json(own)).error, "You can't report your own reel.")
  addReel(db, dir, 'draft', sam.user.id, 'draft')
  assert.equal((await maya.call('/api/videos/draft/reports', 'POST', { kind: 'visual', sentenceIndex: 0 })).status, 404)
})

// The admin can see drafts, so a report on one is refused with 409 rather than 404.
test('admin reporting a draft gets 409', async () => {
  const { db, dir, sam, call } = await world()
  addReel(db, dir, 'draft', sam.user.id, 'draft')
  const r = await call('/api/videos/draft/reports', 'POST', { kind: 'visual', sentenceIndex: 0 })
  assert.equal(r.status, 409)
  assert.equal((await json(r)).error, 'Only posted reels can be reported.')
})

test('one open report per sentence, even when sent twice at once', async () => {
  const { db, maya } = await world()
  const body = { kind: 'visual', sentenceIndex: 0 }
  const results = await Promise.all([maya.call('/api/videos/pub/reports', 'POST', body), maya.call('/api/videos/pub/reports', 'POST', body)])
  assert.deepEqual(results.map(r => r.status).sort(), [201, 409])
  const loser = results.find(r => r.status === 409)!
  assert.equal((await json(loser)).error, 'You already reported this sentence.')
  assert.equal(Number(db.sql.prepare('SELECT COUNT(*) n FROM reports').get()!.n), 1)
})

test('reports are public; counts are not', async () => {
  const { userCaller, sam, maya, call } = await world()
  await maya.call('/api/videos/pub/reports', 'POST', { kind: 'confusing', sentenceIndex: 0, note: 'Huh?' })
  const kim = await userCaller('kim')
  const list = await json(await kim.call('/api/videos/pub/reports'))
  assert.equal(list.length, 1)
  assert.equal(list[0].username, 'maya')
  assert.equal(list[0].mine, false)
  const seen = (s: { videos: { id: string; feedback?: { dislikes: number } }[] }) => s.videos.find(v => v.id === 'pub')!
  assert.equal('feedback' in seen(await state(kim.call)), false)
  assert.equal(seen(await state(sam.call)).feedback!.dislikes, 1)
  assert.ok(seen(await state(call)).feedback)
})

test("author reply closes once; others can't reply", async () => {
  const { sam, maya } = await world()
  const report = await json(await maya.call('/api/videos/pub/reports', 'POST', { kind: 'confusing', sentenceIndex: 0, note: 'Huh?' }))
  const reply = (call: typeof maya.call) => call(`/api/reports/${report.id}/reply`, 'POST', { text: 'Low byte means the least significant one.' })
  const other = await reply(maya.call)
  assert.equal(other.status, 403)
  assert.equal((await json(other)).error, 'Only the author can reply.')
  const ok = await reply(sam.call)
  assert.equal(ok.status, 200)
  assert.equal((await json(ok)).state, 'closed')
  const again = await reply(sam.call)
  assert.equal(again.status, 409)
  assert.equal((await json(again)).error, 'You already replied.')
  assert.deepEqual((await state(maya.call)).disliked, ['pub'])
})

test('reporterCount counts distinct non-author people', async () => {
  const { db, userCaller, sam, maya } = await world()
  const ali = await userCaller('ali'), kim = await userCaller('kim')
  await maya.call('/api/videos/pub/reports', 'POST', { kind: 'visual', sentenceIndex: 0 })
  await maya.call('/api/videos/pub/reports', 'POST', { kind: 'visual', sentenceIndex: 1 })
  const aliReport = await json(await ali.call('/api/videos/pub/reports', 'POST', { kind: 'visual', sentenceIndex: 0 }))
  await kim.call('/api/videos/pub/reports', 'POST', { kind: 'mispronounced', sentenceIndex: 0 })
  db.sql.prepare("INSERT INTO reports (id,video_id,user_id,kind,note,state,created_at) VALUES ('own','pub',?,'visual','','open',0)").run(sam.user.id)
  assert.equal(reporterCount(db, 'pub'), 2)
  db.sql.prepare("UPDATE reports SET state='addressed' WHERE id=?").run(aliReport.id)
  assert.equal(reporterCount(db, 'pub'), 1)
  db.sql.prepare("UPDATE reports SET state='closed' WHERE user_id=?").run(maya.user.id)
  assert.equal(reporterCount(db, 'pub'), 1)
})

test('like clears dislike; dislike route only removes', async () => {
  const { maya } = await world()
  await maya.call('/api/videos/pub/reports', 'POST', { kind: 'visual', sentenceIndex: 0 })
  assert.deepEqual(await json(await maya.call('/api/videos/pub/dislike', 'POST')), { active: false })
  assert.deepEqual((await state(maya.call)).disliked, [])
  assert.deepEqual(await json(await maya.call('/api/videos/pub/dislike', 'POST')), { active: false })
  assert.deepEqual((await state(maya.call)).disliked, [])
  await maya.call('/api/videos/pub/reports', 'POST', { kind: 'visual', sentenceIndex: 1 })
  await maya.call('/api/videos/pub/like', 'POST')
  const s = await state(maya.call)
  assert.deepEqual([s.disliked, s.liked], [[], ['pub']])
})
