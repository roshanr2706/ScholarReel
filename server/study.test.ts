import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { addReel, closeFixtures, fixture } from './testkit.js'
import { isoDay, termOf } from './study-lib.js'
import { ensureCourse } from './catalog.js'
import type { StudyAI } from './study-ai.js'

afterEach(closeFixtures)

const DAY = 86400000
const soon = (days = 7) => isoDay(new Date(Date.now() + days * DAY))
const past = (days = 30) => isoDay(new Date(Date.now() - days * DAY))
const json = async (r: Response) => r.json()

async function world(studyAI: StudyAI = {}) {
  const f = await fixture(undefined, undefined, undefined, { studyAI })
  const sam = await f.userCaller('sam'), maya = await f.userCaller('maya')
  addReel(f.db, f.dir, 'pub', sam.user.id, 'published', { meta: { title: 'Byte order', topics: ['endianness'] } })
  addReel(f.db, f.dir, 'pub2', sam.user.id, 'published', { meta: { title: 'Caches and locality', topics: ['caches'] } })
  const makeQuiz = async (call = sam.call, body: object = {}) =>
    json(await call('/api/study/quizzes', 'POST', { courseCode: 'cpsc213', name: 'q4', date: soon(), ...body }))
  return { ...f, sam, maya, makeQuiz }
}

/** Adds people who join the quiz, so the score shows. */
async function crowd(f: Awaited<ReturnType<typeof world>>, quizId: string, n: number) {
  const out = []
  for (let i = 0; i < n; i++) {
    const p = await f.userCaller(`extra${i}`)
    await p.call(`/api/study/quizzes/${quizId}/join`, 'POST', {})
    out.push(p)
  }
  return out
}

test('create a quiz, a variant name joins it, autocomplete lists it', async () => {
  const f = await world()
  const r = await f.sam.call('/api/study/quizzes', 'POST', { courseCode: 'cpsc213', name: 'q4', date: soon() })
  assert.equal(r.status, 201)
  const quiz = await json(r)
  assert.deepEqual([quiz.name, quiz.courseCode, quiz.term, quiz.label, quiz.members, quiz.joined, quiz.upcoming],
    ['Quiz 4', 'CPSC 213', termOf(), 'CPSC 213 · Quiz 4', 1, true, true])
  const again = await f.maya.call('/api/study/quizzes', 'POST', { courseCode: 'CPSC 213', name: 'Quiz4', date: soon(8) })
  assert.equal(again.status, 200)
  assert.equal((await json(again)).id, quiz.id)
  const list = await json(await f.maya.call('/api/study/quizzes?course=CPSC%20213'))
  assert.deepEqual(list.map((q: { name: string; members: number }) => [q.name, q.members]), [['Quiz 4', 2]])
  assert.equal((await json(await f.maya.call('/api/study/mine'))).length, 1)
})

test('near duplicate asks first; force creates; a different number is a new quiz', async () => {
  const f = await world()
  const quiz = await f.makeQuiz()
  const r = await f.maya.call('/api/study/quizzes', 'POST', { courseCode: 'CPSC 213', name: 'Test 4', date: soon() })
  assert.equal(r.status, 409)
  const body = await json(r)
  assert.match(body.error, /^Did you mean Quiz 4 \(\w{3} \d+\)\?$/)
  assert.equal(body.suggestion.id, quiz.id)
  assert.equal((await f.maya.call('/api/study/quizzes', 'POST', { courseCode: 'CPSC 213', name: 'Test 4', date: soon(), force: true })).status, 201)
  assert.equal((await f.maya.call('/api/study/quizzes', 'POST', { courseCode: 'CPSC 213', name: 'Quiz 5', date: soon() })).status, 201)
})

test('date is the most common vote; members change theirs', async () => {
  const f = await world()
  const quiz = await f.makeQuiz(f.sam.call, { date: soon(3) })
  await f.maya.call(`/api/study/quizzes/${quiz.id}/join`, 'POST', { date: soon(5) })
  const third = await f.userCaller('ana')
  const after = await json(await third.call(`/api/study/quizzes/${quiz.id}/join`, 'POST', { date: soon(5) }))
  assert.equal(after.date, soon(5))
  await third.call(`/api/study/quizzes/${quiz.id}/date`, 'PUT', { date: soon(3) })
  assert.equal((await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))).quiz.date, soon(3))
  const outsider = await f.userCaller('zed')
  assert.equal((await outsider.call(`/api/study/quizzes/${quiz.id}/date`, 'PUT', { date: soon(9) })).status, 403)
})

