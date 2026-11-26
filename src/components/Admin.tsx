import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Check, Copy, KeyRound, RotateCcw, UserPlus, X } from 'lucide-react'
import { request } from '../lib/api'
import { Card, EmptyState, PageTitle, Segmented, btn, field } from './ui'

interface Person { id: string; username: string; isAdmin: boolean; canGenerate: boolean; disabled: boolean; createdAt: number; lastActiveAt: number | null; reelCount: number }
interface PendingRequest { id: string; title: string; username: string; courseCode: string; notesPreview: string; createdAt: number }
interface RemovedReel { id: string; title: string; authorName: string; courseCode: string; removedAt: number }
type Section = 'people' | 'requests' | 'removed'

const day = (ms: number | null) => (ms ? new Date(ms).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : 'never')

/** Admin-only tools: people, reel requests and removed reels. */
export function Admin({ onBack }: { onBack: () => void }) {
  const [section, setSection] = useState<Section>('people')
  const [error, setError] = useState('')
  const run = useCallback(async (action: () => Promise<unknown>) => {
    setError('')
    try { await action(); return true } catch (err) { setError(err instanceof Error ? err.message : 'That did not work.'); return false }
  }, [])
  return (
    <div className="paper h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl px-4 pb-32 pt-5">
        <button type="button" onClick={onBack} className={`${btn('ghost', 'sm')} mb-3`}><ArrowLeft className="h-4 w-4" /> Back to shelf</button>
        <PageTitle title="Admin" subtitle="People, reel requests and removed reels." />
        <div className="mt-4">
          <Segmented label="Admin sections" value={section} onChange={setSection} options={[
            { id: 'people', label: 'People' }, { id: 'requests', label: 'Requests' }, { id: 'removed', label: 'Removed' },
          ]} />
        </div>
        {error && <p role="alert" className="mt-3 rounded-2xl bg-rose-soft px-4 py-3 text-sm font-semibold text-rose">{error}</p>}
        <div className="mt-4">
          {section === 'people' && <People run={run} />}
          {section === 'requests' && <Requests run={run} />}
          {section === 'removed' && <Removed run={run} />}
        </div>
      </div>
    </div>
  )
}

type Run = (action: () => Promise<unknown>) => Promise<boolean>

function useList<T>(path: string) {
  const [items, setItems] = useState<T[] | null>(null)
  const reload = useCallback(() => request<T[]>(path).then(setItems).catch(() => setItems([])), [path])
  useEffect(() => { void reload() }, [reload])
  return { items, reload }
}

