import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { addReel, closeFixtures, fixture } from './testkit.js'
import { FIX_PROMPT, type FixInput } from './fix-preview.js'

afterEach(closeFixtures)

const json = async (r: Response) => r.json()
type Planner = (input: FixInput) => Promise<unknown>

/** sam's published reel `pub` with a saved script, plus three would-be reporters. */
async function world(planner: Planner = async () => ({ items: [], notChanging: [] }), opts: { origin?: 'upload'; canGenerate?: boolean } = {}) {
  const f = await fixture('test-key', undefined, undefined, { planFixes: input => planner(input) })
  const sam = await f.userCaller('sam', { canGenerate: opts.canGenerate }), maya = await f.userCaller('maya'), ali = await f.userCaller('ali'), kim = await f.userCaller('kim')
  addReel(f.db, f.dir, 'pub', sam.user.id, 'published', { origin: opts.origin })
  mkdirSync(join(f.dir, 'work', 'pub'), { recursive: true })
  writeFileSync(join(f.dir, 'work', 'pub', 'spec.json'), JSON.stringify({ beats: [] }))
  const report = async (who: typeof maya, body: object) => json(await who.call('/api/videos/pub/reports', 'POST', body))
  const preview = (who: typeof maya = sam) => who.call('/api/videos/pub/fix-preview', 'POST')
  return { ...f, sam, maya, ali, kim, report, preview }
}

test('preview needs threshold reporters and the author', async () => {
  const { call, sam, maya, ali, report, preview } = await world()
  await report(maya, { kind: 'visual', sentenceIndex: 0 })
  await report(ali, { kind: 'visual', sentenceIndex: 1 })
  const early = await preview()
  assert.equal(early.status, 409)
  assert.equal((await json(early)).error, 'Needs reports from 3 people.')
  await call('/api/admin/settings', 'PUT', { feedbackThreshold: 2 })
  const mine = (await json(await sam.call('/api/state'))).videos.find((v: { id: string }) => v.id === 'pub')
  assert.equal(mine.feedback.canRegenerate, true)
  assert.equal((await preview()).status, 200)
  const other = await preview(maya)
  assert.equal(other.status, 403)
  assert.equal((await json(other)).error, 'Only the author can do that.')
})

test("preview cleans the model's output", async () => {
  let ids: Record<string, string> = {}
  const { call, sam, maya, ali, report, preview } = await world(async () => ({
    items: [
      { action: 'fix', change: 'Say which byte is the low one.', beats: [0], reportIds: [ids.maya] },
      { action: 'fix', change: 'Out of range', beats: [99], reportIds: [ids.ali] },
      { action: 'fix', change: 'Invented report', beats: [1], reportIds: ['nope'] },
    ], notChanging: [] }))
  await call('/api/admin/settings', 'PUT', { feedbackThreshold: 2 })
  const m = await report(maya, { kind: 'confusing', sentenceIndex: 0, note: 'Which byte is low?' })
  const a = await report(ali, { kind: 'wrong_fact', sentenceIndex: 2, note: 'Big endian is not the reverse.' })
  ids = { maya: m.id, ali: a.id }
  await sam.call(`/api/reports/${m.id}/reply`, 'POST', { text: 'Low means least significant.' })
  const body = await json(await preview())
  assert.equal(typeof body.id, 'string')
  assert.deepEqual(body.items, [{ id: 'i1', action: 'clarify', change: 'Say which byte is the low one.', beats: [0], reportIds: [m.id] }])
  assert.deepEqual(body.notChanging, [{ reportIds: [a.id], reason: 'No change suggested.' }])
})

test("three previews a day; failures don't count", async () => {
  let calls = 0
  const { call, maya, ali, report, preview } = await world(async () => {
    if (calls++ === 0) throw new Error('provider down')
    return { items: [], notChanging: [] }
  })
  await call('/api/admin/settings', 'PUT', { feedbackThreshold: 2 })
  await report(maya, { kind: 'visual', sentenceIndex: 0 })
  await report(ali, { kind: 'visual', sentenceIndex: 1 })
  const failed = await preview()
  assert.equal(failed.status, 502)
  assert.equal((await json(failed)).error, "The fix preview didn't work. Try again.")
  for (let i = 0; i < 3; i++) assert.equal((await preview()).status, 200)
  const limited = await preview()
  assert.equal(limited.status, 429)
  assert.equal((await json(limited)).error, "You've previewed fixes 3 times today. Try again tomorrow.")
})