test('a past quiz is not upcoming; 10 new quizzes a day', async () => {
  const f = await world()
  const old = await f.makeQuiz(f.sam.call, { name: 'Quiz 1', date: past(2) })
  assert.equal(old.upcoming, false)
  assert.equal((await json(await f.sam.call('/api/study/mine'))).length, 0)
  for (let i = 2; i <= 10; i++) assert.equal((await f.sam.call('/api/study/quizzes', 'POST', { courseCode: 'CPSC 213', name: `Lab ${i}0`, date: soon(), force: true })).status, 201)
  const r = await f.sam.call('/api/study/quizzes', 'POST', { courseCode: 'CPSC 213', name: 'Lab 999', date: soon(), force: true })
  assert.equal(r.status, 429)
})

test('tags: one vote per person across signals; leave keeps tags only', async () => {
  const f = await world()
  const quiz = await f.makeQuiz()
  await f.maya.call(`/api/study/quizzes/${quiz.id}/join`, 'POST', {})
  await f.maya.call('/api/videos/pub/save', 'POST', { quizId: quiz.id })
  await f.maya.call(`/api/study/quizzes/${quiz.id}/tags/pub`, 'PUT')
  await f.maya.call('/api/videos/pub2/save', 'POST', { quizId: quiz.id })
  let detail = await json(await f.maya.call(`/api/study/quizzes/${quiz.id}`))
  assert.deepEqual(detail.reels.map((r: { videoId: string; voters: number; score: unknown; tagged: boolean }) => [r.videoId, r.voters, r.score, r.tagged]).sort(),
    [['pub', 1, null, true], ['pub2', 1, null, true]])
  await f.maya.call(`/api/study/quizzes/${quiz.id}/membership`, 'DELETE')
  detail = await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))
  assert.deepEqual(detail.reels.map((r: { videoId: string }) => r.videoId), ['pub']) // the tag stayed, the save vote went
  await f.maya.call(`/api/study/quizzes/${quiz.id}/tags/pub`, 'DELETE')
  assert.deepEqual((await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))).reels, [])
  // Saving without joining doesn't vote.
  await f.maya.call('/api/videos/pub/save', 'POST', { quizId: quiz.id })
  assert.equal(f.db.sql.prepare('SELECT COUNT(*) n FROM classifications').get()!.n, 0)
})

test('score shows only after more than 5 members', async () => {
  const f = await world()
  const quiz = await f.makeQuiz()
  const people = await crowd(f, quiz.id, 4) // 5 members
  for (const p of people.slice(0, 3)) await p.call(`/api/study/quizzes/${quiz.id}/tags/pub`, 'PUT')
  assert.equal((await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))).reels[0].score, null)
  await f.maya.call(`/api/study/quizzes/${quiz.id}/join`, 'POST', {}) // 6 members
  assert.equal((await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))).reels[0].score, 0.5)
})

test('removed reels drop out and come back; a new version inherits tags', async () => {
  const f = await world()
  const quiz = await f.makeQuiz()
  await f.maya.call(`/api/study/quizzes/${quiz.id}/tags/pub`, 'PUT')
  await f.sam.call('/api/videos/pub', 'DELETE')
  assert.deepEqual((await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))).reels, [])
  await f.call('/api/admin/videos/pub/restore', 'POST')
  assert.equal((await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))).reels.length, 1)
  addReel(f.db, f.dir, 'pub-v2', f.sam.user.id, 'draft', { meta: { replaces: 'pub', version: 2 } })
  assert.equal((await f.sam.call('/api/videos/pub-v2/publish', 'POST')).status, 200)
  assert.deepEqual((await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))).reels.map((r: { videoId: string }) => r.videoId), ['pub-v2'])
  await f.sam.call('/api/videos/pub-v2', 'DELETE')
  assert.deepEqual((await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))).reels.map((r: { videoId: string }) => r.videoId), ['pub'])
})

