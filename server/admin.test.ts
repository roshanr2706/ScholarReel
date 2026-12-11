import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { addReel, closeFixtures, fixture } from './testkit.js'

afterEach(closeFixtures)

const notes = { courseCode: 'cpsc213', courseTitle: 'Systems', voice: 'af_heart',
  rawNotes: 'Byte order\nMemory stores bytes in a defined order. Explain how little endian storage works.' }

test('without the switch, people send requests instead of starting jobs', async () => {
  const { userCaller } = await fixture('test-key')
  const { call } = await userCaller('maya')
  const direct = await call('/api/jobs', 'POST', notes)
  assert.equal(direct.status, 403)
  assert.equal((await direct.json()).error, 'Your account sends requests instead. Use Request a reel.')
  const sent = await call('/api/requests', 'POST', notes)
  assert.equal(sent.status, 202)
  const state = await (await call('/api/state')).json()
  assert.deepEqual(state.requests.map((r: { title: string; state: string }) => [r.title, r.state]), [['Byte order', 'pending']])
  assert.equal(state.user.canGenerate, false)
  for (let i = 0; i < 4; i++) await call('/api/requests', 'POST', notes)
  const full = await call('/api/requests', 'POST', notes)
  assert.equal(full.status, 429)
  assert.equal((await full.json()).error, 'You already have 5 requests waiting.')
})

test('the admin approves a request into a job owned by the requester, or declines with a reason', async () => {
  const { call, db, userCaller } = await fixture('test-key')
  const maya = await userCaller('maya')
  const first = await (await maya.call('/api/requests', 'POST', notes)).json()
  const second = await (await maya.call('/api/requests', 'POST', notes)).json()
  const pending = await (await call('/api/admin/requests?state=pending')).json()
  assert.equal(pending.length, 2)
  assert.equal(pending[0].username, 'maya')
  assert.ok(pending[0].notesPreview.length <= 300)
  const approved = await call(`/api/admin/requests/${first.id}/approve`, 'POST')
  assert.equal(approved.status, 200)
  assert.equal((await call(`/api/admin/requests/${first.id}/approve`, 'POST')).status, 409)
  const jobId = db.sql.prepare('SELECT job_id FROM requests WHERE id=?').get(first.id)!.job_id as string
  assert.equal(db.sql.prepare('SELECT owner_id FROM jobs WHERE id=?').get(jobId)!.owner_id, maya.user.id)
  assert.equal((await call(`/api/admin/requests/${second.id}/decline`, 'POST', { reason: 'Notes are too short to explain well.' })).status, 200)
  const state = await (await maya.call('/api/state')).json()
  const byId = Object.fromEntries(state.requests.map((r: { id: string }) => [r.id, r]))
  assert.equal(byId[first.id].state, 'approved')
  assert.equal(byId[second.id].reason, 'Notes are too short to explain well.')
  assert.equal(state.jobs[0].id, jobId)
})

test('the switch turns generation on and off per person', async () => {
  const { call, userCaller } = await fixture('test-key')
  const maya = await userCaller('maya')
  assert.equal((await call(`/api/admin/users/${maya.user.id}`, 'PATCH', { canGenerate: true })).status, 200)
  assert.equal((await maya.call('/api/state').then(r => r.json())).user.canGenerate, true)
  assert.equal((await maya.call('/api/jobs', 'POST', notes)).status, 202)
  await call(`/api/admin/users/${maya.user.id}`, 'PATCH', { canGenerate: false })
  assert.equal((await maya.call('/api/jobs', 'POST', notes)).status, 403)
})