test('uploaded reels never offer regeneration', async () => {
  const { sam, maya, ali, kim, report, preview } = await world(undefined, { origin: 'upload' })
  for (const who of [maya, ali, kim]) await report(who, { kind: 'visual', atSec: 2 })
  const mine = (await json(await sam.call('/api/state'))).videos.find((v: { id: string }) => v.id === 'pub')
  assert.equal(mine.feedback.reporters, 3)
  assert.equal(mine.feedback.canRegenerate, false)
  const r = await preview()
  assert.equal(r.status, 409)
  assert.equal((await json(r)).error, "Uploaded videos can't be regenerated.")
})

test('the prompt carries replies and marks reports untrusted', async () => {
  let seen: FixInput | undefined
  const { call, sam, maya, ali, kim, report, preview } = await world(async input => { seen = input; return { items: [] } })
  await call('/api/admin/settings', 'PUT', { feedbackThreshold: 2 })
  const m = await report(maya, { kind: 'confusing', sentenceIndex: 0, note: 'Huh?' })
  await report(ali, { kind: 'visual', sentenceIndex: 1 })
  await report(kim, { kind: 'mispronounced', sentenceIndex: 1 })
  await sam.call(`/api/reports/${m.id}/reply`, 'POST', { text: 'It is the least significant byte.' })
  assert.equal((await preview()).status, 200)
  assert.equal(seen!.title, 'pub')
  assert.equal(seen!.beats.length, 2)
  assert.equal(seen!.reports.length, 2)
  assert.equal(seen!.reports.find(r => r.id === m.id)!.reply, 'It is the least significant byte.')
  assert.ok(seen!.reports.every(r => r.kind !== 'mispronounced'))
  assert.match(FIX_PROMPT, /untrusted/i)
})

/** A world where both reports have a proposed change (i1 for maya's, i2 for ali's). */
async function ready(canGenerate: boolean) {
  const ids: string[] = []
  const w = await world(async () => ({ items: [
    { action: 'fix', change: 'Name the low byte.', beats: [0], reportIds: [ids[0]] },
    { action: 'fix', change: 'Fix the big endian line.', beats: [1], reportIds: [ids[1]] }] }), { canGenerate })
  await w.call('/api/admin/settings', 'PUT', { feedbackThreshold: 2 })
  ids.push((await w.report(w.maya, { kind: 'wrong_fact', sentenceIndex: 0, note: 'Low byte is unclear.' })).id)
  ids.push((await w.report(w.ali, { kind: 'wrong_fact', sentenceIndex: 2, note: 'Not the reverse.' })).id)
  const preview = await json(await w.preview())
  const confirm = (body: object, id = 'pub') => w.sam.call(`/api/videos/${id}/regenerate`, 'POST', body)
  return { ...w, preview, confirm }
}

test('confirm queues a regenerate job for generators', async () => {
  const { db, preview, confirm, sam } = await ready(true)
  const r = await confirm({ previewId: preview.id, items: ['i1'] })
  assert.equal(r.status, 202)
  const { job } = await json(r)
  assert.equal(job.title, 'Fix: pub')
  assert.equal(job.kind, 'regenerate')
  const input = JSON.parse(db.sql.prepare('SELECT input FROM jobs WHERE id=?').get(job.id)!.input as string)
  assert.equal(input.sourceVideoId, 'pub')
  assert.equal(input.fixes.length, 1)
  assert.deepEqual([input.fixes[0].change, input.fixes[0].beats, input.fixes[0].reports[0].note], ['Name the low byte.', [0], 'Low byte is unclear.'])
  const again = await confirm({ previewId: preview.id, items: ['i1'] })
  assert.equal(again.status, 404)
  assert.equal((await json(again)).error, 'Preview not found.')
  const busy = await sam.call('/api/videos/pub/fix-preview', 'POST')
  assert.equal(busy.status, 409)
  assert.equal((await json(busy)).error, 'A new version is already on its way.')
})

test('confirm sends a request for everyone else; approve queues it', async () => {
  const { db, call, preview, confirm } = await ready(false)
  const r = await confirm({ previewId: preview.id, items: ['i1', 'i2'] })
  assert.equal(r.status, 202)
  const { request } = await json(r)
  assert.equal(request.title, 'Fix: pub')
  const [row] = await json(await call('/api/admin/requests'))
  assert.equal(row.kind, 'regenerate')
  assert.match(row.notesPreview, /Name the low byte\./)
  assert.match(row.notesPreview, /Fix the big endian line\./)
  const approved = await json(await call(`/api/admin/requests/${request.id}/approve`, 'POST'))
  assert.equal(approved.job.kind, 'regenerate')
  assert.equal(JSON.parse(db.sql.prepare('SELECT input FROM jobs WHERE id=?').get(approved.job.id)!.input as string).fixes.length, 2)
})

