import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Check, Copy, KeyRound, RotateCcw, Save, UserPlus, Volume2, X } from 'lucide-react'
import type { ReportView } from '../types'
import { request } from '../lib/api'
import { Card, EmptyState, PageTitle, Segmented, btn, field } from './ui'

interface Person { id: string; username: string; isAdmin: boolean; canGenerate: boolean; disabled: boolean; createdAt: number; lastActiveAt: number | null; reelCount: number }
interface PendingRequest { id: string; kind?: 'new' | 'regenerate'; title: string; username: string; courseCode: string; notesPreview: string; createdAt: number }
interface RemovedReel { id: string; title: string; authorName: string; courseCode: string; removedAt: number }
interface SoundReport extends ReportView { videoId: string; videoTitle: string }
type Section = 'people' | 'requests' | 'sounds' | 'removed' | 'settings'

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
        <PageTitle title="Admin" subtitle="People, reel requests, sounds and settings." />
        <div className="mt-4">
          <Segmented label="Admin sections" value={section} onChange={setSection} options={[
            { id: 'people', label: 'People' }, { id: 'requests', label: 'Requests' }, { id: 'sounds', label: 'Sounds' },
            { id: 'removed', label: 'Removed' }, { id: 'settings', label: 'Settings' },
          ]} />
        </div>
        {error && <p role="alert" className="mt-3 rounded-2xl bg-rose-soft px-4 py-3 text-sm font-semibold text-rose">{error}</p>}
        <div className="mt-4">
          {section === 'people' && <People run={run} />}
          {section === 'requests' && <Requests run={run} />}
          {section === 'sounds' && <Sounds run={run} />}
          {section === 'removed' && <Removed run={run} />}
          {section === 'settings' && <Settings run={run} />}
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
          <p className="font-display text-lg font-semibold text-ink">
            {r.title}
            {r.kind === 'regenerate' && <span className="ml-2 rounded-full bg-mint-soft px-2 py-0.5 align-middle text-xs font-bold text-[#25936a]">New version</span>}
          </p>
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

/** Open "Mispronounced" reports. One fix (word → how to say it) closes every ticked report and applies to future reels. */
function Sounds({ run }: { run: Run }) {
  const { items, reload } = useList<SoundReport>('/api/admin/pronunciations')
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [term, setTerm] = useState('')
  const [say, setSay] = useState('')
  const [saved, setSaved] = useState('')
  const toggle = (id: string) => { const next = new Set(picked); if (next.has(id)) next.delete(id); else next.add(id); setPicked(next) }
  const save = () => run(() => request('/api/admin/pronunciations', { method: 'POST', body: JSON.stringify({ term, say, reportIds: [...picked] }) }))
    .then(ok => { if (!ok) return; setSaved(`Saved. New reels say “${term.trim()}” like “${say.trim()}”.`); setTerm(''); setSay(''); setPicked(new Set()); void reload() })
  const dismiss = (id: string) => run(() => request(`/api/admin/reports/${id}/close`, { method: 'POST', body: '{}' })).then(() => reload())
  return (
    <div className="space-y-3">
      <Card>
        <p className="text-sm text-soft">Tick the reports a fix answers, then say how the word should sound. It applies to reels made from now on.</p>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          <input className={`${field} text-sm`} placeholder="Word" aria-label="Word" maxLength={60} value={term} onChange={e => setTerm(e.target.value)} />
          <input className={`${field} text-sm`} placeholder="Say it like" aria-label="Say it like" maxLength={80} value={say} onChange={e => setSay(e.target.value)} />
        </div>
        <button type="button" className={`${btn('primary', 'sm')} mt-3`} disabled={!term.trim() || !say.trim()} onClick={() => void save()}>
          <Save className="h-4 w-4" /> Save fix{picked.size ? ` · closes ${picked.size}` : ''}
        </button>
        {saved && <p role="status" className="mt-2 text-sm font-semibold text-[#25936a]">{saved}</p>}
      </Card>
      {items && !items.length && <EmptyState title="Every word sounds right" mood="happy">Mispronounced reports show up here.</EmptyState>}
      {items?.map(r => (
        <Card key={r.id}>
          <div className="flex items-start gap-3">
            <button type="button" role="checkbox" aria-checked={picked.has(r.id)} aria-label={`Select report on ${r.videoTitle}`} onClick={() => toggle(r.id)}
              className={`mt-1 grid h-5 w-5 shrink-0 place-items-center rounded-md ${picked.has(r.id) ? 'bg-lilac text-white' : 'ring-2 ring-line'}`}>
              {picked.has(r.id) && <Check className="h-3.5 w-3.5" strokeWidth={3} />}
            </button>
            <div className="min-w-0 flex-1">
              <p className="font-display text-base font-semibold text-ink"><Volume2 className="mr-1 inline h-4 w-4 text-sky" />{r.videoTitle}</p>
              <p className="text-xs text-soft">@{r.username}</p>
              {r.sentence && <p className="mt-1.5 border-l-4 border-line pl-2.5 text-sm italic text-soft">“{r.sentence}”</p>}
              {r.note && <p className="mt-1.5 text-sm text-ink">{r.note}</p>}
            </div>
            <button type="button" className={btn('ghost', 'sm')} onClick={() => void dismiss(r.id)}><X className="h-4 w-4" /> Dismiss</button>
          </div>
        </Card>
      ))}
    </div>
  )
}

function Settings({ run }: { run: Run }) {
  const [value, setValue] = useState('')
  const [saved, setSaved] = useState('')
  useEffect(() => { void request<{ feedbackThreshold: number }>('/api/admin/settings').then(s => setValue(String(s.feedbackThreshold))).catch(() => {}) }, [])
  const n = Number(value)
  const valid = value !== '' && Number.isInteger(n) && n >= 1 && n <= 50
  const save = () => run(async () => {
    const s = await request<{ feedbackThreshold: number }>('/api/admin/settings', { method: 'PUT', body: JSON.stringify({ feedbackThreshold: n }) })
    setValue(String(s.feedbackThreshold)); setSaved('Saved.')
  })
  return (
    <Card>
      <label htmlFor="threshold" className="font-display text-lg font-semibold text-ink">Reports needed to regenerate</label>
      <p className="mt-1 text-sm text-soft">How many different people must report problems on a reel before its author can make a new version. From 1 to 50.</p>
      <div className="mt-3 flex gap-2">
        <input id="threshold" type="number" min={1} max={50} inputMode="numeric" className={`${field} w-24 text-sm`} value={value}
          onChange={e => { setValue(e.target.value); setSaved('') }} />
        <button type="button" className={btn('primary', 'sm')} disabled={!valid} onClick={() => void save()}><Save className="h-4 w-4" /> Save</button>
      </div>
      {saved && <p role="status" className="mt-2 text-sm font-semibold text-[#25936a]">{saved}</p>}
    </Card>
  )
}
