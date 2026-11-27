import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { closeFixtures, fixture } from './testkit.js'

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
  assert.deepEqual(Object.keys(people[0]).sort(), ['canGenerate', 'createdAt', 'disabled', 'id', 'isAdmin', 'lastActiveAt', 'reelCount', 'username'])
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
  db.sql.prepare('INSERT OR IGNORE INTO courses VALUES (?,?)').run('CPSC 213', 'Systems')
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
    ['POST', '/api/admin/videos/x/restore'], ['POST', '/api/admin/invites'], ['POST', '/api/admin/users/x/reset-link']])
    assert.equal((await call(path, method, method === 'GET' ? undefined : {})).status, 403, `${method} ${path}`)
})