test('topics: AI matches keep only known reels; keyword fallback; checklist hides removed reels', async () => {
  const f = await world({ matchTopics: async input => ({ matches: input.topics.map(topic => ({ topic, reelIds: topic === 'Byte order' ? ['pub', 'nope'] : [] })) }) })
  const quiz = await f.makeQuiz()
  const r = await f.maya.call(`/api/study/quizzes/${quiz.id}/topics`, 'POST', { topics: ['Byte order', ' byte  ORDER', 'Pipelines'] })
  assert.equal(r.status, 200)
  const detail = await json(r)
  assert.deepEqual(detail.topics, [{ topic: 'Byte order', reelIds: ['pub'] }, { topic: 'Pipelines', reelIds: [] }])
  await f.sam.call('/api/videos/pub', 'DELETE')
  assert.deepEqual((await json(await f.sam.call(`/api/study/quizzes/${quiz.id}`))).topics[0].reelIds, [])

  const g = await world({ matchTopics: async () => { throw new Error('down') } })
  const q2 = await g.makeQuiz()
  const d2 = await json(await g.maya.call(`/api/study/quizzes/${q2.id}/topics`, 'POST', { topics: ['caches locality'] }))
  assert.deepEqual(d2.topics[0].reelIds, ['pub2'])
})

test('past terms: same name or shared topics, labelled with overlap', async () => {
  const f = await world()
  const now = await f.makeQuiz()
  await f.sam.call(`/api/study/quizzes/${now.id}/topics`, 'POST', { topics: ['Byte order', 'Caches'] })
  const old = await f.makeQuiz(f.sam.call, { term: '2020W1', date: '2020-10-01' })
  await f.sam.call(`/api/study/quizzes/${old.id}/tags/pub`, 'PUT')
  const renamed = await f.makeQuiz(f.sam.call, { term: '2019W1', name: 'Quiz 3', date: '2019-10-01' })
  await f.sam.call(`/api/study/quizzes/${renamed.id}/topics`, 'POST', { topics: ['caches'] })
  await f.makeQuiz(f.sam.call, { term: '2018W1', name: 'Quiz 9', date: '2018-10-01' }) // nothing in common
  const pastTerms = (await json(await f.sam.call(`/api/study/quizzes/${now.id}`))).pastTerms
  assert.deepEqual(pastTerms.map((p: { quiz: { term: string; name: string }; nameMatch: boolean; overlap: number; reels: unknown[] }) =>
    [p.quiz.term, p.quiz.name, p.nameMatch, p.overlap, p.reels.length]), [['2020W1', 'Quiz 4', true, 0, 1], ['2019W1', 'Quiz 3', false, 0.5, 0]])
})

test('entitlement and requests for a quiz topic; admin groups and approves together', async () => {
  const f = await fixture('key')
  const gen = await f.userCaller('gen', { canGenerate: true }), req1 = await f.userCaller('req1'), req2 = await f.userCaller('req2')
  assert.equal((await json(await gen.call('/api/auth/me'))).user.entitlement, 'generate')
  assert.equal((await json(await req1.call('/api/auth/me'))).user.entitlement, 'request')
  const quiz = await json(await req1.call('/api/study/quizzes', 'POST', { courseCode: 'CPSC 213', name: 'Quiz 4', date: soon() }))
  const notes = 'Byte order decides which byte of a word is stored at the lowest address in memory.'
  const ask = (call: typeof req1.call, topic: string) => call('/api/requests', 'POST', { courseCode: 'CPSC 213', rawNotes: notes, voice: 'af_heart', studyFor: { quizId: quiz.id, topic } })
  assert.equal((await ask(req1.call, 'Byte order')).status, 202)
  assert.equal((await ask(req2.call, 'byte  order')).status, 202)
  assert.equal((await req1.call('/api/requests', 'POST', { courseCode: 'CPSC 213', rawNotes: notes, voice: 'af_heart', studyFor: { quizId: 'gone' } })).status, 400)
  const list = await json(await f.call('/api/admin/requests'))
  assert.deepEqual(list.map((r: { quizLabel: string; topic: string; wantCount: number }) => [r.quizLabel, r.topic, r.wantCount]),
    [['CPSC 213 · Quiz 4', 'Byte order', 2], ['CPSC 213 · Quiz 4', 'byte  order', 2]])
  const approved = await json(await f.call(`/api/admin/requests/${list[0].id}/approve`, 'POST'))
  const rows = f.db.sql.prepare('SELECT state, job_id FROM requests ORDER BY created_at').all()
  assert.deepEqual(rows.map(r => [r.state, r.job_id]), [['approved', approved.job.id], ['approved', approved.job.id]])
  assert.equal(f.db.sql.prepare('SELECT COUNT(*) n FROM jobs').get()!.n, 1)
})

