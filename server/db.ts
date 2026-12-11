import { DatabaseSync } from 'node:sqlite'
import { mkdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import type { Course, Job, JobInput, Video, Voice } from '../src/types.js'
import type { User } from './auth.js'
import { UBC, universityOf } from '../src/lib/universities.js'

export type FeedTab = 'foryou' | 'upcoming' | 'mine'
export interface Settings { myCourses: string[]; voice: Voice; hiddenFeeds?: FeedTab[]; showSource?: boolean
  /** A UBC major's name from shared/ubc-majors.json, or '' for undecided (always '' away from UBC). */
  major?: string
  /** The person's university; missing means UBC (src/lib/universities.ts). */
  university?: string
  /** false only for someone who joined and hasn't finished onboarding; missing means done. */
  onboarded?: boolean }
export class Database {
  readonly sql: DatabaseSync
  constructor(readonly dataDir: string) {
    for (const path of ['', 'media', 'source', 'work', 'uploads']) mkdirSync(join(dataDir, path), { recursive: true })
    this.sql = new DatabaseSync(join(dataDir, 'scholarreel.sqlite'))
    this.sql.exec('PRAGMA busy_timeout=5000; PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON;')
    this.sql.exec(readFileSync(new URL('../shared/schema.sql', import.meta.url), 'utf8'))
    this.migrate()
  }
  /** Columns added after the first release. Not tracked by user_version: the worker re-runs schema.sql, which resets it. */
  private migrate() {
    const add = (table: string, column: string, type: string) => {
      const columns = this.sql.prepare(`PRAGMA table_info(${table})`).all().map(row => row.name)
      if (!columns.includes(column)) this.sql.exec(`ALTER TABLE ${table} ADD COLUMN ${column} ${type}`)
    }
    add('videos', 'owner_id', 'TEXT')
    add('videos', 'removed_at', 'INTEGER')
    add('jobs', 'owner_id', 'TEXT')
    add('videos', 'replaced_by', 'TEXT')
    add('requests', 'quiz_id', 'TEXT')
    add('requests', 'topic', 'TEXT')
    add('videos', 'school', 'TEXT')   // the university it was made at; NULL means UBC
    add('quizzes', 'school', 'TEXT')  // likewise
    // Courses became per university. Every course from before was a UBC course; copy them over once.
    if (!this.sql.prepare("SELECT 1 FROM app_config WHERE key='schoolCourses'").get()) {
      this.sql.prepare('INSERT OR IGNORE INTO school_courses (school, code, title) SELECT ?, code, title FROM courses').run(UBC)
      this.sql.exec("INSERT INTO app_config VALUES ('schoolCourses', 'copied')")
    }
    this.sql.exec(`CREATE INDEX IF NOT EXISTS jobs_owner ON jobs(owner_id, created_at);
      CREATE TRIGGER IF NOT EXISTS video_owner AFTER UPDATE OF video_id ON jobs WHEN NEW.video_id IS NOT NULL
      BEGIN UPDATE videos SET owner_id=NEW.owner_id WHERE id=NEW.video_id AND owner_id IS NULL; END;
      CREATE TRIGGER IF NOT EXISTS video_school AFTER UPDATE OF video_id ON jobs WHEN NEW.video_id IS NOT NULL
      BEGIN UPDATE videos SET school=json_extract(NEW.input, '$.school') WHERE id=NEW.video_id AND school IS NULL; END;`)
  }
  private background = new Set<Promise<unknown>>()
  /** Background work (quiz cards) that tests and shutdown can wait for. */
  track(promise: Promise<unknown>) { this.background.add(promise); void promise.finally(() => this.background.delete(promise)) }
  async settle() { while (this.background.size) await Promise.allSettled([...this.background]) }
  close() { this.sql.close() }
  /** The courses at one university. */
  courses(school: string): Course[] {
    return this.sql.prepare('SELECT code, title FROM school_courses WHERE school=? ORDER BY code').all(school) as unknown as Course[]
  }
  settings(): Settings { return JSON.parse(this.sql.prepare('SELECT data FROM settings WHERE id=1').get()!.data as string) }
  private static VIDEO_SELECT = `SELECT v.id, v.metadata, v.status, v.owner_id, v.removed_at, v.replaced_by, v.school, u.username AS author,
    (SELECT COUNT(*) FROM user_reactions r WHERE r.video_id = v.id AND r.kind = 'like') AS like_count,
    (SELECT COUNT(*) FROM dislikes d WHERE d.video_id = v.id) AS dislike_count,
    (SELECT COUNT(DISTINCT p.user_id) FROM reports p WHERE p.video_id = v.id AND p.kind != 'mispronounced'
      AND p.state IN ('open','closed') AND p.user_id IS NOT v.owner_id) AS reporter_count
    FROM videos v LEFT JOIN users u ON u.id = v.owner_id`
  /** Set by the app: whether the viewer may regenerate this reel now. */
  canRegenerate: (videoId: string, viewer: User) => boolean = () => false
  feedbackThreshold(): number {
    const row = this.sql.prepare("SELECT value FROM app_config WHERE key='feedbackThreshold'").get()
    return row ? Number(row.value) : 3
  }
  /**
   * linkCode: the course this reel was added to at the viewer's university, when it was made at another one; the
   * viewer sees it under that code. elsewhere marks a reel from another university that isn't in any course here.
   */
  private toVideo(row: Record<string, unknown>, viewer?: User, linkCode?: string, elsewhere = false): Video {
    return { ...JSON.parse(row.metadata as string), ...(linkCode ? { courseCode: linkCode } : {}), school: (row.school as string) || UBC,
      ...(elsewhere ? { elsewhere: true } : {}), status: row.status, authorId: (row.owner_id as string) ?? '',
      authorName: (row.author as string) ?? '', mine: !!viewer && row.owner_id === viewer.id,
      ...(row.removed_at != null ? { removedAt: Number(row.removed_at) } : {}),
      ...(row.replaced_by ? { replacedBy: this.newestVersion(row.replaced_by as string) } : {}),
      // Counts reach only the author and the admin.
      ...(viewer && (viewer.isAdmin || row.owner_id === viewer.id) ? { feedback: {
        likes: Number(row.like_count), dislikes: Number(row.dislike_count), reporters: Number(row.reporter_count),
        threshold: this.feedbackThreshold(), canRegenerate: this.canRegenerate(row.id as string, viewer) } } : {}) }
  }
  /** Follows replaced_by links to the newest version. */
  private newestVersion(id: string): string {
    for (let hops = 0; hops < 50; hops++) {
      const next = this.sql.prepare('SELECT replaced_by FROM videos WHERE id=?').get(id)?.replaced_by as string | null | undefined
      if (!next) break
      id = next
    }
    return id
  }
  /** The course each reel from another university was added to at this one. */
  private linksAt(school: string) {
    return new Map(this.sql.prepare('SELECT video_id, course_code FROM reel_links WHERE school=?').all(school)
      .map(row => [row.video_id as string, row.course_code as string]))
  }
  /**
   * Published reels at the viewer's university (made there, or added to one of its courses) that aren't removed or
   * replaced by a newer version, plus the viewer's own reels and drafts.
   */
  visibleVideos(viewer: User): Video[] {
    const school = universityOf(viewer.settings), links = this.linksAt(school)
    return this.sql.prepare(`${Database.VIDEO_SELECT} WHERE v.removed_at IS NULL AND v.replaced_by IS NULL AND (v.status='published' OR v.owner_id=?)
      ORDER BY v.created_at DESC, v.id`).all(viewer.id)
      .filter(row => row.owner_id === viewer.id || ((row.school as string) || UBC) === school || links.has(row.id as string))
      .map(row => this.toVideo(row, viewer, links.get(row.id as string)))
  }
  /** Live published reels from other universities that aren't in a course at the viewer's: the ones to suggest. */
  elsewhereVideos(viewer: User): Video[] {
    const school = universityOf(viewer.settings), links = this.linksAt(school)
    return this.sql.prepare(`${Database.VIDEO_SELECT} WHERE v.removed_at IS NULL AND v.replaced_by IS NULL AND v.status='published'
      AND COALESCE(v.school, ?) <> ? ORDER BY v.created_at DESC, v.id`).all(UBC, school)
      .filter(row => !links.has(row.id as string) && row.owner_id !== viewer.id)
      .map(row => this.toVideo(row, viewer, undefined, true))
  }
  /** Reels in a course at one university: made there under that code, or added to it from elsewhere. */
  reelsInCourse(school: string, code: string, where = 'v.removed_at IS NULL AND v.replaced_by IS NULL'): Record<string, unknown>[] {
    return this.sql.prepare(`SELECT v.id, v.metadata FROM videos v WHERE ${where} AND ((COALESCE(v.school, ?)=? AND v.course_code=?)
      OR EXISTS (SELECT 1 FROM reel_links l WHERE l.video_id=v.id AND l.school=? AND l.course_code=?)) ORDER BY v.created_at DESC LIMIT 200`)
      .all(UBC, school, code, school, code)
  }
  /** One reel if the viewer may see it. The admin also sees removed reels when includeRemoved is set. */
  visibleVideo(viewer: User, id: string, opts: { includeRemoved?: boolean } = {}): Video | undefined {
    const row = this.sql.prepare(`${Database.VIDEO_SELECT} WHERE v.id=?`).get(id)
    if (!row) return
    const removed = row.removed_at != null
    if (removed && !(opts.includeRemoved && viewer.isAdmin)) return
    if (!removed && row.status !== 'published' && row.owner_id !== viewer.id && !viewer.isAdmin) return
    // A reel from another university still opens from a link or a suggestion; it says so, so it can be added here.
    const school = universityOf(viewer.settings)
    const link = this.sql.prepare('SELECT course_code FROM reel_links WHERE video_id=? AND school=?').get(id, school)?.course_code as string | undefined
    const away = ((row.school as string) || UBC) !== school
    return this.toVideo(row, viewer, away ? link : undefined, away && !link && row.owner_id !== viewer.id)
  }
  /** Every reel one person made, for the admin: drafts, removed reels and older versions included, newest first. */
  videosBy(viewer: User, ownerId: string): Video[] {
    return this.sql.prepare(`${Database.VIDEO_SELECT} WHERE v.owner_id=? ORDER BY v.created_at DESC, v.id`).all(ownerId)
      .map(row => this.toVideo(row, viewer))
  }
  removedVideos(viewer: User): Video[] {
    return this.sql.prepare(`${Database.VIDEO_SELECT} WHERE v.removed_at IS NOT NULL ORDER BY v.removed_at DESC`).all()
      .map(row => this.toVideo(row, viewer))
  }
  ownerOf(id: string): string | undefined {
    return this.sql.prepare('SELECT owner_id FROM videos WHERE id=?').get(id)?.owner_id as string | undefined
  }
  userJobs(userId: string): Job[] {
    return this.sql.prepare('SELECT id FROM jobs WHERE dismissed=0 AND owner_id=? ORDER BY created_at DESC').all(userId)
      .map(row => this.job(row.id as string)!)
  }
  jobOwner(id: string): string | undefined {
    return this.sql.prepare('SELECT owner_id FROM jobs WHERE id=?').get(id)?.owner_id as string | undefined
  }
  reactionsOf(userId: string, kind: 'like' | 'save'): string[] {
    return this.sql.prepare(`SELECT r.video_id FROM user_reactions r JOIN videos v ON v.id = r.video_id
      WHERE r.user_id=? AND r.kind=? AND v.removed_at IS NULL`).all(userId, kind).map(row => row.video_id as string)
  }
  dislikesOf(userId: string): string[] {
    return this.sql.prepare(`SELECT d.video_id FROM dislikes d JOIN videos v ON v.id = d.video_id
      WHERE d.user_id=? AND v.removed_at IS NULL`).all(userId).map(row => row.video_id as string)
  }
  saveUserSettings(userId: string, settings: Settings) {
    this.sql.prepare('UPDATE users SET settings=? WHERE id=?').run(JSON.stringify(settings), userId)
  }
  video(id: string): Video | undefined {
    const row = this.sql.prepare('SELECT metadata,status FROM videos WHERE id=?').get(id)
    return row ? { ...JSON.parse(row.metadata as string), status: row.status } : undefined
  }
  videos(): Video[] {
    return this.sql.prepare('SELECT metadata,status FROM videos ORDER BY created_at DESC,id').all()
      .map(row => ({ ...JSON.parse(row.metadata as string), status: row.status }))
  }
  job(id: string): Job | undefined {
    const row = this.sql.prepare('SELECT * FROM jobs WHERE id=?').get(id)
    if (!row) return
    const input = JSON.parse(row.input as string) as JobInput & { kind?: 'upload' }
    return { id, courseCode: input.courseCode, title: row.title as string, voice: input.voice,
      state: row.state as Job['state'], createdAt: Number(row.created_at), kind: input.kind || 'generation',
      ...(row.video_id ? { videoId: row.video_id as string } : {}), ...(row.error ? { error: row.error as string } : {}) }
  }
  jobs(): Job[] {
    return this.sql.prepare('SELECT id FROM jobs WHERE dismissed=0 ORDER BY created_at DESC').all().map(row => this.job(row.id as string)!)
  }
  reactions(kind: 'like' | 'save'): string[] {
    return this.sql.prepare('SELECT video_id FROM reactions WHERE kind=?').all(kind).map(row => row.video_id as string)
  }
  private depth = 0
  /** BEGIN IMMEDIATE ... COMMIT. A nested call joins the outer transaction. */
  transaction<T>(action: () => T): T {
    if (this.depth > 0) return action()
    this.sql.exec('BEGIN IMMEDIATE')
    this.depth++
    try { const result = action(); this.sql.exec('COMMIT'); return result }
    catch (error) { this.sql.exec('ROLLBACK'); throw error }
    finally { this.depth-- }
  }
}