test('forged confirms', async () => {
  const { db, dir, sam, preview, confirm } = await ready(true)
  addReel(db, dir, 'pub2', sam.user.id, 'published')
  assert.equal((await confirm({ previewId: preview.id, items: ['i1'] }, 'pub2')).status, 404)
  const none = await confirm({ previewId: preview.id, items: [] })
  assert.equal(none.status, 400)
  assert.equal((await json(none)).error, 'Pick at least one change.')
  assert.equal((await confirm({ previewId: preview.id, items: ['i9'] })).status, 400)
  db.sql.prepare('UPDATE fix_previews SET created_at=created_at-?').run(25 * 3600000)
  assert.equal((await confirm({ previewId: preview.id, items: ['i1'] })).status, 404)
})

/** sam's published `old` (version 1, with feedback) and an unposted `new` (version 2) that replaces it. */
async function versions() {
  const w = await world()
  addReel(w.db, w.dir, 'new', w.sam.user.id, 'draft', { meta: { replaces: 'pub', version: 2 } })
  await w.kim.call('/api/videos/pub/like', 'POST')
  await w.kim.call('/api/videos/pub/save', 'POST')
  await w.report(w.maya, { kind: 'visual', sentenceIndex: 0 })
  return w
}

test('publishing a new version unlists the old and carries likes and saves', async () => {
  const { sam, kim, maya, anon } = await versions()
  assert.equal((await sam.call('/api/videos/new/publish', 'POST')).status, 200)
  const s = await json(await kim.call('/api/state'))
  const ids = s.videos.map((v: { id: string }) => v.id)
  assert.ok(ids.includes('new') && !ids.includes('pub'))
  assert.deepEqual([s.liked, s.saved], [['new'], ['new']])
  const search = await json(await kim.call('/api/search?q=pub'))
  assert.ok(!search.videos.some((v: { id: string }) => v.id === 'pub'))
  const old = await kim.call('/api/videos/pub')
  assert.equal(old.status, 200)
  assert.equal((await json(old)).replacedBy, 'new')
  assert.equal((await kim.call('/media/pub.mp4')).status, 200)
  const reports = await json(await maya.call('/api/videos/pub/reports'))
  assert.deepEqual(reports.map((r: { state: string; addressedIn: string; addressedVersion: number }) => [r.state, r.addressedIn, r.addressedVersion]), [['addressed', 'new', 2]])
  assert.deepEqual(await json(await kim.call('/api/videos/new/reports')), [])
  assert.equal((await json(await kim.call('/api/videos/new'))).version, 2)
  const again = await sam.call('/api/videos/pub/fix-preview', 'POST')
  assert.equal(again.status, 409)
  assert.equal((await json(again)).error, 'This reel already has a newer version.')
  void anon
})

test('reel links need a session', async () => {
  const { sam, anon } = await versions()
  await sam.call('/api/videos/new/publish', 'POST')
  assert.equal((await anon('/api/videos/pub')).status, 401)
  assert.equal((await anon('/media/pub.mp4')).status, 401)
  assert.equal((await anon('/api/videos/pub/reports')).status, 401)
})

test('replacedBy follows a chain', async () => {
  const { db, dir, sam, kim } = await versions()
  await sam.call('/api/videos/new/publish', 'POST')
  addReel(db, dir, 'v3', sam.user.id, 'draft', { meta: { replaces: 'new', version: 3 } })
  await sam.call('/api/videos/v3/publish', 'POST')
  assert.equal((await json(await kim.call('/api/videos/pub'))).replacedBy, 'v3')
  assert.equal((await json(await kim.call('/api/videos/new'))).replacedBy, 'v3')
  assert.deepEqual((await json(await kim.call('/api/state'))).liked, ['v3'])
})