test('publishing a reel made for a quiz topic writes the vote and the topic link', async () => {
  const f = await world()
  const quiz = await f.makeQuiz()
  addReel(f.db, f.dir, 'made', f.sam.user.id, 'draft')
  f.db.sql.prepare("INSERT INTO jobs (id,input,title,state,created_at,updated_at,owner_id,video_id) VALUES ('j','{}','t','draft',1,1,?, 'made')").run(f.sam.user.id)
  f.db.sql.prepare('UPDATE jobs SET input=? WHERE id=?').run(JSON.stringify({ courseCode: 'CPSC 213', studyFor: { quizId: quiz.id, topic: 'Byte order' } }), 'j')
  await f.sam.call('/api/videos/made/publish', 'POST')
  const detail = await json(await f.maya.call(`/api/study/quizzes/${quiz.id}`))
  assert.deepEqual(detail.reels.map((r: { videoId: string }) => r.videoId), ['made'])
  assert.deepEqual(detail.topics, [{ topic: 'Byte order', reelIds: ['made'] }])
})

const CARDS: StudyAI = {
  makeCards: async input => ({ cards: [
    { beatIndex: 0, kind: 'mc', prompt: 'Which byte comes first in little endian?', choices: ['Low', 'High', 'Middle', 'None'], answer: 'Low', explanation: 'Low first.' },
    { beatIndex: 1, kind: 'tf', prompt: 'Big endian stores the high byte first.', choices: null, answer: 'True', explanation: 'Reverse of little.' },
    { beatIndex: 0, kind: 'short', prompt: 'Name the order on the CPSC 213 quiz.', choices: null, answer: 'little endian', explanation: '' },
    { beatIndex: 9, kind: 'tf', prompt: 'Out of range.', choices: null, answer: 'true', explanation: '' },
    { beatIndex: 0, kind: 'mc', prompt: 'Bad choices', choices: ['a', 'b'], answer: 'a', explanation: '' },
  ].slice(0, input.beats.length ? 5 : 0) }),
}

test('quiz cards: made once on publish, cleaned, answered with repetition and a card vote', async () => {
  let calls = 0
  const f = await world({ makeCards: async input => { calls++; return CARDS.makeCards!(input) } })
  const quiz = await f.makeQuiz()
  addReel(f.db, f.dir, 'fresh', f.sam.user.id, 'draft')
  await f.sam.call('/api/videos/fresh/publish', 'POST')
  await f.db.settle()
  const cards = f.db.sql.prepare("SELECT kind, answer FROM quiz_cards WHERE video_id='fresh' ORDER BY beat_index, kind").all()
  assert.deepEqual(cards.map(c => [c.kind, c.answer]), [['mc', 'Low'], ['tf', 'true']])
  await f.sam.call('/api/videos/fresh/publish', 'POST')
  await f.db.settle()
  assert.equal(calls, 1)

  await f.maya.call(`/api/study/quizzes/${quiz.id}/join`, 'POST', {})
  await f.sam.call(`/api/study/quizzes/${quiz.id}/tags/fresh`, 'PUT')
  let feed = await json(await f.maya.call(`/api/study/feed?tab=quiz&quizId=${quiz.id}`))
  assert.deepEqual(feed.items.map((i: { kind: string }) => i.kind), ['reel', 'card', 'card'])
  const [mc, tf] = [feed.items[1].card, feed.items[2].card]
  await f.maya.call(`/api/study/cards/${mc.id}/answer`, 'POST', { correct: false, quizId: quiz.id })
  let answer = await json(await f.maya.call(`/api/study/cards/${tf.id}/answer`, 'POST', { correct: true, quizId: quiz.id }))
  assert.deepEqual(answer, { streak: 1, retired: false })
  feed = await json(await f.maya.call(`/api/study/feed?tab=quiz&quizId=${quiz.id}`))
  assert.deepEqual(feed.items.map((i: { kind: string }) => i.kind), ['reel']) // both due tomorrow
  assert.equal(f.db.sql.prepare("SELECT source FROM classifications WHERE user_id=? AND video_id='fresh'").get(f.maya.user.id)!.source, 'card')
  f.db.sql.prepare('UPDATE card_reviews SET due_at=0').run()
  answer = await json(await f.maya.call(`/api/study/cards/${tf.id}/answer`, 'POST', { correct: true, quizId: quiz.id }))
  assert.deepEqual(answer, { streak: 2, retired: true })
  feed = await json(await f.maya.call(`/api/study/feed?tab=quiz&quizId=${quiz.id}`))
  assert.deepEqual(feed.items.filter((i: { kind: string }) => i.kind === 'card').map((i: { card: { id: string } }) => i.card.id), [mc.id])
})

