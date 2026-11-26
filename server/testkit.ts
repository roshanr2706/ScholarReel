import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import type { Server } from 'node:http'
import type { AddressInfo } from 'node:net'
import { Database } from './db.js'
import { createApp } from './app.js'
import { createUser } from './auth.js'

export const ADMIN = { username: 'root', password: 'root-password-1' }
export type Caller = (path: string, method?: string, body?: unknown, headers?: Record<string, string>) => Promise<Response>

const cleanup: (() => Promise<void>)[] = []
export async function closeFixtures() { for (const action of cleanup.splice(0)) await action() }

/** A real server on a temp database. `call` is signed in as the admin; `anon` has no session. */
export async function fixture(apiKey?: string, maxUploadBytes?: number, staticDir?: string) {
  const dir = mkdtempSync(join(tmpdir(), 'scholarreel-'))
  const db = new Database(dir)
  const server: Server = await new Promise(resolve => {
    const s = createApp(db, { apiKey, maxUploadBytes, staticDir, admin: ADMIN, allowedOrigins: ['https://frontend.example'] })
      .listen(0, '127.0.0.1', () => resolve(s))
  })
  cleanup.push(async () => { await new Promise<void>(resolve => server.close(() => resolve())); db.close(); rmSync(dir, { recursive: true, force: true }) })
  const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`
  const raw = (cookie: string | undefined): Caller => (path, method = 'GET', body, headers) => fetch(url + path, {
    method, redirect: 'manual',
    headers: { 'Content-Type': 'application/json', ...(cookie ? { Cookie: cookie } : {}), ...headers },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  })
  const anon = raw(undefined)
  const login = (username: string, password: string, headers?: Record<string, string>) =>
    anon('/api/auth/login', 'POST', { username, password }, headers)
  const cookieOf = (response: Response) => response.headers.get('set-cookie')?.split(';')[0]
  const signIn = async (username: string, password: string) => {
    const response = await login(username, password)
    if (response.status !== 200) throw new Error(`sign-in failed: ${response.status}`)
    return raw(cookieOf(response))
  }
  /** Creates a user directly and returns a caller signed in as them. */
  const userCaller = async (username: string, opts: { canGenerate?: boolean } = {}) => {
    const user = createUser(db, username, `${username}-password`, opts)
    return { user, call: await signIn(username, `${username}-password`) }
  }
  const adminCookie = cookieOf(await login(ADMIN.username, ADMIN.password))
  const call = raw(adminCookie)
  const upload = (form: FormData, cookie = adminCookie) =>
    fetch(url + '/api/videos/upload', { method: 'POST', body: form, headers: cookie ? { Cookie: cookie } : {} })
  return { db, dir, url, call, anon, login, signIn, userCaller, cookieOf, upload }
}