test('the people list never includes passwords; disabling ends sessions; the admin cannot lock themselves out', async () => {
  const { call, userCaller, db } = await fixture('test-key')
  const maya = await userCaller('maya')
  const text = await (await call('/api/admin/users')).text()
  assert.doesNotMatch(text, /password|hash|scrypt/i)
  const people = JSON.parse(text)
  assert.deepEqual(Object.keys(people[0]).sort(), ['canGenerate', 'createdAt', 'dailyLimit', 'disabled', 'id', 'isAdmin', 'lastActiveAt', 'reelCount', 'username'])
  assert.equal((await call(`/api/admin/users/${maya.user.id}`, 'PATCH', { disabled: true })).status, 200)
  assert.equal((await maya.call('/api/state')).status, 401)
  const admin = people.find((p: { isAdmin: boolean }) => p.isAdmin)
  assert.equal((await call(`/api/admin/users/${admin.id}`, 'PATCH', { disabled: true })).status, 400)
  assert.equal((await call(`/api/admin/users/${admin.id}`, 'PATCH', { canGenerate: false })).status, 400)
  assert.equal(Number(db.sql.prepare('SELECT COUNT(*) n FROM sessions WHERE user_id=?').get(maya.user.id)!.n), 0)
})

test('removed reels can be listed and restored by the admin', async () => {
  const { call, db, dir, userCaller } = await fixture()
  const maya = await userCaller('maya')
  db.sql.prepare('INSERT OR IGNORE INTO courses (code, title) VALUES (?,?)').run('CPSC 213', 'Systems')
  db.sql.prepare('INSERT INTO videos (id,course_code,status,metadata,created_at,owner_id) VALUES (?,?,?,?,?,?)')
    .run('r1', 'CPSC 213', 'published', JSON.stringify({ id: 'r1', courseCode: 'CPSC 213', title: 'Gone', beats: [] }), 1, maya.user.id)
  writeFileSync(join(dir, 'media', 'r1.mp4'), Buffer.alloc(5))
  await maya.call('/api/videos/r1', 'DELETE')
  const removed = await (await call('/api/admin/removed')).json()
  assert.deepEqual(removed.map((v: { id: string; authorName: string }) => [v.id, v.authorName]), [['r1', 'maya']])
  assert.equal((await call('/api/admin/videos/r1/restore', 'POST')).status, 200)
  assert.equal((await maya.call('/media/r1.mp4')).status, 200)
})

test('every admin route refuses non-admins', async () => {
  const { userCaller } = await fixture()
  const { call } = await userCaller('maya')
  for (const [method, path] of [['GET', '/api/admin/users'], ['PATCH', '/api/admin/users/x'], ['GET', '/api/admin/requests'],
    ['POST', '/api/admin/requests/x/approve'], ['POST', '/api/admin/requests/x/decline'], ['GET', '/api/admin/removed'],
    ['POST', '/api/admin/videos/x/restore'], ['POST', '/api/admin/invites'], ['POST', '/api/admin/users/x/reset-link'], ['GET', '/api/admin/users/x/videos']])
    assert.equal((await call(path, method, method === 'GET' ? undefined : {})).status, 403, `${method} ${path}`)
})

test('admin fixes a mispronunciation and closes its reports', async () => {
  const { db, dir, call, userCaller } = await fixture()
  const sam = await userCaller('sam'), maya = await userCaller('maya')
  addReel(db, dir, 'pub', sam.user.id, 'published')
  const report = await (await maya.call('/api/videos/pub/reports', 'POST', { kind: 'mispronounced', sentenceIndex: 1, note: 'endian' })).json()
  assert.equal((await maya.call('/api/admin/pronunciations')).status, 403)
  const open = await (await call('/api/admin/pronunciations')).json()
  assert.deepEqual(open.map((r: { id: string; videoTitle: string }) => [r.id, r.videoTitle]), [[report.id, 'pub']])
  assert.equal((await call('/api/admin/pronunciations', 'POST', { term: 'en[dian', say: 'x', reportIds: [] })).status, 400)
  const fixed = await call('/api/admin/pronunciations', 'POST', { term: 'Endian', say: 'en dee an', reportIds: [report.id] })
  assert.equal(fixed.status, 200)
  assert.deepEqual(await (await call('/api/admin/pronunciations')).json(), [])
  assert.equal(db.sql.prepare('SELECT say FROM pronunciation_fixes WHERE term=?').get('endian')!.say, 'en dee an')
  const after = db.sql.prepare('SELECT state, reply, reply_by FROM reports WHERE id=?').get(report.id)!
  assert.deepEqual([after.state, after.reply, after.reply_by], ['closed', 'Fixed: Endian now sounds like en dee an', 'root'])
  const other = await (await maya.call('/api/videos/pub/reports', 'POST', { kind: 'mispronounced', sentenceIndex: 2 })).json()
  assert.equal((await call(`/api/admin/reports/${other.id}/close`, 'POST', { reason: 'Sounds fine to me.' })).status, 200)
  assert.equal(db.sql.prepare('SELECT state FROM reports WHERE id=?').get(other.id)!.state, 'closed')
})

