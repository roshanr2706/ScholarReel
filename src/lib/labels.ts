import { CircleHelp, Hash, Lightbulb, Puzzle, Wrench, type LucideIcon } from 'lucide-react'
import type { HookStyle, Job, JobState, Voice } from '../types'
import type { Tone } from '../components/ui'

export interface VoiceInfo { id: Voice; name: string; vibe: string; tone: Tone; sample: string }
export const VOICES: VoiceInfo[] = [
  { id: 'af_heart', name: 'Heart', vibe: 'Warm & cheerful', tone: 'peach', sample: '/voices/af_heart.mp3' },
  { id: 'am_adam', name: 'Adam', vibe: 'Calm & steady', tone: 'sky', sample: '/voices/am_adam.mp3' },
]
export const voiceInfo = (id: Voice) => VOICES.find(v => v.id === id) ?? VOICES[0]

export interface HookInfo { id: HookStyle; label: string; blurb: string; icon: LucideIcon; tone: Tone }
export const HOOK_INFO: HookInfo[] = [
  { id: 'question', label: 'A question', blurb: 'Opens by asking something curious', icon: CircleHelp, tone: 'lilac' },
  { id: 'puzzle', label: 'A puzzle', blurb: 'Starts with a little brain-teaser', icon: Puzzle, tone: 'mint' },
  { id: 'problem', label: 'A problem', blurb: 'Shows what goes wrong first', icon: Wrench, tone: 'peach' },
  { id: 'analogy', label: 'An analogy', blurb: 'Compares it to everyday life', icon: Lightbulb, tone: 'butter' },
  { id: 'surprising_number', label: 'A wild number', blurb: 'Leads with a surprising stat', icon: Hash, tone: 'sky' },
]
export const hookInfo = (id: HookStyle) => HOOK_INFO.find(h => h.id === id) ?? HOOK_INFO[0]

const GENERATION_STEPS: { state: JobState; label: string }[] = [
  { state: 'queued', label: 'Waiting in line' },
  { state: 'scripting', label: 'Writing the script' },
  { state: 'voicing', label: 'Recording the voice' },
  { state: 'rendering', label: 'Drawing the animation' },
  { state: 'muxing', label: 'Adding final touches' },
]
const UPLOAD_STEPS: { state: JobState; label: string }[] = [
  { state: 'queued', label: 'Waiting in line' },
  { state: 'rendering', label: 'Processing your video' },
  { state: 'muxing', label: 'Making a preview' },
]
export const jobSteps = (job: Job) => job.kind === 'upload' ? UPLOAD_STEPS : GENERATION_STEPS
