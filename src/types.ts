export type HookStyle = 'problem' | 'puzzle' | 'question' | 'analogy' | 'surprising_number'
export type Segment = 'hook' | 'concept' | 'walkthrough' | 'takeaway'
export type Voice = 'af_heart' | 'am_adam'
export type FeedScope = 'mine' | 'all'

export interface Beat {
  segment: Segment
  narration: string
  primitive: string
  durationSec: number
  /** animation-to-audio ratio; healthy range is 0.9–1.4 */
  pacing: number
}

export interface Video {
  id: string
  /** The course at the viewer's university: where it was made, or the course someone there added it to. */
  courseCode: string
  /** The university it was made at. */
  school?: string
  /** From another university and not in any course at the viewer's yet: it can be added to one. */
  elsewhere?: boolean
  series: string
  episode: number
  total: number
  title: string
  hookStyle: HookStyle
  topics: string[]
  beats: Beat[]
  status: 'published' | 'draft'
  likes: number
  /** Who made the reel. */
  authorId?: string
  authorName?: string
  /** True when the signed-in person made it. */
  mine?: boolean
  removedAt?: number
  /** Set by regeneration: this reel's version number and the reel it replaces. */
  version?: number
  replaces?: string
  /** The newest version, when a newer one has been posted. */
  replacedBy?: string
  /** Only for the author and the admin. */
  feedback?: { likes: number; dislikes: number; reporters: number; threshold: number; canRegenerate: boolean }
  createdAt: number
  origin?: 'generation' | 'upload'
  durationSec?: number
  mediaUrl?: string
  posterUrl?: string
  sourceUrl?: string
  measured?: boolean
  sayRows?: {
    segment: Segment
    beatIndex: number
    sentence: string
    say: string
    durationSec: number
    audioDurationSec: number
    pacing: number
  }[]
}

/** The signed-in person, as the server describes them. */
export interface PublicUser {
  id: string
  username: string
  isAdmin: boolean
  canGenerate: boolean
  entitlement?: Entitlement
  /** Only for someone with a daily limit: how many reels they may start today and how many they have. */
  dailyLimit?: { perDay: number; usedToday: number }
}

/** A reel someone asked the admin to make. */
export interface ReelRequest {
  id: string
  title: string
  state: 'pending' | 'approved' | 'declined'
  reason?: string
  createdAt: number
}

export type ReportKind = 'wrong_fact' | 'confusing' | 'mispronounced' | 'visual'

/** A viewer's report of a problem, shown publicly under the reel. */
export interface ReportView {
  id: string
  kind: ReportKind
  sentence?: string
  sentenceIndex?: number
  atSec?: number
  note: string
  username: string
  mine: boolean
  reply?: string
  replyBy?: string
  state: 'open' | 'closed' | 'addressed'
  addressedIn?: string
  addressedVersion?: number
  createdAt: number
}

export interface Course {
  code: string
  title: string
}

export type JobState = 'queued' | 'scripting' | 'voicing' | 'rendering' | 'muxing' | 'draft' | 'failed'

export interface Job {
  id: string
  kind?: 'generation' | 'upload' | 'regenerate'
  courseCode: string
  title: string
  voice: Voice
  state: JobState
  createdAt: number
  videoId?: string
  error?: string
}

export interface JobInput {
  courseCode: string
  courseTitle: string
  rawNotes: string
  voice: Voice
  hookStyle?: HookStyle
  studyFor?: { quizId: string; topic?: string }
  /** A suggested reel's title, when long notes were split. */
  title?: string
}

export interface UploadInput {
  courseCode: string
  courseTitle?: string
  title: string
  series?: string
  episode?: number
  total?: number
  hookStyle?: HookStyle
  /** A fixed version of this reel (uploads only). */
  replaces?: string
  /** Topics the uploader names, separated by ; or , (shown before topics heard in the transcript). */
  topics?: string
}

export type FeedTab = 'foryou' | 'upcoming' | 'mine'
export type Entitlement = 'generate' | 'request' | 'upgrade' | 'none'

/** A quiz or other assessment people study for. Metadata only: never part of a reel's content. */
export interface Quiz {
  id: string
  courseCode: string
  term: string
  name: string
  /** "CPSC 313 · Quiz 4" */
  label: string
  /** YYYY-MM-DD, the most common date people gave. */
  date: string
  members: number
  joined: boolean
  myDate: string | null
  upcoming: boolean
}

export interface ReelScore { videoId: string; voters: number; score: number | null; tagged: boolean }

export interface QuizDetail {
  quiz: Quiz
  reels: ReelScore[]
  topics: { topic: string; reelIds: string[] }[]
  pastTerms: { quiz: Quiz; nameMatch: boolean; overlap: number; reels: ReelScore[] }[]
}

export interface QuizCardView {
  id: string
  videoId: string
  beatIndex: number
  kind: 'mc' | 'tf' | 'short'
  prompt: string
  choices: string[] | null
  answer: string
  explanation: string
}

/** why: on a quiz's picks, the reason it's suggested ("Covers caches"). */
export type FeedItem = { kind: 'reel'; videoId: string; quizId?: string; why?: string } | { kind: 'card'; card: QuizCardView; quizId?: string }
/**
 * Watch narrowed to one thing: studying a quiz (its reels and cards), scrolling reels suggested for a quiz to add
 * them, or one course start to finish.
 */
export type FeedFocus = { kind: 'study'; quiz: Quiz } | { kind: 'picks'; quiz: Quiz } | { kind: 'course'; code: string }

/** What Create is opened with from Study: the course, and the quiz and topic the reel is for. */
/** POST /api/jobs/plan: one reel, or several suggested reels when the notes are too long for one. */
export interface NotesPart { title: string; rawNotes: string; words: number }
export interface NotesPlan { reels: NotesPart[]; mode: 'generate' | 'request' | 'none'; left: number }

export interface CreatePrefill { course: string; quiz?: { id: string; label: string }; topic?: string }

/** UBC Vancouver's subjects and undergraduate courses, and its majors, from GET /api/catalog. */
export interface CatalogSubject { code: string; title: string; courses: [string, string][] }
export interface CatalogMajor { name: string; subjects: string[] }
export interface Catalog { subjects: CatalogSubject[]; majors: CatalogMajor[]
  /** Away from UBC there is no course list: subjects come from courses people there added, and any code may be typed. */
  open?: boolean }
