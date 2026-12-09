import { createContext, useCallback, useContext, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { LogIn } from 'lucide-react'
import type { PublicUser } from '../types'
import { request } from '../lib/api'
import { Buddy, Card, btn, field, label } from './ui'
import { StepLabel } from './Onboarding'

interface Auth { user: PublicUser; signOut: () => Promise<void>; signedOut: () => void }
const AuthCtx = createContext<Auth | null>(null)

export function useAuth(): Auth {
  const auth = useContext(AuthCtx)
  if (!auth) throw new Error('useAuth must be used inside AuthGate')
  return auth
}

const linkToken = () => /^\/link\/([A-Za-z0-9_-]+)\/?$/.exec(window.location.pathname)?.[1]

/** Shows sign-in or an invite/reset page until there is a session, then renders the app. */
export function AuthGate({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<PublicUser | null>(null)
  const [checking, setChecking] = useState(true)
  const [token, setToken] = useState(linkToken)

  useEffect(() => {
    if (token) { setChecking(false); return }
    request<{ user: PublicUser }>('/api/auth/me')
      .then(r => setUser(r.user))
      .catch(() => setUser(null))
      .finally(() => setChecking(false))
  }, [token])

  const signedIn = useCallback((next: PublicUser) => {
    if (token) { window.history.replaceState(null, '', '/'); setToken(undefined) }
    setUser(next)
  }, [token])
  const signedOut = useCallback(() => setUser(null), [])
  const signOut = useCallback(async () => {
    await request('/api/auth/logout', { method: 'POST' }).catch(() => {})
    setUser(null)
  }, [])

  if (token) return <Shell><LinkPage token={token} onDone={signedIn} /></Shell>
  if (checking) return <Shell><p className="text-center text-soft">Loading…</p></Shell>
  if (!user) return <Shell><SignIn onDone={signedIn} /></Shell>
  return <AuthCtx.Provider value={{ user, signOut, signedOut }}>{children}</AuthCtx.Provider>
}

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="paper flex min-h-dvh items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">{children}</div>
    </div>
  )
}

function useSubmit<T>(action: () => Promise<T>, onDone: (value: T) => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true); setError('')
    try { onDone(await action()) }
    catch (err) { setError(err instanceof Error ? err.message : 'Something went wrong.') }
    finally { setBusy(false) }
  }
  return { busy, error, submit }
}

function ErrorText({ children }: { children: string }) {
  return children ? <p role="alert" className="mt-3 rounded-2xl bg-rose-soft px-3 py-2 text-sm font-semibold text-rose">{children}</p> : null
}

function Header({ title, subtitle, mood = 'happy', step }: { title: string; subtitle: string; mood?: 'happy' | 'sleepy' | 'wow'; step?: number }) {
  return (
    <div className="mb-5 flex flex-col items-center text-center">
      <Buddy size={84} mood={mood} className="bob" />
      {step && <div className="mt-3"><StepLabel step={step} /></div>}
      <h1 className={`${step ? '' : 'mt-3'} font-display text-[28px] font-semibold text-ink`}>{title}</h1>
      <p className="mt-1 text-[15px] text-soft">{subtitle}</p>
    </div>
  )
}

function SignIn({ onDone }: { onDone: (user: PublicUser) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const { busy, error, submit } = useSubmit(
    () => request<{ user: PublicUser }>('/api/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }).then(r => r.user),
    onDone)
  return (
    <>
      <Header title="Welcome back" subtitle="Sign in to ScholarReel" />
      <Card className="p-5">
        <form onSubmit={submit}>
          <label className={label} htmlFor="username">Username</label>
          <input id="username" className={field} autoComplete="username" autoCapitalize="none" value={username}
            onChange={e => setUsername(e.target.value)} required />
          <label className={`${label} mt-4`} htmlFor="password">Password</label>
          <input id="password" type="password" className={field} autoComplete="current-password" value={password}
            onChange={e => setPassword(e.target.value)} required />
          <ErrorText>{error}</ErrorText>
          <button type="submit" disabled={busy} className={`${btn('primary', 'lg')} mt-5 w-full`}>
            <LogIn className="h-5 w-5" /> {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </Card>
      <p className="mt-4 text-center text-sm text-soft">No account? Ask the admin for an invite link.</p>
    </>
  )
}

type Link = { kind: 'invite' } | { kind: 'reset'; username: string }

function LinkPage({ token, onDone }: { token: string; onDone: (user: PublicUser) => void }) {
  const [link, setLink] = useState<Link | null | 'dead'>(null)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  useEffect(() => { request<Link>(`/api/auth/links/${token}`).then(setLink).catch(() => setLink('dead')) }, [token])
  const { busy, error, submit } = useSubmit(
    () => request<{ user: PublicUser }>(`/api/auth/links/${token}`, { method: 'POST',
      body: JSON.stringify(link && link !== 'dead' && link.kind === 'invite' ? { username, password } : { password }) }).then(r => r.user),
    onDone)

  if (link === null) return <p className="text-center text-soft">Checking your link…</p>
  if (link === 'dead') return (
    <>
      <Header mood="sleepy" title="This link has expired" subtitle="It may already have been used. Ask the admin for a new one." />
      <a href="/" className={`${btn('ghost', 'lg')} w-full`}>Go to sign in</a>
    </>
  )
  const invite = link.kind === 'invite'
  return (
    <>
      <Header step={invite ? 1 : undefined} mood="wow" title={invite ? "You're invited!" : 'Set a new password'}
        subtitle={invite ? 'Pick a username and password. Next: your university and courses.' : `For ${link.username}`} />
      <Card className="p-5">
        <form onSubmit={submit}>
          {invite && (
            <>
              <label className={label} htmlFor="new-username">Username</label>
              <input id="new-username" className={field} autoComplete="username" autoCapitalize="none" value={username}
                onChange={e => setUsername(e.target.value)} required minLength={3} maxLength={24} pattern="[A-Za-z0-9_.\-]+" />
              <p className="mt-1 text-xs text-soft">3–24 letters, digits, dots, dashes or underscores.</p>
            </>
          )}
          <label className={`${label} ${invite ? 'mt-4' : ''}`} htmlFor="new-password">Password</label>
          <input id="new-password" type="password" className={field} autoComplete="new-password" value={password}
            onChange={e => setPassword(e.target.value)} required minLength={10} maxLength={200} />
          <p className="mt-1 text-xs text-soft">At least 10 characters.</p>
          <ErrorText>{error}</ErrorText>
          <button type="submit" disabled={busy} className={`${btn('primary', 'lg')} mt-5 w-full`}>
            {busy ? 'Saving…' : invite ? 'Join' : 'Save password'}
          </button>
        </form>
      </Card>
    </>
  )
}
