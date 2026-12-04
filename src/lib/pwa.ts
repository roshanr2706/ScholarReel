import { useEffect, useState } from 'react'

interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

let deferred: InstallPromptEvent | null = null
const listeners = new Set<() => void>()
const notify = () => listeners.forEach(fn => fn())

if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault()
    deferred = e as InstallPromptEvent
    notify()
  })
  window.addEventListener('appinstalled', () => { deferred = null; notify() })
}

const isEditable = (t: EventTarget | null) =>
  t instanceof Element && t.closest('input, textarea, [contenteditable]:not([contenteditable="false"]), .select-text') !== null

/**
 * Block the gestures that give a web page away: pinch zoom (iOS Safari ignores user-scalable=no;
 * double-tap zoom is handled by touch-action in index.css), ctrl+wheel / ctrl+plus zoom in the desktop app window, the long-press and
 * right-click menu outside text fields, and dragging images or links out of the window.
 */
export function lockNativeFeel() {
  if (typeof window === 'undefined') return
  const block = (e: Event) => e.preventDefault()
  const opts = { passive: false } as const

  // iOS pinch
  for (const type of ['gesturestart', 'gesturechange', 'gestureend']) document.addEventListener(type, block, opts)
  // Any other multi-finger touch zoom
  document.addEventListener('touchmove', (e) => { if (e.touches.length > 1) e.preventDefault() }, opts)
  // Trackpad pinch / ctrl+wheel and keyboard zoom
  window.addEventListener('wheel', (e) => { if (e.ctrlKey) e.preventDefault() }, opts)
  window.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && ['+', '=', '-', '_', '0'].includes(e.key)) e.preventDefault()
  })
  document.addEventListener('contextmenu', (e) => { if (!isEditable(e.target)) e.preventDefault() })
  document.addEventListener('dragstart', (e) => { if (!isEditable(e.target)) e.preventDefault() })
}

export const isStandalone = () =>
  typeof window !== 'undefined' &&
  (window.matchMedia('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true)

const isIos = () => typeof navigator !== 'undefined' &&
  (/iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1))

/** A phone or tablet (iPadOS reports itself as a Mac, so it is caught by touch points). */
export const isPhone = () => typeof navigator !== 'undefined' && (isIos() || /android|mobile/i.test(navigator.userAgent))

/** What install option this browser offers: a real prompt, iOS share-sheet steps, or none. */
export function useInstall() {
  const [, force] = useState(0)
  useEffect(() => {
    const fn = () => force(n => n + 1)
    listeners.add(fn)
    return () => { listeners.delete(fn) }
  }, [])
  const installed = isStandalone()
  return {
    installed,
    canPrompt: !installed && deferred !== null,
    iosSteps: !installed && deferred === null && isIos(),
    install: async () => {
      if (!deferred) return false
      await deferred.prompt()
      const { outcome } = await deferred.userChoice
      deferred = null
      notify()
      return outcome === 'accepted'
    },
  }
}

export function useOnline() {
  const [online, setOnline] = useState(() => typeof navigator === 'undefined' || navigator.onLine)
  useEffect(() => {
    const up = () => setOnline(true)
    const down = () => setOnline(false)
    window.addEventListener('online', up)
    window.addEventListener('offline', down)
    return () => { window.removeEventListener('online', up); window.removeEventListener('offline', down) }
  }, [])
  return online
}
