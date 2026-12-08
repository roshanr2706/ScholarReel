import { useEffect, useState } from 'react'

/**
 * Reels play with sound by default, and the choice carries from reel to reel (and across visits).
 *
 * Browsers only allow sound after someone has interacted with the page. When a reel can't start with sound it plays
 * muted and says "Tap for sound"; the first tap or key press anywhere then turns sound on for every reel after it.
 */
const KEY = 'scholarreel-sound'
let wanted = (() => { try { return localStorage.getItem(KEY) !== 'off' } catch { return true } })()
let blocked = false
let unlockedAt = 0
const listeners = new Set<() => void>()
const tell = () => listeners.forEach(listener => listener())

export function setSoundWanted(on: boolean) {
  wanted = on
  blocked = false
  try { localStorage.setItem(KEY, on ? 'on' : 'off') } catch { /* private mode: still works for this visit */ }
  tell()
}

/** Called when the browser refused to start a reel with sound. */
export function soundBlocked() {
  if (blocked) return
  blocked = true
  tell()
}

if (typeof window !== 'undefined') {
  const unlock = () => { if (blocked) { blocked = false; unlockedAt = performance.now(); tell() } }
  for (const type of ['pointerdown', 'keydown', 'touchend'] as const) window.addEventListener(type, unlock, { capture: true })
}

/** True just after a tap turned sound on: that tap shouldn't also pause the reel or flip the mute button. */
export const justUnlocked = () => performance.now() - unlockedAt < 700

/** muted: what the video element should be. waiting: sound is wanted but the browser is holding it until a tap. */
export function useSound() {
  const [, rerender] = useState(0)
  useEffect(() => {
    const listener = () => rerender(n => n + 1)
    listeners.add(listener)
    return () => { listeners.delete(listener) }
  }, [])
  return { muted: !wanted || blocked, waiting: wanted && blocked, wanted, setWanted: setSoundWanted }
}
