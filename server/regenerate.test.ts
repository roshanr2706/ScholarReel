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
