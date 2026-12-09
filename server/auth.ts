import { createHash, randomBytes, randomUUID, scryptSync, timingSafeEqual } from 'node:crypto'
import type { Database } from './db.js'
import type { Voice } from '../src/types.js'

export interface User {
  id: string
  username: string
  isAdmin: boolean
  plan: string
  /** Stored as limits so plans and quotas can come later; the admin sets null (unlimited), 0 (off) or a number per day. */
  limits: { generationsPerDay: number | null }
  disabled: boolean
  settings: { myCourses: string[]; voice: Voice; hiddenFeeds?: ('foryou' | 'upcoming' | 'mine')[]; showSource?: boolean; major?: string; university?: string; onboarded?: boolean }
  createdAt: number
  lastActiveAt: number | null
}

export const SESSION_TTL_MS = 30 * 86400000
const RENEW_AFTER_MS = 3600000
const USERNAME = /^[A-Za-z0-9_.-]{3,24}$/

export const httpError = (status: number, message: string) => Object.assign(new Error(message), { status })
export const tokenHash = (token: string) => createHash('sha256').update(token).digest('hex')
export const newToken = () => randomBytes(32).toString('base64url')

export function hashPassword(password: string): string {
  const salt = randomBytes(16)
  const hash = scryptSync(password, salt, 64, { N: 16384, r: 8, p: 1 })
  return `scrypt$${salt.toString('base64')}$${hash.toString('base64')}`
}

export function verifyPassword(password: string, stored: string): boolean {
  const [scheme, salt, hash] = stored.split('$')
  if (scheme !== 'scrypt' || !salt || !hash) return false
  const expected = Buffer.from(hash, 'base64')
  const actual = scryptSync(password, Buffer.from(salt, 'base64'), expected.length, { N: 16384, r: 8, p: 1 })
  return actual.length === expected.length && timingSafeEqual(actual, expected)
}

export function validateUsername(username: string) {
  if (!USERNAME.test(username)) throw httpError(400, 'Usernames are 3–24 letters, digits, dots, dashes or underscores.')
}
export function validatePassword(password: string) {
  if (typeof password !== 'string' || password.length < 10 || password.length > 200) throw httpError(400, 'Passwords need at least 10 characters.')
}

function toUser(row: Record<string, unknown> | undefined): User | undefined {
  if (!row) return
  return { id: row.id as string, username: row.username as string, isAdmin: !!row.is_admin, plan: row.plan as string,
    limits: JSON.parse(row.limits as string), disabled: !!row.disabled, settings: JSON.parse(row.settings as string),
    createdAt: Number(row.created_at), lastActiveAt: row.last_active_at == null ? null : Number(row.last_active_at) }
}
export const userById = (db: Database, id: string) => toUser(db.sql.prepare('SELECT * FROM users WHERE id=?').get(id))
export const userByName = (db: Database, name: string) => toUser(db.sql.prepare('SELECT * FROM users WHERE username=?').get(name))
export const passwordHashOf = (db: Database, id: string) => db.sql.prepare('SELECT password_hash FROM users WHERE id=?').get(id)?.password_hash as string | undefined

export function createUser(db: Database, username: string, password: string, opts: { isAdmin?: boolean; canGenerate?: boolean; onboarding?: boolean } = {}): User {
  validateUsername(username)
  validatePassword(password)
  if (userByName(db, username)) throw httpError(409, 'That username is taken.')
  const id = randomUUID()
  const limits = { generationsPerDay: opts.isAdmin || opts.canGenerate ? null : 0 }
  // Someone who joins from an invite starts with onboarding: courses and a major, so For You fits from the first reel.
  const settings = { myCourses: [], voice: 'af_heart', ...(opts.onboarding ? { onboarded: false } : {}) }
  db.sql.prepare('INSERT INTO users (id,username,password_hash,is_admin,limits,settings,created_at) VALUES (?,?,?,?,?,?,?)')
    .run(id, username, hashPassword(password), opts.isAdmin ? 1 : 0, JSON.stringify(limits), JSON.stringify(settings), Date.now())
  return userById(db, id)!
}

export function setPassword(db: Database, userId: string, password: string) {
  validatePassword(password)
  db.sql.prepare('UPDATE users SET password_hash=? WHERE id=?').run(hashPassword(password), userId)
}