test('threshold setting', async () => {
  const { call, userCaller } = await fixture()
  const maya = await userCaller('maya')
  assert.deepEqual(await (await call('/api/admin/settings')).json(), { feedbackThreshold: 3 })
  assert.equal((await call('/api/admin/settings', 'PUT', { feedbackThreshold: 2 })).status, 200)
  assert.deepEqual(await (await call('/api/admin/settings')).json(), { feedbackThreshold: 2 })
  assert.equal((await call('/api/admin/settings', 'PUT', { feedbackThreshold: 0 })).status, 400)
  assert.equal((await call('/api/admin/settings', 'PUT', { feedbackThreshold: 51 })).status, 400)
  assert.equal((await maya.call('/api/admin/settings', 'PUT', { feedbackThreshold: 4 })).status, 403)
})

test('admin quiz tools: list, rename, date, merge, delete, clear tags', async () => {
  const f = await fixture()
  const sam = await f.userCaller('sam'), maya = await f.userCaller('maya')
  addReel(f.db, f.dir, 'pub', sam.user.id, 'published')
  const make = async (call: typeof sam.call, name: string, date = '2099-12-03') =>
    (await call('/api/study/quizzes', 'POST', { courseCode: 'CPSC 213', name, date, force: true })).json()
  const a = await make(sam.call, 'Quiz 4'), b = await make(maya.call, 'Quizz 4', '2099-12-04')
  await sam.call(`/api/study/quizzes/${a.id}/tags/pub`, 'PUT')
  await maya.call(`/api/study/quizzes/${b.id}/tags/pub`, 'PUT')
  await sam.call(`/api/study/quizzes/${b.id}/topics`, 'POST', { topics: ['Byte order'] })
  assert.equal((await maya.call('/api/admin/quizzes')).status, 403)
  const list = await (await f.call('/api/admin/quizzes')).json()
  assert.deepEqual(list.map((q: { name: string; members: number; reels: number; createdBy: string }) => [q.name, q.members, q.reels, q.createdBy]),
    [['Quiz 4', 1, 1, 'sam'], ['Quizz 4', 1, 1, 'maya']])
  assert.equal((await f.call(`/api/admin/quizzes/${b.id}`, 'PATCH', { name: 'q4' })).status, 409)
  await f.call(`/api/admin/quizzes/${a.id}`, 'PATCH', { date: '2099-12-10' })
  assert.equal((await (await sam.call(`/api/study/quizzes/${a.id}`)).json()).quiz.date, '2099-12-10')
  assert.equal((await f.call(`/api/admin/quizzes/${b.id}/merge`, 'POST', { into: a.id })).status, 200)
  const merged = await (await sam.call(`/api/study/quizzes/${a.id}`)).json()
  assert.deepEqual([merged.quiz.members, merged.reels[0].voters, merged.topics.length], [2, 2, 1])
  assert.equal((await sam.call(`/api/study/quizzes/${b.id}`)).status, 404)
  assert.deepEqual(await (await f.call(`/api/admin/users/${maya.user.id}/tags`, 'DELETE')).json(), { removed: 1 })
  assert.equal((await (await sam.call(`/api/study/quizzes/${a.id}`)).json()).reels[0].voters, 1)
  assert.equal((await f.call(`/api/admin/quizzes/${a.id}`, 'DELETE')).status, 204)
  assert.equal(f.db.sql.prepare('SELECT COUNT(*) n FROM classifications').get()!.n, 0)
})

