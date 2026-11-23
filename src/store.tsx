import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { Course, Job, JobInput, JobState, UploadInput, Video, Voice } from './types'
import { request } from './lib/api'

interface State {
  videos: Video[]
  jobs: Job[]
  courses: Course[]
  myCourses: string[]
  liked: string[]
  saved: string[]
  voice: Voice
  generationEnabled: boolean
  generationReason?: string
}

interface Store {
  state: State
  loading: boolean
  error: string
  clearError: () => void
  toggleLike: (id: string) => Promise<boolean>
  toggleSave: (id: string) => Promise<boolean>
  toggleCourse: (code: string) => Promise<boolean>
  addCourse: (code: string, title?: string) => Promise<boolean>
  setVoice: (v: Voice) => Promise<boolean>
  createJob: (input: JobInput) => Promise<boolean>
  dismissJob: (id: string) => Promise<boolean>
  publish: (id: string) => Promise<boolean>
  deleteVideo: (id: string) => Promise<boolean>
  regenerate: (id: string) => Promise<boolean>
  uploadVideo: (file: File, input: UploadInput) => Promise<boolean>
}

export const JOB_STAGES: JobState[] = ['queued', 'scripting', 'voicing', 'rendering', 'muxing', 'draft']
const initial: State = { videos: [], jobs: [], courses: [], myCourses: [], liked: [], saved: [], voice: 'af_heart', generationEnabled: false }
const Ctx = createContext<Store | null>(null)

export function StoreProvider({ children }: { children: ReactNode }) {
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
      catch (err) { if (mounted.current) setConnectionError(err instanceof Error ? err.message : 'Cannot reach the backend.') }
      finally { if (mounted.current) setLoading(false) }
    }
    void poll()
    const timer = window.setInterval(() => void poll(), 2500)
    return () => { mounted.current = false; ++revision.current; clearInterval(timer) }
  }, [refresh])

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
        if (mounted.current) setError(err instanceof Error ? err.message : 'The request failed.')
      }
    })
    queue.current = task
    return task.then(() => success)
  }, [refresh])

  const store = useMemo<Store>(() => ({
    state, loading, error: error || connectionError, clearError: () => { setError(''); setConnectionError('') },
    createJob: input => mutate('/api/jobs', 'POST', input),
    uploadVideo: (file, input) => {
      const body = new FormData()
      for (const [key, value] of Object.entries(input)) if (value !== undefined) body.append(key, String(value))
      body.append('video', file)
      return mutate('/api/videos/upload', 'POST', body)
    },
    toggleLike: id => mutate(`/api/videos/${id}/like`),
    toggleSave: id => mutate(`/api/videos/${id}/save`),
    toggleCourse: code => mutate('/api/settings', 'PUT', () => ({ myCourses: current.current.myCourses.includes(code)
      ? current.current.myCourses.filter(c => c !== code) : [...current.current.myCourses, code] })),
    addCourse: (code, title) => mutate('/api/courses', 'POST', { code, title }),
    setVoice: voice => mutate('/api/settings', 'PUT', { voice }),
    dismissJob: id => mutate(`/api/jobs/${id}`, 'DELETE'),
    publish: id => mutate(`/api/videos/${id}/publish`),
    deleteVideo: id => mutate(`/api/videos/${id}`, 'DELETE'),
    regenerate: id => mutate(`/api/videos/${id}/regenerate`, 'POST', {}),
  }), [state, loading, error, connectionError, mutate])

  return <Ctx.Provider value={store}>{children}</Ctx.Provider>
}

export function useStore(): Store {
  const store = useContext(Ctx)
  if (!store) throw new Error('useStore must be used inside StoreProvider')
  return store
}