export function createSession(db: Database, userId: string): string {
  const token = newToken(), now = Date.now()
  db.sql.prepare('INSERT INTO sessions VALUES (?,?,?,?)').run(tokenHash(token), userId, now + SESSION_TTL_MS, now)
  return token
}

export function sessionUser(db: Database, token: string | undefined): User | undefined {
  if (!token) return
  const hash = tokenHash(token), now = Date.now()
  const row = db.sql.prepare('SELECT user_id,expires_at,renewed_at FROM sessions WHERE token_hash=?').get(hash)
  if (!row || Number(row.expires_at) <= now) return
  const user = userById(db, row.user_id as string)
  if (!user || user.disabled) return
  if (now - Number(row.renewed_at) > RENEW_AFTER_MS)
    db.sql.prepare('UPDATE sessions SET expires_at=?,renewed_at=? WHERE token_hash=?').run(now + SESSION_TTL_MS, now, hash)
  return user
}
export const endSession = (db: Database, token: string) => { db.sql.prepare('DELETE FROM sessions WHERE token_hash=?').run(tokenHash(token)) }
export const endAllSessions = (db: Database, userId: string) => { db.sql.prepare('DELETE FROM sessions WHERE user_id=?').run(userId) }

/** Creates the admin from .env or re-syncs its password. The first time, data from before accounts becomes the admin's. */
export function ensureAdmin(db: Database, username: string, password: string): User {
  return db.transaction(() => {
    const existing = toUser(db.sql.prepare('SELECT * FROM users WHERE is_admin=1 ORDER BY created_at LIMIT 1').get())
    if (existing) {
      if (existing.username !== username) {
        validateUsername(username)
        const clash = userByName(db, username)
        if (clash && clash.id !== existing.id) throw httpError(409, 'ADMIN_USERNAME is already used by another account.')
        db.sql.prepare('UPDATE users SET username=? WHERE id=?').run(username, existing.id)
      }
      const hash = passwordHashOf(db, existing.id)
      if (!hash || !verifyPassword(password, hash)) {
        setPassword(db, existing.id, password)
        endAllSessions(db, existing.id) // a rotated password signs out every old session
      }
      db.sql.prepare("UPDATE users SET limits='{\"generationsPerDay\":null}', disabled=0 WHERE id=?").run(existing.id)
      return userById(db, existing.id)!
    }
    const admin = createUser(db, username, password, { isAdmin: true })
    db.sql.prepare('UPDATE videos SET owner_id=? WHERE owner_id IS NULL').run(admin.id)
    db.sql.prepare('UPDATE jobs SET owner_id=? WHERE owner_id IS NULL').run(admin.id)
    const legacy = db.sql.prepare('SELECT data FROM settings WHERE id=1').get()
    if (legacy) db.sql.prepare('UPDATE users SET settings=? WHERE id=?').run(legacy.data as string, admin.id)
    db.sql.prepare('INSERT OR IGNORE INTO user_reactions SELECT ?, video_id, kind FROM reactions').run(admin.id)
    return userById(db, admin.id)!
  })
}

export const startOfToday = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d.getTime() }

/** The one permission check. Plans and quotas later only change the limits it reads. */
export function can(db: Database, user: User, action: 'generate' | 'admin'): boolean {
  if (user.disabled) return false
  if (action === 'admin') return user.isAdmin
  const limit = user.limits.generationsPerDay
  if (limit === null) return true
  if (limit <= 0) return false
  return usedToday(db, user) < limit
}

/** Jobs this person started since local midnight: what a daily limit counts. */
export function usedToday(db: Database, user: User): number {
  return Number(db.sql.prepare('SELECT COUNT(*) n FROM jobs WHERE owner_id=? AND created_at>=?').get(user.id, startOfToday())!.n)
}

export type Entitlement = 'generate' | 'request' | 'upgrade' | 'none'
/**
 * What a "make this reel" button may offer. Every plan today can at least request, so `upgrade` is only the hook
 * for paid tiers later. Generation also needs the server's API key.
 */
export function entitlement(db: Database, user: User, generationEnabled: boolean): Entitlement {
  if (user.disabled) return 'none'
  if (generationEnabled && can(db, user, 'generate')) return 'generate'
  return 'request'
}