function CopyLink({ url, note }: { url: string; note: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="mt-3 rounded-2xl bg-lilac-soft p-3">
      <p className="text-sm font-semibold text-ink">{note}</p>
      <div className="mt-2 flex gap-2">
        <input readOnly value={url} className={`${field} text-xs`} onFocus={e => e.target.select()} aria-label="Link" />
        <button type="button" className={btn('primary', 'sm')} onClick={() => void navigator.clipboard?.writeText(url).then(() => setCopied(true))}>
          {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />} {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </div>
  )
}

function Switch({ on, label, onChange, disabled }: { on: boolean; label: string; onChange: (next: boolean) => void; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={on} disabled={disabled} onClick={() => onChange(!on)}
      className="inline-flex items-center gap-2 text-sm font-bold text-ink disabled:opacity-40">
      <span className={`relative h-6 w-11 rounded-full transition ${on ? 'bg-lilac' : 'bg-line'}`}>
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition ${on ? 'left-[22px]' : 'left-0.5'}`} />
      </span>
      {label}
    </button>
  )
}

function People({ run }: { run: Run }) {
  const { items, reload } = useList<Person>('/api/admin/users')
  const [invite, setInvite] = useState('')
  const [reset, setReset] = useState<{ id: string; url: string } | null>(null)
  const patch = (id: string, body: object) => run(() => request(`/api/admin/users/${id}`, { method: 'PATCH', body: JSON.stringify(body) })).then(() => reload())
  return (
    <div className="space-y-3">
      <Card>
        <button type="button" className={btn('primary', 'md')}
          onClick={() => void run(async () => setInvite((await request<{ url: string }>('/api/admin/invites', { method: 'POST' })).url))}>
          <UserPlus className="h-4 w-4" /> Invite someone
        </button>
        {invite && <CopyLink url={invite} note="Send this link to one person. It works once and expires in 7 days." />}
      </Card>
      {items?.map(person => (
        <Card key={person.id}>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="font-display text-lg font-semibold text-ink">
              {person.username}
              {person.isAdmin && <span className="ml-2 rounded-full bg-butter-soft px-2 py-0.5 align-middle text-xs font-bold text-[#8a5d05]">Admin</span>}
              {person.disabled && <span className="ml-2 rounded-full bg-rose-soft px-2 py-0.5 align-middle text-xs font-bold text-rose">Disabled</span>}
            </p>
            <p className="text-xs text-soft">Joined {day(person.createdAt)} · active {day(person.lastActiveAt)} · {person.reelCount} reel{person.reelCount === 1 ? '' : 's'}</p>
          </div>
          {!person.isAdmin && (
            <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-3">
              <Switch on={person.canGenerate} label="Can generate" onChange={next => void patch(person.id, { canGenerate: next })} />
              <Switch on={person.disabled} label="Disabled" onChange={next => void patch(person.id, { disabled: next })} />
              <button type="button" className={`${btn('ghost', 'sm')} ml-auto`} onClick={() => void run(async () =>
                setReset({ id: person.id, url: (await request<{ url: string }>(`/api/admin/users/${person.id}/reset-link`, { method: 'POST' })).url }))}>
                <KeyRound className="h-4 w-4" /> Reset link
              </button>
            </div>
          )}
          {reset?.id === person.id && <CopyLink url={reset.url} note={`Send this to ${person.username}. It lets them set a new password once, within 24 hours.`} />}
        </Card>
      ))}
    </div>
  )
}

function Requests({ run }: { run: Run }) {
  const { items, reload } = useList<PendingRequest>('/api/admin/requests?state=pending')
  const [reasons, setReasons] = useState<Record<string, string>>({})
  if (items && !items.length) return <EmptyState title="No requests waiting" mood="sleepy">New reel requests show up here.</EmptyState>
  const act = (id: string, verb: 'approve' | 'decline') => run(() => request(`/api/admin/requests/${id}/${verb}`, { method: 'POST',
    body: JSON.stringify(verb === 'decline' ? { reason: reasons[id] ?? '' } : {}) })).then(() => reload())
  return (
    <div className="space-y-3">
      {items?.map(r => (
        <Card key={r.id}>
          <p className="font-display text-lg font-semibold text-ink">{r.title}</p>
          <p className="text-xs text-soft">{r.username} · {r.courseCode} · {day(r.createdAt)}</p>
          <p className="mt-2 line-clamp-4 whitespace-pre-line text-sm text-soft">{r.notesPreview}</p>
          <input className={`${field} mt-3 text-sm`} placeholder="Reason if declining (they'll see it)" maxLength={200}
            value={reasons[r.id] ?? ''} onChange={e => setReasons({ ...reasons, [r.id]: e.target.value })} aria-label="Reason for declining" />
          <div className="mt-3 flex gap-2">
            <button type="button" className={btn('primary', 'sm')} onClick={() => void act(r.id, 'approve')}><Check className="h-4 w-4" /> Approve</button>
            <button type="button" className={btn('ghost', 'sm')} onClick={() => void act(r.id, 'decline')}><X className="h-4 w-4" /> Decline</button>
          </div>
        </Card>
      ))}
    </div>
  )
}

function Removed({ run }: { run: Run }) {
  const { items, reload } = useList<RemovedReel>('/api/admin/removed')
  if (items && !items.length) return <EmptyState title="Nothing removed" mood="happy">Reels people remove land here, and you can bring them back.</EmptyState>
  return (
    <div className="space-y-3">
      {items?.map(v => (
        <Card key={v.id}>
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="truncate font-display text-lg font-semibold text-ink">{v.title}</p>
              <p className="text-xs text-soft">{v.authorName} · {v.courseCode} · removed {day(v.removedAt)}</p>
            </div>
            <button type="button" className={btn('ghost', 'sm')}
              onClick={() => void run(() => request(`/api/admin/videos/${v.id}/restore`, { method: 'POST' })).then(() => reload())}>
              <RotateCcw className="h-4 w-4" /> Restore
            </button>
          </div>
        </Card>
      ))}
    </div>
  )
}
