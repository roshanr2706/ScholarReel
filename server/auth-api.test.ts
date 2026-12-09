import { afterEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { ADMIN, closeFixtures, fixture } from './testkit.js'
import { ensureAdmin } from './auth.js'

afterEach(closeFixtures)

const tokenOf = (url: string) => url.split('/link/')[1]

test('everything private needs a session; health and the app shell stay public', async () => {
  const { anon } = await fixture()
  for (const path of ['/api/state', '/api/jobs', '/api/settings', '/media/x.mp4', '/api/admin/users']) {
    const response = await anon(path)
    assert.equal(response.status, 401, path)
    assert.equal((await response.json()).error, 'Sign in to continue.')
  }
  assert.equal((await anon('/healthz')).status, 200)
  assert.equal((await anon('/api/auth/me')).status, 401)
})

test('login: one message for unknown or wrong, cookie flags, me and logout', async () => {
  const { login, cookieOf, anon } = await fixture()
  const wrong = await login(ADMIN.username, 'nope-nope-nope')
  assert.equal(wrong.status, 401)
  assert.equal((await wrong.json()).error, 'Wrong username or password.')
  assert.equal((await (await login('ghost', 'nope-nope-nope')).json()).error, 'Wrong username or password.')
  const ok = await login(ADMIN.username.toUpperCase(), ADMIN.password)
  assert.equal(ok.status, 200)
  const header = ok.headers.get('set-cookie')!
  assert.match(header, /sr_session=[^;]+/)
  assert.match(header, /HttpOnly/i)
  assert.match(header, /SameSite=Lax/i)
  assert.doesNotMatch(header, /Secure/i)
  const body = await ok.json()
  assert.deepEqual(Object.keys(body.user).sort(), ['canGenerate', 'entitlement', 'id', 'isAdmin', 'username'])
  assert.equal(body.user.isAdmin, true)
  assert.match((await login(ADMIN.username, ADMIN.password, { 'X-Forwarded-Proto': 'https' })).headers.get('set-cookie')!, /Secure/i)
  const cookie = cookieOf(ok)!
  assert.equal((await anon('/api/auth/me', 'GET', undefined, { Cookie: cookie })).status, 200)
  assert.equal((await anon('/api/auth/logout', 'POST', undefined, { Cookie: cookie })).status, 204)
  assert.equal((await anon('/api/auth/me', 'GET', undefined, { Cookie: cookie })).status, 401)
})

test('five failures lock that username from that IP for 15 minutes, even with the right password', async () => {
  const { login, db } = await fixture()
  for (let i = 0; i < 5; i++) assert.equal((await login(ADMIN.username, 'wrong-password')).status, 401)
  const locked = await login(ADMIN.username, ADMIN.password)
  assert.equal(locked.status, 429)
  assert.equal((await locked.json()).error, 'Too many attempts. Try again in 15 minutes.')
  db.sql.prepare('UPDATE login_failures SET at=at-?').run(16 * 60000)
  assert.equal((await login(ADMIN.username, ADMIN.password)).status, 200)
})

test('failures from one IP do not lock the username for other IPs', async () => {
  const { login } = await fixture()
  const attacker = { 'X-Forwarded-For': '203.0.113.9' }
  for (let i = 0; i < 5; i++) assert.equal((await login(ADMIN.username, 'wrong-password', attacker)).status, 401)
  assert.equal((await login(ADMIN.username, ADMIN.password, attacker)).status, 429)
  assert.equal((await login(ADMIN.username, ADMIN.password, { 'X-Forwarded-For': '198.51.100.4' })).status, 200)
})

test('a new ADMIN_PASSWORD ends existing admin sessions; the same one keeps them', async () => {
  const { login, cookieOf, anon, db } = await fixture()
  const cookie = cookieOf(await login(ADMIN.username, ADMIN.password))!
  const me = () => anon('/api/auth/me', 'GET', undefined, { Cookie: cookie })
  ensureAdmin(db, ADMIN.username, ADMIN.password)
  assert.equal((await me()).status, 200)
  ensureAdmin(db, ADMIN.username, 'a-rotated-password')
  assert.equal((await me()).status, 401)
  assert.equal((await login(ADMIN.username, ADMIN.password)).status, 401)
  assert.equal((await login(ADMIN.username, 'a-rotated-password')).status, 200)
})

test('invite links: admin only, single use, a taken username keeps the link usable', async () => {
  const { call, anon, userCaller, cookieOf } = await fixture()
  const { call: maya } = await userCaller('maya')
  assert.equal((await maya('/api/admin/invites', 'POST')).status, 403)
  const created = await call('/api/admin/invites', 'POST')
  assert.equal(created.status, 201)
  const { url } = await created.json()
  assert.match(url, /^http:\/\/127\.0\.0\.1:\d+\/link\/[A-Za-z0-9_-]{40,}$/)
  const token = tokenOf(url)
  assert.deepEqual(await (await anon(`/api/auth/links/${token}`)).json(), { kind: 'invite' })
  const taken = await anon(`/api/auth/links/${token}`, 'POST', { username: 'MAYA', password: 'sam-password' })
  assert.equal(taken.status, 409)
  const joined = await anon(`/api/auth/links/${token}`, 'POST', { username: 'sam', password: 'sam-password' })
  assert.equal(joined.status, 200)
  const user = (await joined.json()).user
  assert.equal(user.username, 'sam')
  assert.equal(user.canGenerate, false)
  assert.equal((await anon('/api/auth/me', 'GET', undefined, { Cookie: cookieOf(joined)! })).status, 200)
  const reused = await anon(`/api/auth/links/${token}`, 'POST', { username: 'kim', password: 'kim-password' })
  assert.equal(reused.status, 404)
  assert.equal((await reused.json()).error, 'This link has expired or was already used.')
})

test('someone who joins from an invite onboards: courses get UBC titles, a major, then done', async () => {
  const { call, anon, cookieOf, db } = await fixture()
  const token = tokenOf((await (await call('/api/admin/invites', 'POST')).json()).url)
  const joined = await anon(`/api/auth/links/${token}`, 'POST', { username: 'newbie', password: 'newbie-password' })
  const me = (path: string, method = 'GET', body?: unknown) => anon(path, method, body, { Cookie: cookieOf(joined)! })
  assert.equal((await (await me('/api/state')).json()).onboarded, false)
  assert.equal((await (await call('/api/state')).json()).onboarded, true)  // accounts from before onboarding skip it
  const catalog = await (await me('/api/catalog')).json()
  assert.ok(catalog.subjects.some((s: { code: string }) => s.code === 'CPSC'))
  assert.ok(catalog.majors.some((m: { name: string }) => m.name === 'Computer Science (BSc)'))
  const done = await me('/api/settings', 'PUT', { myCourses: ['cpsc213'], major: 'Computer Science (BSc)', onboarded: true })
  assert.equal(done.status, 200)
  const state = await (await me('/api/state')).json()
  assert.deepEqual([state.onboarded, state.major, state.myCourses], [true, 'Computer Science (BSc)', ['CPSC 213']])
  assert.equal(db.sql.prepare("SELECT title FROM school_courses WHERE code='CPSC 213'").get()!.title, 'Introduction to Computer Systems')
  assert.equal((await me('/api/settings', 'PUT', { onboarded: false })).status, 400)  // no going back
})

test('courses named only by their code get UBC titles, at startup and when added again', async () => {
  const { Database } = await import('./db.js')
  const { backfillCourseTitles, ensureCourse } = await import('./catalog.js')
  const { mkdtempSync } = await import('node:fs')
  const { tmpdir } = await import('node:os')
  const { join } = await import('node:path')
  const dir = join(mkdtempSync(join(tmpdir(), 'titles-')), 'db.sqlite')
  // A database from before universities: courses only in the shared list. Opening it copies them to UBC, once.
  const old = new Database(dir)
  old.sql.prepare("INSERT INTO courses (code, title) VALUES ('CPSC 320','CPSC 320'), ('CPSC 313','Hardware'), ('ZZZZ 999','ZZZZ 999')").run()
  old.sql.exec("DELETE FROM school_courses; DELETE FROM app_config WHERE key='schoolCourses'")
  old.close()
  const db = new Database(dir)
  backfillCourseTitles(db)
  const title = (code: string) => db.sql.prepare("SELECT title FROM school_courses WHERE school='University of British Columbia (UBC)' AND code=?").get(code)!.title
  assert.deepEqual(['CPSC 320', 'CPSC 313', 'ZZZZ 999'].map(title), ['Intermediate Algorithm Design and Analysis', 'Hardware', 'ZZZZ 999'])
  ensureCourse(db, 'CPSC 221', 'CPSC 221')  // a "title" that is just the code
  assert.equal(title('CPSC 221'), 'Basic Algorithms and Data Structures')
  db.sql.close()
})

test('invite links expire after 7 days', async () => {
  const { call, anon, db } = await fixture()
  const token = tokenOf((await (await call('/api/admin/invites', 'POST')).json()).url)
  db.sql.prepare('UPDATE account_links SET expires_at=?').run(Date.now() - 1)
  assert.equal((await anon(`/api/auth/links/${token}`)).status, 404)
})

test('reset links: new one cancels the old, redeeming ends other sessions', async () => {
  const { call, anon, userCaller, login, db } = await fixture()
  const { user, call: oldSession } = await userCaller('maya')
  const first = tokenOf((await (await call(`/api/admin/users/${user.id}/reset-link`, 'POST')).json()).url)
  const second = tokenOf((await (await call(`/api/admin/users/${user.id}/reset-link`, 'POST')).json()).url)
  assert.equal((await anon(`/api/auth/links/${first}`)).status, 404)
  assert.deepEqual(await (await anon(`/api/auth/links/${second}`)).json(), { kind: 'reset', username: 'maya' })
  const row = db.sql.prepare('SELECT expires_at FROM account_links WHERE kind=?').get('reset')!
  assert.ok(Number(row.expires_at) - Date.now() <= 24 * 3600000 && Number(row.expires_at) - Date.now() > 23 * 3600000)
  assert.equal((await anon(`/api/auth/links/${second}`, 'POST', { password: 'short' })).status, 400)
  assert.equal((await anon(`/api/auth/links/${second}`, 'POST', { password: 'a-brand-new-password' })).status, 200)
  assert.equal((await oldSession('/api/state')).status, 401)
  assert.equal((await login('maya', 'maya-password')).status, 401)
  assert.equal((await login('maya', 'a-brand-new-password')).status, 200)
})

test('a disabled user with a live session is signed out on the next request', async () => {
  const { userCaller, db } = await fixture()
  const { user, call: maya } = await userCaller('maya')
  assert.equal((await maya('/api/state')).status, 200)
  db.sql.prepare('UPDATE users SET disabled=1 WHERE id=?').run(user.id)
  assert.equal((await maya('/api/state')).status, 401)
})

test('cross-origin writes are still rejected when signed in', async () => {
  const { call } = await fixture()
  assert.equal((await call('/api/settings', 'PUT', { voice: 'am_adam' }, { Origin: 'https://evil.example' })).status, 403)
})

test('the signed-out app shell loads for link and sign-in pages', async () => {
  const shell = mkdtempSync(join(tmpdir(), 'scholarreel-shell-'))
  writeFileSync(join(shell, 'index.html'), '<!doctype html><title>ScholarReel</title>')
  writeFileSync(join(shell, 'manifest.webmanifest'), '{}')
  const { anon } = await fixture(undefined, undefined, shell)
  for (const path of ['/', '/link/abc', '/manifest.webmanifest']) {
    const response = await anon(path)
    assert.equal(response.status, 200, path)
  }
  assert.match(await (await anon('/link/abc')).text(), /ScholarReel/)
  rmSync(shell, { recursive: true, force: true })
})
