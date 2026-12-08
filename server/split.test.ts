import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { closeFixtures, fixture } from './testkit.js'
import { MAX_PARTS, ONE_REEL_WORDS, planParts, splitByHeadings, toParts, type SplitPlanner } from './split.js'

afterEach(closeFixtures)

const COURSE = { courseCode: 'CPSC 213', courseTitle: '' }
const words = (n: number, word = 'cache') => Array.from({ length: n }, () => word).join(' ')
/** Three headed sections, each about 400 words: too long for one reel. */
const LONG = ['# Caches', words(400), '# Virtual memory', words(400, 'page'), '# Pipelines', words(400, 'stage')].join('\n')
const json = async (r: Response) => r.json()

test('short notes are one reel and never call the model', async () => {
  let called = false
  const notes = `# Caches\n${words(ONE_REEL_WORDS - 2)}`
  const parts = await planParts(notes, COURSE, async () => { called = true; return {} })
  assert.equal(called, false)
  assert.deepEqual(parts.map(p => p.title), ['Caches'])
})

test('the model picks line ranges; each part is the notes own lines, unchanged', async () => {
  let seen: string[] = []
  const planner: SplitPlanner = async input => {
    seen = input.lines
    return { reels: [{ title: 'How caches work', from: 1, to: 2 }, { title: 'Pages and pipelines', from: 3, to: 6 }] }
  }
  const parts = await planParts(LONG, COURSE, planner)
  assert.equal(seen[0], '1: # Caches')
  assert.deepEqual(parts.map(p => p.title), ['How caches work', 'Pages and pipelines'])
  assert.equal(parts[0].rawNotes, `# Caches\n${words(400)}`)
  assert.equal(parts[1].words, 805) // 800 words and the two headings
})

test('a model answer of one reel stands', async () => {
  const parts = await planParts(LONG, COURSE, async () => ({ reels: [{ title: 'All of it', from: 1, to: 6 }] }))
  assert.equal(parts.length, 1)
  assert.equal(parts[0].rawNotes, LONG)
})

test('bad ranges are dropped: out of order, overlapping, out of bounds, too short; bad titles fall back', () => {
  const lines = LONG.split('\n')
  const parts = toParts({ reels: [
    { title: 'Caches', from: 1, to: 2 },
    { title: 'Overlap', from: 2, to: 2 },                 // already used
    { title: 'Heading only', from: 3, to: 3 },            // under 40 characters
    { title: 'CPSC 213 midterm review', from: 4, to: 4 }, // content rule: titled from its first line
    { title: 'Past the end', from: 9, to: 12 },
    { title: 'Not numbers', from: '5', to: 6 },
    { title: '', from: 5, to: 99 },                       // clipped to the last line, titled from its first line
  ] }, lines)
  assert.deepEqual(parts.map(p => p.title), ['Caches', words(400, 'page').slice(0, 80), 'Pipelines'])
})

test('a planner that fails or returns nothing usable falls back to the headings', async () => {
  for (const planner of [async () => { throw new Error('down') }, async () => ({ nope: true })] as SplitPlanner[]) {
    const parts = await planParts(LONG, COURSE, planner)
    assert.deepEqual(parts.map(p => p.title), ['Caches', 'Virtual memory', 'Pipelines'])
  }
})

test('without headings, notes split at blank lines; small pieces are packed; never more than the cap', () => {
  const paragraphs = Array.from({ length: 20 }, (_, i) => `Idea ${i}\n${words(350)}`).join('\n\n')
  const parts = splitByHeadings(paragraphs.split('\n'))
  assert.equal(parts.length, MAX_PARTS)
  assert.equal(parts[0].title, 'Idea 0')
  assert.equal(parts.map(p => p.rawNotes).join('\n\n').replace(/\n+/g, '\n'), paragraphs.replace(/\n+/g, '\n'))
  const small = splitByHeadings(['# A', words(100), '# B', words(100), '# C', words(500)])
  assert.deepEqual(small.map(p => p.title), ['A', 'C'])
})

test('POST /api/jobs/plan suggests reels and says how many this person may start', async () => {
  const planner: SplitPlanner = async () => ({ reels: [{ title: 'Caches', from: 1, to: 2 }, { title: 'Memory', from: 3, to: 4 }, { title: 'Pipes', from: 5, to: 6 }] })
  const f = await fixture('test-key', undefined, undefined, { splitNotes: planner })
  const body = { courseCode: 'cpsc213', rawNotes: LONG }
  const admin = await json(await f.call('/api/jobs/plan', 'POST', body))
  assert.deepEqual([admin.mode, admin.left, admin.reels.map((r: { title: string }) => r.title)], ['generate', MAX_PARTS, ['Caches', 'Memory', 'Pipes']])

  const maya = await f.userCaller('maya', { canGenerate: true })
  await f.call(`/api/admin/users/${maya.user.id}`, 'PATCH', { canGenerate: true, dailyLimit: 2 })
  assert.equal((await json(await maya.call('/api/jobs/plan', 'POST', body))).left, 2)
  // A picked reel is made with its own lines and its suggested title.
  const created = await maya.call('/api/jobs', 'POST', { courseCode: 'cpsc213', rawNotes: admin.reels[1].rawNotes, title: 'Memory', voice: 'af_heart' })
  assert.equal(created.status, 202)
  assert.equal((await json(created)).title, 'Memory')
  assert.equal((await json(await maya.call('/api/jobs/plan', 'POST', body))).left, 1)

  const sam = await f.userCaller('sam')
  const asks = await json(await sam.call('/api/jobs/plan', 'POST', body))
  assert.deepEqual([asks.mode, asks.left], ['request', 5])
  const short = await json(await sam.call('/api/jobs/plan', 'POST', { courseCode: 'cpsc213', rawNotes: `Endianness\n${words(60)}` }))
  assert.deepEqual(short.reels.map((r: { title: string }) => r.title), ['Endianness'])
})