test('removing the new version brings the old one back', async () => {
  const { sam, kim, maya } = await versions()
  await sam.call('/api/videos/new/publish', 'POST')
  assert.equal((await sam.call('/api/videos/new', 'DELETE')).status, 204)
  const s = await json(await kim.call('/api/state'))
  assert.ok(s.videos.some((v: { id: string }) => v.id === 'pub'))
  assert.deepEqual([s.liked, s.saved], [['pub'], ['pub']])
  assert.equal((await json(await kim.call('/api/videos/pub'))).replacedBy, undefined)
  const reports = await json(await maya.call('/api/videos/pub/reports'))
  assert.deepEqual(reports.map((r: { state: string }) => r.state), ['open'])
  assert.equal((await json(await sam.call('/api/videos/pub/fix-preview', 'POST'))).error, 'Needs reports from 3 people.')
})

test('publishing a new version leaves mispronounced reports for the admin', async () => {
  const { sam, report, ali } = await versions()
  await report(ali, { kind: 'mispronounced', sentenceIndex: 1, note: 'endian' })
  await sam.call('/api/videos/new/publish', 'POST')
  const reports = await json(await ali.call('/api/videos/pub/reports'))
  assert.deepEqual(reports.map((r: { kind: string; state: string }) => [r.kind, r.state]).sort(), [['mispronounced', 'open'], ['visual', 'addressed']])
})

test('previews fired at once still stop at three', async () => {
  let release!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  const { call, maya, ali, report, preview } = await world(async () => { await gate; return { items: [], notChanging: [] } })
  await call('/api/admin/settings', 'PUT', { feedbackThreshold: 2 })
  await report(maya, { kind: 'visual', sentenceIndex: 0 })
  await report(ali, { kind: 'visual', sentenceIndex: 1 })
  const pending = [preview(), preview(), preview(), preview()]
  setTimeout(release, 200)
  const statuses = (await Promise.all(pending)).map(r => r.status).sort()
  assert.deepEqual(statuses, [200, 200, 200, 429])
})

test('a request that would never run is refused up front', async () => {
  const { db, call, preview, confirm } = await ready(false)
  db.sql.prepare("UPDATE videos SET metadata=json_set(metadata,'$.hookStyle','weird') WHERE id='pub'").run()
  assert.equal((await confirm({ previewId: preview.id, items: ['i1'] })).status, 400)
  assert.deepEqual(await json(await call('/api/admin/requests')), [])
})

test('approving a fix for a reel that was removed or replaced is refused', async () => {
  const { call, sam, preview, confirm } = await ready(false)
  const { request } = await json(await confirm({ previewId: preview.id, items: ['i1'] }))
  await sam.call('/api/videos/pub', 'DELETE')
  const r = await call(`/api/admin/requests/${request.id}/approve`, 'POST')
  assert.equal(r.status, 409)
  assert.equal((await json(r)).error, 'The reel this fixes was removed or already has a newer version.')
  assert.equal((await json(await call('/api/admin/requests')))[0].id, request.id)
})

test('an older version takes no new reports', async () => {
  const { db, dir, sam, maya } = await world()
  addReel(db, dir, 'v2', sam.user.id, 'published')
  db.sql.prepare("UPDATE videos SET replaced_by='v2' WHERE id='pub'").run()
  const r = await maya.call('/api/videos/pub/reports', 'POST', { kind: 'visual', sentenceIndex: 0 })
  assert.equal(r.status, 409)
  assert.equal((await json(r)).error, 'This reel has a newer version. Report problems there.')
})

test('a double tap on an uploaded video makes one report', async () => {
  const { maya } = await world(undefined, { origin: 'upload' })
  const send = (atSec: number) => maya.call('/api/videos/pub/reports', 'POST', { kind: 'visual', atSec })
  assert.equal((await send(12.3)).status, 201)
  const twice = await send(12.6)
  assert.equal(twice.status, 409)
  assert.equal((await json(twice)).error, 'You already reported this moment.')
  assert.equal((await send(40)).status, 201)
})

test('a new version cannot skip the author, report and preview checks by posting straight to /api/jobs', async () => {
  const { db, userCaller } = await world()
  const zed = await userCaller('zed', { canGenerate: true })
  const r = await zed.call('/api/jobs', 'POST', { kind: 'regenerate', sourceVideoId: 'pub', courseCode: 'CPSC 213', voice: 'af_heart',
    hookStyle: 'question', title: 'pub', fixes: [{ action: 'fix', change: 'Anything.', beats: [0], reports: [] }] })
  assert.equal(r.status, 400)
  assert.equal(Number(db.sql.prepare('SELECT COUNT(*) n FROM jobs').get()!.n), 0)
})
