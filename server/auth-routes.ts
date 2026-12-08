import type { Express, NextFunction, Request, Response } from 'express'
import { z } from 'zod'
import type { Database } from './db.js'
import {
  SESSION_TTL_MS, can, createSession, entitlement, type Entitlement, createUser, endAllSessions, endSession, httpError, newToken, sessionUser,
  setPassword, tokenHash, usedToday, userById, userByName, verifyPassword, passwordHashOf, type User,
} from './auth.js'

declare global {
  // eslint-disable-next-line @typescript-eslint/no-namespace
  namespace Express { interface Request { user?: User; sessionToken?: string } }
}

export interface PublicUser { id: string; username: string; isAdmin: boolean; canGenerate: boolean; entitlement: Entitlement
  /** Set only for someone with a daily limit, so the app can say why "make" became "request". */
  dailyLimit?: { perDay: number; usedToday: number } }

const COOKIE = 'sr_session'
const FAIL_WINDOW_MS = 15 * 60000
const MAX_FAILURES = 5
const INVITE_TTL_MS = 7 * 86400000
const RESET_TTL_MS = 24 * 3600000
const WRONG = 'Wrong username or password.'
const DEAD_LINK = 'This link has expired or was already used.'

export function readCookie(req: Request, name = COOKIE): string | undefined {
  for (const part of (req.headers.cookie || '').split(';')) {
    const [key, ...rest] = part.trim().split('=')
    if (key === name) return decodeURIComponent(rest.join('='))
  }
}

function setSessionCookie(req: Request, res: Response, token: string) {
  res.cookie(COOKIE, token, { httpOnly: true, sameSite: 'lax', path: '/', maxAge: SESSION_TTL_MS, secure: req.secure })
}

export function publicUser(db: Database, user: User, generationEnabled: boolean): PublicUser {
  return { id: user.id, username: user.username, isAdmin: user.isAdmin, canGenerate: generationEnabled && can(db, user, 'generate'),
    entitlement: entitlement(db, user, generationEnabled),
    ...(perDay(user) ? { dailyLimit: { perDay: perDay(user)!, usedToday: usedToday(db, user) } } : {}) }
}

const perDay = (user: User) => (user.limits.generationsPerDay ?? 0) > 0 ? user.limits.generationsPerDay : null

/** Signed-in gate for /api and /media. Sets req.user and keeps last_active_at roughly current. */
export function sessionGate(db: Database) {
  return (req: Request, res: Response, next: NextFunction) => {
    const token = readCookie(req)
    const user = sessionUser(db, token)
    if (!user) { res.status(401).json({ error: 'Sign in to continue.' }); return }
    req.user = user
    req.sessionToken = token
    if (!user.lastActiveAt || Date.now() - user.lastActiveAt > 60000)
      db.sql.prepare('UPDATE users SET last_active_at=? WHERE id=?').run(Date.now(), user.id)
    next()
  }
}

export function requireAdmin(db: Database) {
  return (req: Request, res: Response, next: NextFunction) => {
    if (!req.user || !can(db, req.user, 'admin')) { res.status(403).json({ error: 'Only the admin can do that.' }); return }
    next()
  }
}

const credentials = z.object({ username: z.string().trim().min(1).max(64), password: z.string().min(1).max(200) })

