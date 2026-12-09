import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { Course, FeedTab, Job, JobInput, JobState, PublicUser, ReelRequest, UploadInput, Video, Voice } from './types'
import { request } from './lib/api'
import { UBC } from './lib/universities'
import { useAuth } from './components/AuthGate'

interface State {
  videos: Video[]
  jobs: Job[]
  courses: Course[]
  myCourses: string[]
  liked: string[]
  saved: string[]
  disliked: string[]
  voice: Voice
  hiddenFeeds: FeedTab[]
  /** Debug: show the Source tab (the reel's Manim export). Off by default. */
  showSource: boolean
  /** A UBC major's name, or '' when none is picked (always '' away from UBC). */
  major: string
  /** The person's university; UBC unless they picked another. */
  university: string
  /** false for someone from before universities who hasn't said which one they're at yet. */
  universityChosen: boolean
  /** false until someone who joined picks courses and a major. */
  onboarded: boolean
  generationEnabled: boolean
  generationReason?: string
  user?: PublicUser
  requests: ReelRequest[]
}

interface Store {
  state: State
  loading: boolean
  error: string
  clearError: () => void
  toggleLike: (id: string) => Promise<boolean>
  /** quizId: the quiz being studied, so the save counts as a vote for it. */
  toggleSave: (id: string, quizId?: string) => Promise<boolean>
  setHiddenFeeds: (hidden: FeedTab[]) => Promise<boolean>
  setShowSource: (on: boolean) => Promise<boolean>
  setMajor: (major: string) => Promise<boolean>
  setUniversity: (university: string) => Promise<boolean>
  /** Adds a reel from another university to one of this person's courses, so it shows here under that course. */
  addToCourse: (videoId: string, courseCode: string) => Promise<boolean>
  finishOnboarding: (courses: string[], major: string) => Promise<boolean>
  removeDislike: (id: string) => Promise<boolean>
  toggleCourse: (code: string) => Promise<boolean>
  addCourse: (code: string, title?: string) => Promise<boolean>
  setVoice: (v: Voice) => Promise<boolean>
  createJob: (input: JobInput) => Promise<boolean>
  createRequest: (input: JobInput) => Promise<boolean>
  refresh: () => Promise<void>
  dismissJob: (id: string) => Promise<boolean>
  publish: (id: string) => Promise<boolean>
  deleteVideo: (id: string) => Promise<boolean>
  uploadVideo: (file: File, input: UploadInput) => Promise<boolean>
}

export const JOB_STAGES: JobState[] = ['queued', 'scripting', 'voicing', 'rendering', 'muxing', 'draft']
const initial: State = { videos: [], jobs: [], courses: [], myCourses: [], liked: [], saved: [], disliked: [], voice: 'af_heart', hiddenFeeds: [], showSource: false, major: '', university: UBC, universityChosen: true, onboarded: true, generationEnabled: false, requests: [] }
const isSignedOut = (err: unknown) => (err as { status?: number })?.status === 401
const Ctx = createContext<Store | null>(null)

export function StoreProvider({ children }: { children: ReactNode }) {
  const { signedOut } = useAuth()
  const [state, setState] = useState<State>(initial)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [connectionError, setConnectionError] = useState('')
  const current = useRef(state)
  const revision = useRef(0)
  const applied = useRef(0)
  const mounted = useRef(true)
  const queue = useRef(Promise.resolve())

  const refresh = useCallback(async () => {
    const token = ++revision.current
    const next = await request<State>('/api/state')
    if (mounted.current && token > applied.current) {
      applied.current = token
      current.current = next
      setState(next)
    }
  }, [])

  useEffect(() => {
    mounted.current = true
    const poll = async () => {
      try { await refresh(); if (mounted.current) setConnectionError('') }
      catch (err) {
        if (isSignedOut(err)) { signedOut(); return }
        if (mounted.current) setConnectionError(err instanceof Error ? err.message : 'Cannot reach the backend.')
      }
      finally { if (mounted.current) setLoading(false) }
    }
    void poll()
    const timer = window.setInterval(() => void poll(), 2500)
    return () => { mounted.current = false; ++revision.current; clearInterval(timer) }
  }, [refresh, signedOut])

  // Serialize actions so a rapid double toggle or settings change uses the latest persisted state.
  const mutate = useCallback((path: string, method = 'POST', body?: unknown | (() => unknown)) => {
    let success = false
    const task = queue.current.then(async () => {
      try {
        const payload = typeof body === 'function' ? body() : body
        await request(path, { method, ...(payload === undefined ? {} : { body: payload instanceof FormData ? payload : JSON.stringify(payload) }) })
        await refresh()
        success = true
        if (mounted.current) setError('')
      } catch (err) {
        if (isSignedOut(err)) { signedOut(); return }
        if (mounted.current) setError(err instanceof Error ? err.message : 'The request failed.')
      }
    })
    queue.current = task
    return task.then(() => success)
  }, [refresh, signedOut])

  const store = useMemo<Store>(() => ({
    state, loading, error: error || connectionError, clearError: () => { setError(''); setConnectionError('') },
    createJob: input => mutate('/api/jobs', 'POST', input),
    createRequest: input => mutate('/api/requests', 'POST', input),
    refresh: () => refresh().catch(() => {}),
    uploadVideo: (file, input) => {
      const body = new FormData()
      for (const [key, value] of Object.entries(input)) if (value !== undefined) body.append(key, String(value))
      body.append('video', file)
      return mutate('/api/videos/upload', 'POST', body)
    },
    toggleLike: id => mutate(`/api/videos/${id}/like`),
    toggleSave: (id, quizId) => mutate(`/api/videos/${id}/save`, 'POST', quizId ? { quizId } : undefined),
    setHiddenFeeds: hidden => mutate('/api/settings', 'PUT', { hiddenFeeds: hidden }),
    setShowSource: on => mutate('/api/settings', 'PUT', { showSource: on }),
    setMajor: major => mutate('/api/settings', 'PUT', { major }),
    setUniversity: university => mutate('/api/settings', 'PUT', { university }),
    addToCourse: (videoId, courseCode) => mutate(`/api/videos/${encodeURIComponent(videoId)}/courses`, 'POST', { courseCode }),
    // Onboarding asks for the university, so finishing it settles that too, even if UBC was left as it was.
    finishOnboarding: (courses, major) => mutate('/api/settings', 'PUT', { myCourses: courses, major, university: current.current.university, onboarded: true }),
    removeDislike: id => mutate(`/api/videos/${id}/dislike`),
    toggleCourse: code => mutate('/api/settings', 'PUT', () => ({ myCourses: current.current.myCourses.includes(code)
      ? current.current.myCourses.filter(c => c !== code) : [...current.current.myCourses, code] })),
    addCourse: (code, title) => mutate('/api/courses', 'POST', { code, title }),
    setVoice: voice => mutate('/api/settings', 'PUT', { voice }),
    dismissJob: id => mutate(`/api/jobs/${id}`, 'DELETE'),
    publish: id => mutate(`/api/videos/${id}/publish`),
    deleteVideo: id => mutate(`/api/videos/${id}`, 'DELETE'),
  }), [state, loading, error, connectionError, mutate])

  return <Ctx.Provider value={store}>{children}</Ctx.Provider>
}

export function useStore(): Store {
  const store = useContext(Ctx)
  if (!store) throw new Error('useStore must be used inside StoreProvider')
  return store
}
