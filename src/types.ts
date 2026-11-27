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
  courseCode: string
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
}

/** A reel someone asked the admin to make. */
export interface ReelRequest {
  id: string
  title: string
  state: 'pending' | 'approved' | 'declined'
  reason?: string
  createdAt: number
}

export interface Course {
  code: string
  title: string
}

export type JobState = 'queued' | 'scripting' | 'voicing' | 'rendering' | 'muxing' | 'draft' | 'failed'

export interface Job {
  id: string
  kind?: 'generation' | 'upload'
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
}

export interface UploadInput {
  courseCode: string
  courseTitle?: string
  title: string
  series?: string
  episode?: number
  total?: number
  hookStyle?: HookStyle
}
