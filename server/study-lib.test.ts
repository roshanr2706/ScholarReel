import { test } from 'node:test'
import assert from 'node:assert/strict'
import { adjacentCourses, breaksContentRule, editDistance, nearDuplicate, normalizeQuizName, quizKey, scoreOf, termOf, topicKey, winningDate } from './study-lib.js'

test('termOf follows UBC sessions', () => {
  assert.equal(termOf(new Date(2026, 8, 3)), '2026W1')
  assert.equal(termOf(new Date(2026, 11, 2)), '2026W1')
  assert.equal(termOf(new Date(2027, 0, 10)), '2026W2')
  assert.equal(termOf(new Date(2027, 3, 30)), '2026W2')
  assert.equal(termOf(new Date(2027, 5, 1)), '2027S')
})

test('quiz names normalize', () => {
  for (const raw of ['Q4', 'q 4', 'quiz4', 'Quiz  4', 'QUIZ 4']) assert.equal(normalizeQuizName(raw), 'Quiz 4')
  assert.equal(normalizeQuizName('mt1'), 'Midterm 1')
  assert.equal(normalizeQuizName('midterm 2'), 'Midterm 2')
  assert.equal(normalizeQuizName('MIDTERM'), 'Midterm')
  assert.equal(normalizeQuizName('final'), 'Final')
  assert.equal(normalizeQuizName('final exam'), 'Final')
  assert.equal(normalizeQuizName('  lab   test 3 '), 'Lab Test 3')
  assert.equal(normalizeQuizName(''), '')
  assert.equal(quizKey('Quiz 4'), 'quiz4')
})

test('edit distance and near duplicates', () => {
  assert.equal(editDistance('kitten', 'sitting'), 3)
  assert.equal(editDistance('', 'ab'), 2)
  const existing = [{ name: 'Quiz 4' }, { name: 'Lab Test 1' }]
  assert.equal(nearDuplicate('Test 4', existing)?.name, 'Quiz 4') // same number, different word
  assert.equal(nearDuplicate('Lab Tset 1', existing)?.name, 'Lab Test 1')
  assert.equal(nearDuplicate('Quiz 5', existing), undefined) // a different number is a different quiz
  assert.equal(nearDuplicate('Final', existing), undefined)
})

test('winning date is the most common vote, earliest on a tie', () => {
  assert.equal(winningDate(['2026-12-03', '2026-12-04', '2026-12-04']), '2026-12-04')
  assert.equal(winningDate(['2026-12-05', '2026-12-03']), '2026-12-03')
  assert.equal(winningDate([]), null)
})

test('score only after more than 5 members', () => {
  assert.equal(scoreOf(3, 5), null)
  assert.equal(scoreOf(3, 6), 0.5)
  assert.equal(scoreOf(8, 6), 1) // voters who never joined still cap at 100%
})

test('topic keys ignore case and spacing', () => {
  assert.equal(topicKey('  Little   Endian '), 'little endian')
})

test('content rule matches the worker plus quiz names', () => {
  assert.ok(breaksContentRule('As covered in CPSC 313, caches...'))
  assert.ok(breaksContentRule('This is on the midterm'))
  assert.ok(breaksContentRule('Remember for Quiz 4'))
  assert.ok(breaksContentRule('From lecture 3'))
  assert.ok(!breaksContentRule('Which byte is stored first in little endian?'))
  assert.ok(!breaksContentRule('There are 929 ways'))
})

test('adjacent courses: co-enrolment first, then same department', () => {
  const others = [['CPSC 313', 'CPSC 310'], ['CPSC 313', 'CPSC 310', 'MATH 221'], ['CPSC 313', 'MATH 221'], ['BIOL 121']]
  const all = ['BIOL 121', 'CPSC 110', 'CPSC 310', 'CPSC 313', 'MATH 221']
  assert.deepEqual(adjacentCourses(['CPSC 313'], others, all), ['CPSC 310', 'MATH 221', 'CPSC 110'])
  assert.deepEqual(adjacentCourses([], others, all), [])
})