test('a failed card run waits an hour and stops after 3 tries', async () => {
  let calls = 0
  const f = await world({ makeCards: async () => { calls++; throw new Error('down') } })
  addReel(f.db, f.dir, 'fresh', f.sam.user.id, 'draft')
  await f.sam.call('/api/videos/fresh/publish', 'POST')
  await f.db.settle()
  await f.sam.call('/api/videos/fresh/publish', 'POST')
  await f.db.settle()
  assert.equal(calls, 1)
  for (let i = 0; i < 4; i++) {
    f.db.sql.prepare('UPDATE card_runs SET updated_at=0').run()
    await f.sam.call('/api/videos/fresh/publish', 'POST')
    await f.db.settle()
  }
  assert.equal(calls, 3)
})

test('feeds: upcoming by course, mine with light cards, for you by interests and adjacency', async () => {
  const f = await world(CARDS)
  const quiz = await f.makeQuiz()
  addReel(f.db, f.dir, 'bio', f.sam.user.id, 'published')
  for (const [code, title] of [['BIOL 121', 'Bio'], ['CPSC 110', 'Intro'], ['MATH 221', 'Linear']]) ensureCourse(f.db, code, title)
  f.db.sql.prepare("UPDATE videos SET course_code='BIOL 121', metadata=json_set(metadata,'$.courseCode','BIOL 121') WHERE id='bio'").run()
  await f.maya.call(`/api/study/quizzes/${quiz.id}/tags/pub2`, 'PUT')
  await f.maya.call(`/api/study/quizzes/${quiz.id}/join`, 'POST', {})
  const upcoming = await json(await f.maya.call('/api/study/feed?tab=upcoming'))
  assert.deepEqual(upcoming.courses, ['CPSC 213'])
  assert.equal(upcoming.items[0].videoId, 'pub2')
  assert.equal(upcoming.items[0].quizId, quiz.id)
  assert.deepEqual((await json(await f.maya.call('/api/study/feed?tab=upcoming&course=BIOL121'))).items, [])

  // For You ranks rather than filters. maya's interest is CPSC 213 (her quiz); nobody else shares it, so CPSC 110 is
  // adjacent by department and BIOL isn't: the biology reel comes last, after her course's reels.
  const ids = (body: { items: { videoId: string }[] }) => body.items.map(i => i.videoId)
  let foryou = await json(await f.maya.call('/api/study/feed?tab=foryou'))
  assert.equal(ids(foryou).at(-1), 'bio')
  assert.ok(foryou.courses.includes('CPSC 110') && !foryou.courses.includes('BIOL 121'))
  // A classmate who follows CPSC 213 and BIOL 121 makes BIOL adjacent.
  const pal = await f.userCaller('pal')
  await pal.call('/api/settings', 'PUT', { myCourses: ['CPSC 213', 'BIOL 121'] })
  foryou = await json(await f.maya.call('/api/study/feed?tab=foryou'))
  assert.ok(foryou.courses.includes('BIOL 121'))
  // No interests at all: everything.
  const fresh = await f.userCaller('fresh')
  assert.equal((await json(await fresh.call('/api/study/feed?tab=foryou'))).items.length, 3)
  // A major puts its subjects first, before reels from unrelated subjects.
  assert.equal((await fresh.call('/api/settings', 'PUT', { major: 'Biology' })).status, 200)
  assert.equal(ids(await json(await fresh.call('/api/study/feed?tab=foryou')))[0], 'bio')
  assert.equal((await fresh.call('/api/settings', 'PUT', { major: 'Underwater Basketry' })).status, 400)

  // My Courses: one card after every 5 reels.
  for (let i = 0; i < 4; i++) addReel(f.db, f.dir, `more${i}`, f.sam.user.id, 'published')
  await f.maya.call('/api/settings', 'PUT', { myCourses: ['CPSC 213'], hiddenFeeds: ['foryou'] })
  await f.maya.call('/api/study/feed?tab=mine')
  await f.db.settle()
  const mine = await json(await f.maya.call('/api/study/feed?tab=mine'))
  assert.deepEqual(mine.items.map((i: { kind: string }) => i.kind), ['reel', 'reel', 'reel', 'reel', 'reel', 'card', 'reel'])
  assert.deepEqual((await json(await f.maya.call('/api/state'))).hiddenFeeds, ['foryou'])
})

