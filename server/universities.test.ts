import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { addReel, closeFixtures, fixture } from './testkit.js'
import { moveStudyLinks } from './study.js'
import { normalizeCourseCode } from '../src/lib/engine.js'
import { UBC, normalizeUniversity, schoolCatalog } from '../src/lib/universities.js'

afterEach(closeFixtures)

test('course codes from other universities are accepted, and junk still is not', () => {
  for (const [typed, code] of [['cpsc213', 'CPSC 213'], ['COMP 1405', 'COMP 1405'], ['comp-1405', 'COMP 1405'],
    ['csc108h1', 'CSC 108H1'], ['CS 135', 'CS 135'], ['MATH 100A', 'MATH 100A']])
    assert.equal(normalizeCourseCode(typed), code, typed)
  for (const typed of ['CPSC', '213', 'CPSC 21', 'CPSC 21345', 'CPSC 213ABCD', 'C 213', 'COMPSCI 101'])
    assert.equal(normalizeCourseCode(typed), null, typed)
})

test('universities: listed ones keep their spelling, others are taken as typed', () => {
  assert.equal(normalizeUniversity('  simon fraser university (sfu) '), 'Simon Fraser University (SFU)')
  assert.equal(normalizeUniversity('Vancouver   Island University'), 'Vancouver Island University')
  assert.equal(normalizeUniversity('x'), null)
})

const SFU = 'Simon Fraser University (SFU)'

test('everyone starts at UBC; at another university, courses are its own and majors go away', async () => {
  const { call } = await fixture()
  const state = async () => (await call('/api/state')).json()
  assert.equal((await call('/api/courses', 'POST', { code: 'MATH 100' })).status, 201)  // a UBC course
  let now = await state()
  assert.equal(now.university, UBC)
  assert.equal(now.courses.find((c: { code: string }) => c.code === 'MATH 100').title, 'Differential Calculus with Applications to Physical Sciences and Engineering')
  assert.equal((await call('/api/settings', 'PUT', { major: 'Computer Science (BSc)' })).status, 200)

  // Moving to SFU starts the course list over, and majors are UBC's.
  assert.equal((await call('/api/settings', 'PUT', { university: 'simon fraser university (sfu)' })).status, 200)
  now = await state()
  assert.deepEqual([now.university, now.major, now.myCourses, now.courses], [SFU, '', [], []])

  // SFU's MATH 100 is its own course: it never takes UBC's title, and a named one keeps its name.
  assert.equal((await call('/api/courses', 'POST', { code: 'math 100' })).status, 201)
  assert.equal((await call('/api/courses', 'POST', { code: 'cmpt-225', title: 'Data Structures and Programming' })).status, 201)
  now = await state()
  assert.deepEqual(now.myCourses, ['MATH 100', 'CMPT 225'])
  assert.deepEqual(now.courses, [{ code: 'CMPT 225', title: 'Data Structures and Programming' }, { code: 'MATH 100', title: 'MATH 100' }])

  // Classmates at SFU see what was added there, by subject.
  const sfu = schoolCatalog(now.courses)
  assert.equal(sfu.open, true)
  assert.deepEqual(sfu.subjects.map(s => [s.code, s.courses]), [['CMPT', [['225', 'Data Structures and Programming']]], ['MATH', [['100', '']]]])

  assert.equal((await call('/api/settings', 'PUT', { university: ' ' })).status, 400)
  assert.equal((await call('/api/settings', 'PUT', { university: UBC, major: 'Computer Science (BSc)' })).status, 200)
  now = await state()
  assert.equal(now.major, 'Computer Science (BSc)')
  assert.ok(now.courses.some((c: { code: string; title: string }) => c.code === 'MATH 100' && c.title.startsWith('Differential')))
})

