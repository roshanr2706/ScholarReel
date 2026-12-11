import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Check, ChevronDown, Copy, Eraser, GitMerge, KeyRound, RotateCcw, Save, Trash2, UserPlus, Users, Volume2, X } from 'lucide-react'
import type { ReportView, Video } from '../types'
import { request } from '../lib/api'
import { Card, EmptyState, PageTitle, Segmented, btn, field } from './ui'
import { ReelCard, ReelGrid } from './ReelCard'

interface Person { id: string; username: string; isAdmin: boolean; canGenerate: boolean; dailyLimit: number | null; disabled: boolean; createdAt: number; lastActiveAt: number | null; reelCount: number }
interface PendingRequest { id: string; kind?: 'new' | 'regenerate'; title: string; username: string; courseCode: string; notesPreview: string; createdAt: number
  quizLabel?: string; topic?: string; wantCount?: number }
interface AdminQuiz { id: string; courseCode: string; term: string; name: string; date: string; createdBy: string; members: number; reels: number }
interface RemovedReel { id: string; title: string; authorName: string; courseCode: string; removedAt: number }
interface SoundReport extends ReportView { videoId: string; videoTitle: string }
type Section = 'people' | 'requests' | 'quizzes' | 'sounds' | 'removed' | 'settings'

const day = (ms: number | null) => (ms ? new Date(ms).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : 'never')

/** Admin-only tools: people, reel requests and removed reels. */
export function Admin({ onBack, onOpenVideo }: { onBack: () => void; onOpenVideo: (id: string) => void }) {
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
            { id: 'people', label: 'People' }, { id: 'requests', label: 'Requests' }, { id: 'quizzes', label: 'Quizzes' }, { id: 'sounds', label: 'Sounds' },
            { id: 'removed', label: 'Removed' }, { id: 'settings', label: 'Settings' },
          ]} />
        </div>
        {error && <p role="alert" className="mt-3 rounded-2xl bg-rose-soft px-4 py-3 text-sm font-semibold text-rose">{error}</p>}
        <div className="mt-4">
          {section === 'people' && <People run={run} onOpenVideo={onOpenVideo} />}
          {section === 'requests' && <Requests run={run} />}
          {section === 'quizzes' && <Quizzes run={run} />}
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

function People({ run, onOpenVideo }: { run: Run; onOpenVideo: (id: string) => void }) {
  const { items, reload } = useList<Person>('/api/admin/users')
  const [invite, setInvite] = useState('')
  const [reset, setReset] = useState<{ id: string; url: string } | null>(null)
  const [cleared, setCleared] = useState<{ id: string; removed: number } | null>(null)
  const [open, setOpen] = useState<string | null>(null)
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
            <button type="button" aria-expanded={open === person.id} onClick={() => setOpen(open === person.id ? null : person.id)}
              className="text-left font-display text-lg font-semibold text-ink hover:text-lilac-deep">
              <ChevronDown className={`mr-1 inline h-4 w-4 align-middle transition ${open === person.id ? '' : '-rotate-90'}`} />
              {person.username}
              {person.isAdmin && <span className="ml-2 rounded-full bg-butter-soft px-2 py-0.5 align-middle text-xs font-bold text-[#8a5d05]">Admin</span>}
              {person.disabled && <span className="ml-2 rounded-full bg-rose-soft px-2 py-0.5 align-middle text-xs font-bold text-rose">Disabled</span>}
            </button>
            <p className="text-xs text-soft">Joined {day(person.createdAt)} · active {day(person.lastActiveAt)} · {person.reelCount} reel{person.reelCount === 1 ? '' : 's'}</p>
          </div>
          {!person.isAdmin && (
            <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-3">
              <Switch on={person.canGenerate} label="Can generate" onChange={next => void patch(person.id, { canGenerate: next })} />
              {person.canGenerate && (
                <label className="inline-flex items-center gap-2 text-sm font-bold text-ink">
                  Reels a day
                  <select className="rounded-full bg-paper px-3 py-1 text-sm font-bold ring-2 ring-line" value={person.dailyLimit ?? ''}
                    onChange={e => void patch(person.id, { dailyLimit: e.target.value ? Number(e.target.value) : null })}>
                    <option value="">No limit</option>
                    {[1, 2, 3, 5, 10, 20].map(n => <option key={n} value={n}>{n}</option>)}
                  </select>
                </label>
              )}
              <Switch on={person.disabled} label="Disabled" onChange={next => void patch(person.id, { disabled: next })} />
              <button type="button" className={`${btn('ghost', 'sm')} ml-auto`} onClick={() => void run(async () =>
                setReset({ id: person.id, url: (await request<{ url: string }>(`/api/admin/users/${person.id}/reset-link`, { method: 'POST' })).url }))}>
                <KeyRound className="h-4 w-4" /> Reset link
              </button>
              <button type="button" className={btn('ghost', 'sm')} onClick={() => {
                if (window.confirm(`Remove every quiz tag ${person.username} added by hand?`)) void run(async () =>
                  setCleared({ id: person.id, removed: (await request<{ removed: number }>(`/api/admin/users/${person.id}/tags`, { method: 'DELETE' })).removed }))
              }}>
                <Eraser className="h-4 w-4" /> Clear tags
              </button>
            </div>
          )}
          {cleared?.id === person.id && <p role="status" className="mt-2 text-sm font-semibold text-[#25936a]">Cleared {cleared.removed} tag{cleared.removed === 1 ? '' : 's'}.</p>}
          {reset?.id === person.id && <CopyLink url={reset.url} note={`Send this to ${person.username}. It lets them set a new password once, within 24 hours.`} />}
          {open === person.id && <PersonReels userId={person.id} username={person.username} onOpenVideo={onOpenVideo} />}
        </Card>
      ))}
    </div>
  )
}