test('quiz picks: classmates’ tags, then topic matches, then past terms, then the rest of the course; never ones you added', async () => {
  const f = await world()
  for (const id of ['old', 'rest']) addReel(f.db, f.dir, id, f.sam.user.id, 'published', { meta: { title: id, topics: [] } })
  addReel(f.db, f.dir, 'bio', f.sam.user.id, 'published')
  ensureCourse(f.db, 'BIOL 121', 'Bio')
  f.db.sql.prepare("UPDATE videos SET course_code='BIOL 121', metadata=json_set(metadata,'$.courseCode','BIOL 121') WHERE id='bio'").run()
  const quiz = await f.makeQuiz()
  // A past term's Quiz 4 used 'old'.
  const lastTerm = `${Number(termOf().slice(0, 4)) - 1}${termOf().slice(4)}`
  const was = await json(await f.sam.call('/api/study/quizzes', 'POST', { courseCode: 'cpsc213', name: 'q4', date: soon(), term: lastTerm }))
  f.db.sql.prepare('UPDATE quizzes SET date=? WHERE id=?').run(past(), was.id)
  await f.sam.call(`/api/study/quizzes/${was.id}/tags/old`, 'PUT')
  await f.maya.call(`/api/study/quizzes/${quiz.id}/tags/pub`, 'PUT')
  await f.sam.call(`/api/study/quizzes/${quiz.id}/topics`, 'POST', { topics: ['caches'] })

  const picks = async (who = f.sam) => (await json(await who.call(`/api/study/feed?tab=picks&quizId=${quiz.id}`))).items
  let items = await picks()
  assert.deepEqual(items.map((i: { videoId: string }) => i.videoId), ['pub', 'pub2', 'old', 'rest'])
  assert.ok(items.every((i: { kind: string; quizId: string }) => i.kind === 'reel' && i.quizId === quiz.id))
  assert.deepEqual(items.map((i: { why: string }) => i.why), ['1 classmate added it', 'Covers caches', `Used for Quiz 4 in ${lastTerm}`, 'In CPSC 213'])
  // Adding one takes it out of your picks; it stays in maya's.
  await f.sam.call(`/api/study/quizzes/${quiz.id}/tags/rest`, 'PUT')
  items = await picks()
  assert.ok(!items.some((i: { videoId: string }) => i.videoId === 'rest'))
  assert.ok((await picks(f.maya)).some((i: { videoId: string }) => i.videoId === 'rest'))
})

test('course feed: only that course’s reels, oldest first by series, and no cards in between', async () => {
  const f = await world(CARDS)
  addReel(f.db, f.dir, 'bio', f.sam.user.id, 'published')
  ensureCourse(f.db, 'BIOL 121', 'Bio')
  f.db.sql.prepare("UPDATE videos SET course_code='BIOL 121', metadata=json_set(metadata,'$.courseCode','BIOL 121') WHERE id='bio'").run()
  for (let i = 0; i < 6; i++) addReel(f.db, f.dir, `more${i}`, f.sam.user.id, 'published')
  await f.maya.call('/api/study/feed?tab=course&course=cpsc213')
  await f.db.settle()
  const body = await json(await f.maya.call('/api/study/feed?tab=course&course=cpsc213'))
  assert.ok(body.items.every((i: { kind: string }) => i.kind === 'reel'))
  assert.equal(body.items.length, 8)
  assert.ok(!body.items.some((i: { videoId: string }) => i.videoId === 'bio'))
  assert.equal(body.course, 'CPSC 213')
  assert.equal((await f.maya.call('/api/study/feed?tab=course&course=nope')).status, 400)
})