test('a reel shows only at its university, until someone elsewhere adds it to their course', async () => {
  const f = await fixture()
  const ubc = await f.userCaller('uma'), sfu = await f.userCaller('sam')
  await sfu.call('/api/settings', 'PUT', { university: SFU })
  await sfu.call('/api/courses', 'POST', { code: 'CMPT 225', title: 'Data Structures and Programming' })
  addReel(f.db, f.dir, 'heaps', ubc.user.id, 'published', { course: 'CPSC 221', meta: { title: 'Heaps in a minute', topics: ['binary heaps', 'priority queues'] } })
  addReel(f.db, f.dir, 'sfu-own', sfu.user.id, 'published', { course: 'MATH 100', school: SFU })
  const videos = async (c: typeof f.call) => (await (await c('/api/state')).json()).videos.map((v: { id: string; courseCode: string }) => `${v.id}:${v.courseCode}`).sort()
  assert.deepEqual(await videos(ubc.call), ['heaps:CPSC 221'])
  assert.deepEqual(await videos(sfu.call), ['sfu-own:MATH 100'])

  // Suggested at SFU by topic: CMPT 225 "Data Structures and Programming" shares two words with UBC's CPSC 221,
  // "Basic Algorithms and Data Structures". A search finds it too; a course with nothing in common doesn't.
  const suggested = async (q = '') => (await (await sfu.call(`/api/suggestions?q=${encodeURIComponent(q)}`)).json()).videos.map((v: { id: string }) => v.id)
  assert.deepEqual(await suggested('heap'), ['heaps'])
  assert.deepEqual(await suggested(), ['heaps'])
  const loner = await f.userCaller('lou')
  await loner.call('/api/settings', 'PUT', { university: SFU })
  await loner.call('/api/courses', 'POST', { code: 'HIST 101', title: 'World History' })
  assert.deepEqual((await (await loner.call('/api/suggestions')).json()).videos, [])
  addReel(f.db, f.dir, 'sfu-heaps', sfu.user.id, 'published', { course: 'CMPT 225', school: SFU, meta: { title: 'Binary heaps', topics: ['priority queues'] } })
  assert.deepEqual(await suggested(), ['heaps'])

  // It still opens from the suggestion, marked as from elsewhere; SFU's own reels aren't suggested back to SFU.
  const opened = await (await sfu.call('/api/videos/heaps')).json()
  assert.deepEqual([opened.elsewhere, opened.school, opened.courseCode], [true, UBC, 'CPSC 221'])
  assert.deepEqual(await (await ubc.call('/api/suggestions?q=heap')).json().then(b => b.videos.map((v: { id: string }) => v.id)), ['sfu-heaps'])

  // Adding it puts it at SFU under CMPT 225 (and only once); UBC still sees it under CPSC 221.
  assert.equal((await sfu.call('/api/videos/heaps/courses', 'POST', { courseCode: 'cmpt 225' })).status, 201)
  assert.equal((await sfu.call('/api/videos/heaps/courses', 'POST', { courseCode: 'CMPT 225' })).status, 409)
  assert.deepEqual(await videos(sfu.call), ['heaps:CMPT 225', 'sfu-heaps:CMPT 225', 'sfu-own:MATH 100'])
  assert.deepEqual(await videos(ubc.call), ['heaps:CPSC 221'])
  assert.deepEqual(await suggested('heap'), [])
  const mine = await (await sfu.call('/api/study/feed?tab=mine')).json()
  assert.ok(mine.items.some((i: { videoId: string }) => i.videoId === 'heaps'))

  // Only whoever added it (or the admin) takes it back out.
  const other = await f.userCaller('sid')
  await other.call('/api/settings', 'PUT', { university: SFU })
  assert.equal((await other.call('/api/videos/heaps/courses', 'DELETE')).status, 403)
  assert.equal((await sfu.call('/api/videos/heaps/courses', 'DELETE')).status, 204)
  assert.deepEqual(await videos(sfu.call), ['sfu-heaps:CMPT 225', 'sfu-own:MATH 100'])
})

test('a new version of a reel keeps the courses it was added to elsewhere', async () => {
  const f = await fixture()
  const ubc = await f.userCaller('uma')
  addReel(f.db, f.dir, 'v1', ubc.user.id, 'published')
  addReel(f.db, f.dir, 'v2', ubc.user.id, 'published')
  f.db.sql.prepare("INSERT INTO reel_links VALUES ('v1', ?, 'CMPT 300', 'x', 1)").run(SFU)
  moveStudyLinks(f.db, 'v1', 'v2')
  assert.deepEqual(f.db.sql.prepare('SELECT video_id, course_code FROM reel_links').all().map(r => ({ ...r })), [{ video_id: 'v2', course_code: 'CMPT 300' }])
})

test('quizzes are per university: SFU and UBC can each have MATH 100 Quiz 1', async () => {
  const f = await fixture()
  const ubc = await f.userCaller('uma'), sfu = await f.userCaller('sam')
  await sfu.call('/api/settings', 'PUT', { university: SFU })
  const quiz = (c: typeof f.call) => c('/api/study/quizzes', 'POST', { courseCode: 'MATH 100', name: 'Quiz 1', date: '2099-01-10' })
  const a = await quiz(ubc.call), b = await quiz(sfu.call)
  assert.deepEqual([a.status, b.status], [201, 201])
  const ids = [(await a.json()).id, (await b.json()).id]
  assert.notEqual(ids[0], ids[1])
  const term = f.db.sql.prepare('SELECT term FROM quizzes WHERE id=?').get(ids[0])!.term as string
  const list = async (c: typeof f.call) => (await (await c(`/api/study/quizzes?course=MATH100&term=${term}`)).json()).map((q: { id: string }) => q.id)
  assert.deepEqual(await list(ubc.call), [ids[0]])
  assert.deepEqual(await list(sfu.call), [ids[1]])
  // The same name again at the same university joins that quiz instead.
  assert.equal((await quiz(sfu.call)).status, 200)
})

test('people from before universities are asked once; saying UBC keeps their courses', async () => {
  const { call } = await fixture()
  await call('/api/courses', 'POST', { code: 'CPSC 213' })
  const state = async () => (await call('/api/state')).json()
  assert.equal((await state()).universityChosen, false)
  assert.equal((await call('/api/settings', 'PUT', { university: UBC })).status, 200)
  const now = await state()
  assert.deepEqual([now.universityChosen, now.university, now.myCourses], [true, UBC, ['CPSC 213']])
})