/** Every reel one person made, drafts, removed reels and older versions included. Tapping one plays it. */
function PersonReels({ userId, username, onOpenVideo }: { userId: string; username: string; onOpenVideo: (id: string) => void }) {
  const { items } = useList<Video>(`/api/admin/users/${userId}/videos`)
  if (!items) return <p className="mt-3 text-sm text-soft">Loading reels…</p>
  if (!items.length) return <p className="mt-3 text-sm text-soft">{username} hasn’t made any reels yet.</p>
  const tag = (v: Video) => v.removedAt ? ['Removed', 'bg-rose-soft text-rose'] : v.replacedBy ? ['Older version', 'bg-line text-soft'] : null
  return (
    <div className="mt-4">
      <ReelGrid>
        {items.map(v => {
          const t = tag(v)
          return <ReelCard key={v.id} video={v} onOpen={() => onOpenVideo(v.id)}
            footer={t && <span className={`self-start rounded-full px-2 py-0.5 text-xs font-bold ${t[1]}`}>{t[0]}</span>} />
        })}
      </ReelGrid>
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
          {r.quizLabel && (
            <p className="mt-1 flex flex-wrap items-center gap-2 text-sm font-bold text-lilac-deep">
              For {r.quizLabel}{r.topic ? ` · ${r.topic}` : ''}
              {(r.wantCount ?? 1) > 1 && <span className="inline-flex items-center gap-1 rounded-full bg-peach-soft px-2 py-0.5 text-xs text-[#d9634a]"><Users className="h-3.5 w-3.5" /> {r.wantCount} want this</span>}
            </p>
          )}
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

/** Quizzes people created: fix names and dates, merge duplicates, delete junk. */
function Quizzes({ run }: { run: Run }) {
  const { items, reload } = useList<AdminQuiz>('/api/admin/quizzes')
  const [edits, setEdits] = useState<Record<string, { name?: string; date?: string; into?: string }>>({})
  if (items && !items.length) return <EmptyState title="No quizzes yet" mood="sleepy">Quizzes appear when people start studying for them.</EmptyState>
  const edit = (id: string, change: { name?: string; date?: string; into?: string }) => setEdits({ ...edits, [id]: { ...edits[id], ...change } })
  const act = (action: () => Promise<unknown>) => run(action).then(ok => { if (ok) { setEdits({}); void reload() } })
  return (
    <div className="space-y-3">
      {items?.map(q => {
        const e = edits[q.id] ?? {}
        const others = items.filter(o => o.id !== q.id && o.courseCode === q.courseCode)
        return (
          <Card key={q.id}>
            <p className="font-display text-lg font-semibold text-ink">{q.courseCode} · {q.name}</p>
            <p className="text-xs text-soft">{q.term} · {q.date} · {q.members} studying · {q.reels} reel{q.reels === 1 ? '' : 's'} · made by {q.createdBy || 'unknown'}</p>
            <div className="mt-3 grid grid-cols-[1fr_auto] gap-2">
              <input className={`${field} text-sm`} aria-label="Quiz name" value={e.name ?? q.name} onChange={ev => edit(q.id, { name: ev.target.value })} />
              <input className={`${field} text-sm`} aria-label="Quiz date" type="date" value={e.date ?? q.date} onChange={ev => edit(q.id, { date: ev.target.value })} />
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" className={btn('primary', 'sm')} disabled={!e.name && !e.date} onClick={() => void act(() =>
                request(`/api/admin/quizzes/${q.id}`, { method: 'PATCH', body: JSON.stringify({ ...(e.name ? { name: e.name } : {}), ...(e.date ? { date: e.date } : {}) }) }))}>
                <Save className="h-4 w-4" /> Save
              </button>
              {others.length > 0 && <>
                <select className="rounded-full bg-paper px-3 text-sm font-bold ring-2 ring-line" aria-label="Merge into" value={e.into ?? ''} onChange={ev => edit(q.id, { into: ev.target.value })}>
                  <option value="">Merge into…</option>
                  {others.map(o => <option key={o.id} value={o.id}>{o.term} · {o.name} ({o.date})</option>)}
                </select>
                <button type="button" className={btn('soft', 'sm')} disabled={!e.into} onClick={() => void act(() =>
                  request(`/api/admin/quizzes/${q.id}/merge`, { method: 'POST', body: JSON.stringify({ into: e.into }) }))}>
                  <GitMerge className="h-4 w-4" /> Merge
                </button>
              </>}
              <button type="button" className={`${btn('danger', 'sm')} ml-auto`} onClick={() => { if (window.confirm(`Delete ${q.courseCode} · ${q.name}? Its tags and topics go too.`)) void act(() =>
                request(`/api/admin/quizzes/${q.id}`, { method: 'DELETE' })) }}>
                <Trash2 className="h-4 w-4" /> Delete
              </button>
            </div>
          </Card>
        )
      })}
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
