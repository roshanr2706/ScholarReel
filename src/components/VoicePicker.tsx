import { useEffect, useRef, useState } from 'react'
import { Check, Pause, Play } from 'lucide-react'
import type { Voice } from '../types'
import { VOICES } from '../lib/labels'
import { TONES } from './ui'

/**
 * Voice cards with a sample button, so people hear who will narrate before choosing.
 * Used wherever a voice is picked (new video and default voice).
 */
export function VoicePicker({ value, onChange, name }: { value: Voice; onChange: (v: Voice) => void; name: string }) {
  const audio = useRef<HTMLAudioElement | null>(null)
  const [playing, setPlaying] = useState<Voice | null>(null)

  useEffect(() => () => { audio.current?.pause() }, [])

  const toggleSample = (id: Voice, src: string) => {
    if (playing === id) {
      audio.current?.pause()
      setPlaying(null)
      return
    }
    audio.current?.pause()
    const el = new Audio(src)
    el.onended = () => setPlaying(p => (p === id ? null : p))
    el.onerror = () => setPlaying(null)
    audio.current = el
    setPlaying(id)
    void el.play().catch(() => setPlaying(null))
  }

  return (
    <div role="radiogroup" aria-label="Narrator voice" className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
      {VOICES.map(v => {
        const selected = value === v.id
        const t = TONES[v.tone]
        return (
          <div key={v.id}
            className={`relative flex items-center gap-3 rounded-2xl bg-paper p-3 ring-2 transition ${selected ? `${t.ring} shadow-soft` : 'ring-line'}`}>
            <button type="button" onClick={() => toggleSample(v.id, v.sample)}
              aria-label={playing === v.id ? `Stop ${v.name}'s sample` : `Hear ${v.name}'s voice`}
              className={`grid h-12 w-12 shrink-0 place-items-center rounded-2xl ${t.soft} ${t.text} transition active:scale-95`}>
              {playing === v.id ? <Pause className="h-5 w-5 fill-current" /> : <Play className="h-5 w-5 translate-x-0.5 fill-current" />}
            </button>
            <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2">
              <input type="radio" name={name} value={v.id} checked={selected} onChange={() => onChange(v.id)} className="sr-only" />
              <span className="min-w-0 flex-1">
                <span className="block font-display text-[17px] font-semibold text-ink">{v.name}</span>
                <span className="block text-[13px] text-soft">{playing === v.id ? '“This is who your video will be voiced by.”' : v.vibe}</span>
              </span>
              <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-full transition ${selected ? `${t.solid} text-white` : 'ring-2 ring-line'}`}>
                {selected && <Check className="h-3.5 w-3.5" strokeWidth={3} />}
              </span>
            </label>
          </div>
        )
      })}
    </div>
  )
}