/** Routes that work without a session: sign in and the invite/reset link pages. */
export function mountPublicAuthRoutes(app: Express, db: Database, generationEnabled: () => boolean) {
  const recentFailures = (key: string) =>
    Number(db.sql.prepare('SELECT COUNT(*) n FROM login_failures WHERE key=? AND at>?').get(key, Date.now() - FAIL_WINDOW_MS)!.n)

  app.post('/api/auth/login', (req, res) => {
    const { username, password } = credentials.parse(req.body)
    // The username counter is per IP, so strangers can't lock someone out by guessing their name.
    const keys = [`u:${username.toLowerCase()}|${req.ip}`, `ip:${req.ip}`]
    if (keys.some(key => recentFailures(key) >= MAX_FAILURES)) {
      res.status(429).json({ error: 'Too many attempts. Try again in 15 minutes.' }); return
    }
    const user = userByName(db, username)
    const hash = user && passwordHashOf(db, user.id)
    if (!user || !hash || user.disabled || !verifyPassword(password, hash)) {
      const now = Date.now()
      db.transaction(() => {
        for (const key of keys) db.sql.prepare('INSERT INTO login_failures VALUES (?,?)').run(key, now)
        db.sql.prepare('DELETE FROM login_failures WHERE at<?').run(now - FAIL_WINDOW_MS)
      })
      res.status(401).json({ error: WRONG }); return
    }
    db.sql.prepare('DELETE FROM login_failures WHERE key=?').run(keys[0])
    setSessionCookie(req, res, createSession(db, user.id))
    res.json({ user: publicUser(db, user, generationEnabled()) })
  })

  app.post('/api/auth/logout', (req, res) => {
    const token = readCookie(req)
    if (token) endSession(db, token)
    res.clearCookie(COOKIE, { path: '/' }).sendStatus(204)
  })

  const liveLink = (token: string) => {
    const row = db.sql.prepare('SELECT kind,user_id,expires_at,used_at FROM account_links WHERE token_hash=?').get(tokenHash(token))
    if (!row || row.used_at != null || Number(row.expires_at) <= Date.now()) return
    return { kind: row.kind as 'invite' | 'reset', userId: row.user_id as string | null }
  }

  app.get('/api/auth/links/:token', (req, res) => {
    const link = liveLink(req.params.token)
    const user = link?.userId ? userById(db, link.userId) : undefined
    if (!link || (link.kind === 'reset' && (!user || user.disabled))) { res.status(404).json({ error: DEAD_LINK }); return }
    res.json(link.kind === 'invite' ? { kind: 'invite' } : { kind: 'reset', username: user!.username })
  })

  app.post('/api/auth/links/:token', (req, res) => {
    const body = z.object({ username: z.string().trim().max(64).optional(), password: z.string().max(200) }).parse(req.body)
    const hash = tokenHash(req.params.token)
    const user = db.transaction(() => {
      const link = liveLink(req.params.token)
      if (!link) throw httpError(404, DEAD_LINK)
      let account: User | undefined
      if (link.kind === 'invite') {
        account = createUser(db, body.username ?? '', body.password, { onboarding: true })
      } else {
        account = link.userId ? userById(db, link.userId) : undefined
        if (!account || account.disabled) throw httpError(404, DEAD_LINK)
        setPassword(db, account.id, body.password)
        endAllSessions(db, account.id)
      }
      db.sql.prepare('UPDATE account_links SET used_at=?, user_id=? WHERE token_hash=?').run(Date.now(), account.id, hash)
      return account
    })
    setSessionCookie(req, res, createSession(db, user.id))
    res.json({ user: publicUser(db, user, generationEnabled()) })
  })
}

/** Signed-in routes: who am I, and the admin's link makers. */
export function mountSessionAuthRoutes(app: Express, db: Database, generationEnabled: () => boolean) {
  app.get('/api/auth/me', (req, res) => { res.json({ user: publicUser(db, req.user!, generationEnabled()) }) })

  const makeLink = (req: Request, kind: 'invite' | 'reset', userId: string | null) => {
    const token = newToken(), now = Date.now()
    db.transaction(() => {
      if (kind === 'reset') db.sql.prepare("DELETE FROM account_links WHERE kind='reset' AND user_id=? AND used_at IS NULL").run(userId)
      db.sql.prepare('INSERT INTO account_links VALUES (?,?,?,?,?,NULL)')
        .run(tokenHash(token), kind, userId, req.user!.id, now + (kind === 'invite' ? INVITE_TTL_MS : RESET_TTL_MS))
    })
    return `${req.protocol}://${req.get('host')}/link/${token}`
  }

  const admin = requireAdmin(db)
  app.post('/api/admin/invites', admin, (req, res) => { res.status(201).json({ url: makeLink(req, 'invite', null) }) })
  app.post('/api/admin/users/:id/reset-link', admin, (req, res) => {
    if (!userById(db, req.params.id as string)) { res.status(404).json({ error: 'User not found.' }); return }
    res.status(201).json({ url: makeLink(req, 'reset', req.params.id as string) })
  })
}
