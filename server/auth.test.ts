import { afterEach, beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createHash } from 'node:crypto'
import { Database } from './db.js'
import { can, createSession, createUser, ensureAdmin, hashPassword, sessionUser, userById, verifyPassword } from './auth.js'

let db: Database, dir: string
beforeEach(() => { dir = mkdtempSync(join(tmpdir(), 'scholarreel-auth-')); db = new Database(dir) })
afterEach(() => { db.close(); rmSync(dir, { recursive: true, force: true }) })

const count = (sql: string, ...args: (string | number)[]) => Number(db.sql.prepare(sql).get(...args)!.n)
const reel = (id: string) => JSON.stringify({ id, courseCode: 'CPSC 213', title: id, beats: [] })
function addVideo(id: string, owner: string | null = null) {
  db.sql.prepare('INSERT OR IGNORE INTO courses (code, title) VALUES (?,?)').run('CPSC 213', 'Systems')
  db.sql.prepare('INSERT INTO videos (id,course_code,status,metadata,created_at,owner_id) VALUES (?,?,?,?,?,?)').run(id, 'CPSC 213', 'published', reel(id), 1, owner)
}
function addJob(id: string, owner: string | null, createdAt: number) {
  db.sql.prepare("INSERT INTO jobs (id,input,title,state,created_at,updated_at,owner_id) VALUES (?,'{}','t','queued',?,?,?)").run(id, createdAt, createdAt, owner)
}

test('passwords hash with a salt and verify', () => {
  const a = hashPassword('correct horse'), b = hashPassword('correct horse')
  assert.notEqual(a, b)
  assert.match(a, /^scrypt\$/)
  assert.ok(verifyPassword('correct horse', a))
  assert.ok(!verifyPassword('wrong horse!', a))
  assert.ok(!verifyPassword('correct horse', 'garbage'))
})

test('usernames are unique ignoring case and validated', () => {
  createUser(db, 'Maya', 'longenough1')
  assert.throws(() => createUser(db, 'maya', 'longenough1'), /taken/)
  assert.throws(() => createUser(db, 'a b', 'longenough1'))
  assert.throws(() => createUser(db, 'ab', 'longenough1'))
  assert.throws(() => createUser(db, 'sam', 'short'))
})

test('sessions store only a hash, renew, and stop for disabled users', () => {
  const user = createUser(db, 'sam', 'longenough1')
  const token = createSession(db, user.id)
  assert.equal(sessionUser(db, token)?.id, user.id)
  assert.equal(count('SELECT COUNT(*) n FROM sessions WHERE token_hash=?', token), 0)
  assert.equal(count('SELECT COUNT(*) n FROM sessions WHERE token_hash=?', createHash('sha256').update(token).digest('hex')), 1)
  assert.equal(sessionUser(db, 'not-a-token'), undefined)
  db.sql.prepare('UPDATE sessions SET expires_at=1').run()
  assert.equal(sessionUser(db, token), undefined)
  const fresh = createSession(db, user.id)
  db.sql.prepare('UPDATE users SET disabled=1 WHERE id=?').run(user.id)
  assert.equal(sessionUser(db, fresh), undefined)
})

test('admin bootstrap adopts legacy data once and re-syncs its password', () => {
  addVideo('v1')
  addJob('j1', null, 1)
  db.sql.prepare("UPDATE settings SET data=? WHERE id=1").run(JSON.stringify({ myCourses: ['CPSC 213'], voice: 'am_adam' }))
  db.sql.prepare("INSERT INTO reactions VALUES ('v1','like'),('v1','save')").run()
  const admin = ensureAdmin(db, 'root', 'first-password')
  assert.ok(admin.isAdmin)
  assert.equal(admin.limits.generationsPerDay, null)
  assert.equal(db.sql.prepare('SELECT owner_id FROM videos WHERE id=?').get('v1')!.owner_id, admin.id)
  assert.equal(db.sql.prepare('SELECT owner_id FROM jobs WHERE id=?').get('j1')!.owner_id, admin.id)
  assert.deepEqual(admin.settings, { myCourses: ['CPSC 213'], voice: 'am_adam' })
  assert.equal(count('SELECT COUNT(*) n FROM user_reactions WHERE user_id=?', admin.id), 2)
  const again = ensureAdmin(db, 'root', 'second-password')
  assert.equal(again.id, admin.id)
  assert.equal(count('SELECT COUNT(*) n FROM user_reactions WHERE user_id=?', admin.id), 2)
  assert.equal(count('SELECT COUNT(*) n FROM users'), 1)
  const hash = db.sql.prepare('SELECT password_hash FROM users WHERE id=?').get(admin.id)!.password_hash as string
  assert.ok(verifyPassword('second-password', hash))
  assert.ok(!verifyPassword('first-password', hash))
})

test('migration is safe to run twice on the same database', () => {
  ensureAdmin(db, 'root', 'first-password')
  db.close()
  db = new Database(dir)
  assert.equal(count('SELECT COUNT(*) n FROM users'), 1)
})

test('can(): admin unlimited, switch off is 0, a daily limit counts today only', () => {
  const admin = ensureAdmin(db, 'root', 'first-password')
  const off = createUser(db, 'off', 'longenough1')
  const on = createUser(db, 'maker', 'longenough1', { canGenerate: true })
  const daily = createUser(db, 'daily', 'longenough1')
  db.sql.prepare('UPDATE users SET limits=? WHERE id=?').run(JSON.stringify({ generationsPerDay: 1 }), daily.id)
  assert.ok(can(db, admin, 'generate') && can(db, admin, 'admin'))
  assert.ok(!can(db, off, 'generate') && !can(db, off, 'admin'))
  assert.ok(can(db, on, 'generate'))
  addJob('old', daily.id, Date.now() - 2 * 86400000)
  assert.ok(can(db, userById(db, daily.id)!, 'generate'))
  addJob('today', daily.id, Date.now())
  assert.ok(!can(db, userById(db, daily.id)!, 'generate'))
})

test('a finished job gives its video an owner', () => {
  const user = createUser(db, 'maya', 'longenough1')
  addJob('j2', user.id, Date.now())
  addVideo('v2')
  db.sql.prepare("UPDATE jobs SET video_id='v2' WHERE id='j2'").run()
  assert.equal(db.sql.prepare('SELECT owner_id FROM videos WHERE id=?').get('v2')!.owner_id, user.id)
})
