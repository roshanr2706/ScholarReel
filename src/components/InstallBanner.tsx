import { useState } from 'react'
import { Download, Share, X } from 'lucide-react'
import { isPhone, useInstall } from '../lib/pwa'
import { Buddy, btn } from './ui'

const KEY = 'scholarreel:install-dismissed'
const SNOOZE_MS = 7 * 24 * 60 * 60 * 1000

const snoozed = () => {
  try { return Date.now() - Number(localStorage.getItem(KEY) || 0) < SNOOZE_MS } catch { return false }
}

/** On a phone, in the browser: ask once a week to add ScholarReel to the home screen. */
export function InstallBanner() {
  const { installed, canPrompt, iosSteps, install } = useInstall()
  const [hidden, setHidden] = useState(snoozed)
  if (installed || hidden || !isPhone()) return null

  const dismiss = () => {
    try { localStorage.setItem(KEY, String(Date.now())) } catch { /* private mode: just hide for now */ }
    setHidden(true)
  }

  return (
    <div role="dialog" aria-label="Install ScholarReel"
      className="sheet-up absolute inset-x-3 bottom-[calc(max(0.75rem,env(safe-area-inset-bottom))+5rem)] z-40 mx-auto flex max-w-md items-start gap-3 rounded-3xl bg-paper p-4 shadow-soft ring-1 ring-line">
      <Buddy size={44} className="shrink-0" />
      <div className="min-w-0 flex-1">
        <p className="font-display text-[17px] font-semibold leading-tight text-ink">Get the ScholarReel app</p>
        {canPrompt ? (
          <>
            <p className="mt-0.5 text-sm text-soft">Full screen, on your home screen, no app store.</p>
            <button onClick={() => void install().then(ok => { if (!ok) dismiss() })} className={`${btn('primary', 'sm')} mt-2.5`}>
              <Download className="h-4 w-4" /> Install
            </button>
          </>
        ) : iosSteps ? (
          <p className="mt-0.5 text-sm text-soft">
            Tap <Share className="inline h-4 w-4 align-[-2px] text-[#2b7fc2]" /> <b>Share</b> below, then <b>Add to Home Screen</b>.
          </p>
        ) : (
          <p className="mt-0.5 text-sm text-soft">Open your browser’s menu and choose <b>Install app</b> or <b>Add to Home screen</b>.</p>
        )}
      </div>
      <button onClick={dismiss} aria-label="Not now" className="-m-1 p-1 text-faint hover:text-ink"><X className="h-5 w-5" /></button>
    </div>
  )
}
