import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createServer, type Server } from 'node:http'
import type { AddressInfo } from 'node:net'
import { Database } from './db.js'
import { createApp, type AppOptions } from './app.js'
import { ensureCourse } from './catalog.js'
import { createUser } from './auth.js'

const SAY = (beatIndex: number, sentence: string) =>
  ({ segment: 'concept', beatIndex, sentence, say: sentence, durationSec: 3, audioDurationSec: 3, pacing: 1 })
export const DEFAULT_SAY_ROWS = [SAY(0, 'Bytes have an order.'), SAY(0, 'Little endian stores the low byte first.'), SAY(1, 'Big endian is the reverse.')]

/** Inserts a reel row (and a tiny media file) owned by `owner`. */
export function addReel(db: Database, dir: string, id: string, owner: string, status: 'draft' | 'published',
  opts: { origin?: 'upload'; meta?: Record<string, unknown>; school?: string; course?: string } = {}) {
  const course = opts.course ?? 'CPSC 213'
  ensureCourse(db, course, course === 'CPSC 213' ? 'Systems' : undefined, opts.school)
  const meta = { id, courseCode: course, series: 'Memory', episode: 1, total: 1, title: id, hookStyle: 'problem',
    topics: [], beats: [{ segment: 'concept', narration: 'Bytes have an order. Little endian stores the low byte first.', primitive: 'byte_row', durationSec: 6, pacing: 1 },
      { segment: 'takeaway', narration: 'Big endian is the reverse.', primitive: 'byte_row', durationSec: 3, pacing: 1 }],
    likes: 0, createdAt: Date.now(), mediaUrl: `/media/${id}.mp4`,
    ...(opts.origin ? { origin: opts.origin } : { sayRows: DEFAULT_SAY_ROWS }), ...opts.meta }
  db.sql.prepare('INSERT INTO videos (id,course_code,status,metadata,created_at,owner_id,school) VALUES (?,?,?,?,?,?,?)')
    .run(id, course, status, JSON.stringify(meta), meta.createdAt, owner, opts.school ?? null)
  writeFileSync(join(dir, 'media', `${id}.mp4`), Buffer.alloc(10, 1))
}

export const ADMIN = { username: 'root', password: 'root-password-1' }
export type Caller = (path: string, method?: string, body?: unknown, headers?: Record<string, string>) => Promise<Response>

/** Ports fetch refuses ("bad port"), from the Fetch standard. A random port can land on one. */
export const FETCH_BLOCKED_PORTS = new Set([0, 1, 7, 9, 11, 13, 15, 17, 19, 20, 21, 22, 23, 25, 37, 42, 43, 53, 69, 77, 79, 87, 95, 101, 102,
  103, 104, 109, 110, 111, 113, 115, 117, 119, 123, 135, 137, 139, 143, 161, 179, 389, 427, 465, 512, 513, 514, 515, 526, 530, 531, 532,
  540, 548, 554, 556, 563, 587, 601, 636, 989, 990, 993, 995, 1719, 1720, 1723, 2049, 3659, 4045, 4190, 5060, 5061, 6000, 6566, 6665,
  6666, 6667, 6668, 6669, 6679, 6697, 10080])

/** Listens on 127.0.0.1, trying again until the port is one fetch can reach. `pick` chooses the port to try (0 = any). */
export async function listenFetchable<T extends Server>(server: T, pick: () => number = () => 0): Promise<T> {
  for (;;) {
    await new Promise<void>((resolve, reject) => { server.once('error', reject); server.listen(pick(), '127.0.0.1', () => { server.off('error', reject); resolve() }) })
    if (!FETCH_BLOCKED_PORTS.has((server.address() as AddressInfo).port)) return server
    await new Promise(resolve => server.close(resolve))
  }
}

const cleanup: (() => Promise<void>)[] = []
export async function closeFixtures() { for (const action of cleanup.splice(0)) await action() }

/** A real server on a temp database. `call` is signed in as the admin; `anon` has no session. */
export async function fixture(apiKey?: string, maxUploadBytes?: number, staticDir?: string, extra: Partial<AppOptions> = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'scholarreel-'))
  const db = new Database(dir)
  const app = createApp(db, { apiKey, maxUploadBytes, staticDir, admin: ADMIN, allowedOrigins: ['https://frontend.example'], ...extra })
  const server = await listenFetchable(createServer(app))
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