test('a daily limit turns making into requesting once the day is used, and the admin can lift it', async () => {
  const { call, userCaller } = await fixture('test-key')
  const maya = await userCaller('maya')
  const path = `/api/admin/users/${maya.user.id}`
  assert.equal((await call(path, 'PATCH', { dailyLimit: 2 })).status, 400)  // generation is still off
  assert.equal((await call(path, 'PATCH', { canGenerate: true, dailyLimit: 1 })).status, 200)
  const listed = (await (await call('/api/admin/users')).json()).find((p: { id: string }) => p.id === maya.user.id)
  assert.equal(listed.dailyLimit, 1)
  assert.deepEqual((await maya.call('/api/state').then(r => r.json())).user.dailyLimit, { perDay: 1, usedToday: 0 })
  assert.equal((await maya.call('/api/jobs', 'POST', notes)).status, 202)
  const after = (await maya.call('/api/state').then(r => r.json())).user
  assert.equal(after.canGenerate, false)
  assert.equal(after.entitlement, 'request')
  assert.deepEqual(after.dailyLimit, { perDay: 1, usedToday: 1 })
  assert.equal((await maya.call('/api/jobs', 'POST', notes)).status, 403)
  await call(path, 'PATCH', { canGenerate: false })
  await call(path, 'PATCH', { canGenerate: true })  // switching back on keeps the limit
  assert.equal((await (await call('/api/admin/users')).json()).find((p: { id: string }) => p.id === maya.user.id).dailyLimit, 1)
  assert.equal((await call(path, 'PATCH', { dailyLimit: null })).status, 200)
  assert.equal((await maya.call('/api/state').then(r => r.json())).user.dailyLimit, undefined)
  assert.equal((await maya.call('/api/jobs', 'POST', notes)).status, 202)
  const admin = (await (await call('/api/admin/users')).json()).find((p: { isAdmin: boolean }) => p.isAdmin)
  assert.equal((await call(`/api/admin/users/${admin.id}`, 'PATCH', { dailyLimit: 3 })).status, 400)
})

test('dismiss is only for mispronounced reports', async () => {
  const { db, dir, call, userCaller } = await fixture()
  const sam = await userCaller('sam'), maya = await userCaller('maya')
  addReel(db, dir, 'pub', sam.user.id, 'published')
  const wrong = await (await maya.call('/api/videos/pub/reports', 'POST', { kind: 'wrong_fact', sentenceIndex: 0, note: 'Nope.' })).json()
  const r = await call(`/api/admin/reports/${wrong.id}/close`, 'POST', {})
  assert.equal(r.status, 404)
  assert.equal(db.sql.prepare('SELECT state FROM reports WHERE id=?').get(wrong.id)!.state, 'open')
})

test("the admin sees every reel a person made: drafts, removed and older versions too, newest first", async () => {
  const { call, db, dir, userCaller } = await fixture('test-key')
  const sam = await userCaller('sam'), maya = await userCaller('maya')
  addReel(db, dir, 'old', sam.user.id, 'published', { meta: { createdAt: 1 } })
  addReel(db, dir, 'new', sam.user.id, 'published', { meta: { createdAt: 4 } })
  addReel(db, dir, 'draft', sam.user.id, 'draft', { meta: { createdAt: 3 } })
  addReel(db, dir, 'gone', sam.user.id, 'published', { meta: { createdAt: 2 } })
  addReel(db, dir, 'mayas', maya.user.id, 'published')
  db.sql.prepare("UPDATE videos SET replaced_by='new' WHERE id='old'").run()
  db.sql.prepare("UPDATE videos SET removed_at=5 WHERE id='gone'").run()
  const res = await call(`/api/admin/users/${sam.user.id}/videos`)
  assert.equal(res.status, 200)
  const reels = await res.json() as { id: string; status: string; removedAt?: number; replacedBy?: string }[]
  assert.deepEqual(reels.map(v => v.id), ['new', 'draft', 'gone', 'old'])
  assert.equal(reels[1].status, 'draft')
  assert.equal(reels[2].removedAt, 5)
  assert.equal(reels[3].replacedBy, 'new')
  assert.equal((await call('/api/admin/users/nobody/videos')).status, 404)
  assert.equal((await maya.call(`/api/admin/users/${sam.user.id}/videos`)).status, 403)
})
