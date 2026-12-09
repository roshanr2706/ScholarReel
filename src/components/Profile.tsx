import { useState } from 'react'
import { Bookmark, BookOpen, Bug, Check, Download, GraduationCap, Inbox, LogOut, Mic, NotebookPen, School, Shield, Share, Sparkles, Trash2 } from 'lucide-react'
import { useStore } from '../store'
import { useAuth } from './AuthGate'
import { shelf } from '../lib/engine'
import { useCatalog, useSchoolCatalog } from '../lib/catalog'
import { isUbc } from '../lib/universities'
import { CoursePicker } from './CoursePicker'
import { MajorPicker } from './Onboarding'
import { UniversityPicker } from './UniversityPicker'
import { useInstall } from '../lib/pwa'
import { ReelCard, ReelGrid } from './ReelCard'
import { JobList } from './JobList'
import { VoicePicker } from './VoicePicker'
import { Buddy, Card, EmptyState, SectionTitle, Segmented, TONES, btn, courseTone } from './ui'

export type ProfileTab = 'drafts' | 'published' | 'saved' | 'courses'

export function Profile({ tab, setTab, onOpen, onCreate, onAdmin }: { tab: ProfileTab; setTab: (t: ProfileTab) => void; onOpen: (id: string) => void; onCreate: () => void; onAdmin: () => void }) {
  const { state, publish, deleteVideo, toggleCourse, addCourse, setVoice, setShowSource, setMajor, setUniversity } = useStore()
  const ubcCatalog = useCatalog()
  const catalog = useSchoolCatalog()
  const ubc = isUbc(state.university)
  // Courses belong to a university, so moving to another one starts the course list over.
  const changeUniversity = (u: string) => {
    if (u === state.university) return
    if (state.myCourses.length && !window.confirm(`Move to ${u}? Your courses here (${state.myCourses.join(', ')}) will be cleared.`)) return
    void setUniversity(u)
  }
  const { user, signOut } = useAuth()
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null)

  const { drafts, posted: published, saved } = shelf(state.videos, state.saved)
  const counts: Record<ProfileTab, number> = { drafts: drafts.length, published: published.length, saved: saved.length, courses: state.myCourses.length }
  const TABS: { id: ProfileTab; label: string }[] = [
    { id: 'drafts', label: `Drafts ${counts.drafts}` },
    { id: 'published', label: `Posted ${counts.published}` },
    { id: 'saved', label: `Saved ${counts.saved}` },
    { id: 'courses', label: 'Settings' },
  ]

  return (
    <div className="paper h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl px-4 pb-32 pt-5">
        <div className="flex items-center gap-3">
          <Buddy size={60} className="bob shrink-0" />
          <div className="min-w-0">
            <h1 className="font-display text-[28px] font-semibold leading-tight text-ink">My study shelf</h1>
            <p className="text-[15px] text-soft">Everything you’ve made and saved.</p>
          </div>
        </div>
        <div className="mt-3 flex items-center justify-between gap-3 rounded-2xl bg-paper px-4 py-2.5 ring-2 ring-line">
          <p className="min-w-0 truncate text-sm text-soft">Signed in as <span className="font-bold text-ink">{user.username}</span></p>
          <button type="button" onClick={() => void signOut()} className={`${btn('ghost', 'sm')} shrink-0`}>
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
        {user.isAdmin && (
          <button type="button" onClick={onAdmin} className={`${btn('soft', 'md')} mt-2 w-full`}>
            <Shield className="h-4 w-4" /> Admin tools
          </button>
        )}

        <div className="mt-4 grid grid-cols-3 gap-2.5">
          <Stat icon={Sparkles} tone="lilac" value={published.length} label="reels posted" />
          <Stat icon={Bookmark} tone="peach" value={saved.length} label="saved" />
          <Stat icon={BookOpen} tone="mint" value={state.myCourses.length} label="courses" />
        </div>

        <div className="sticky top-0 z-10 -mx-4 mt-4 px-4 py-2">
          <Segmented label="Library sections" value={tab} onChange={setTab} options={TABS} />
        </div>

        <div className="mt-3">
          {tab === 'drafts' && (
            <div className="space-y-4">
              <RequestList />
              <JobList />
              {drafts.length === 0 ? (
                <EmptyState title="No drafts right now" action={<button onClick={onCreate} className={btn('primary')}><Sparkles className="h-4 w-4" /> {state.user?.canGenerate ? 'Make a reel' : 'Request a reel'}</button>}>
                  New reels wait here so you can watch them before posting.
                </EmptyState>
              ) : (
                <>
                  <p className="text-sm font-semibold text-soft">Watch each draft, then post it to your feed or toss it.</p>
                  <ReelGrid>
                    {drafts.map((v) => (
                      <ReelCard key={v.id} video={v} onOpen={() => onOpen(v.id)} footer={
                        confirmDelete === v.id ? (
                          <div className="flex gap-1.5">
                            <button onClick={() => { setConfirmDelete(null); void deleteVideo(v.id) }} className={`${btn('dangerSolid', 'sm')} flex-1`}>Delete it</button>
                            <button onClick={() => setConfirmDelete(null)} className={`${btn('ghost', 'sm')} flex-1`}>Keep</button>
                          </div>
                        ) : (
                          <div className="flex gap-1.5">
                            <button onClick={() => void publish(v.id)} className={`${btn('primary', 'sm')} flex-1`}>Post</button>
                            <button onClick={() => setConfirmDelete(v.id)} className={btn('danger', 'sm')} aria-label={`Delete ${v.title}`}><Trash2 className="h-4 w-4" /></button>
                          </div>
                        )
                      } />
                    ))}
                  </ReelGrid>
                </>
              )}
            </div>
          )}

          {tab === 'published' && (published.length === 0 ? (
            <EmptyState mood="sleepy" title="Nothing posted yet">Post a draft and it shows up in your feed.</EmptyState>
          ) : (
            <ReelGrid>{published.map((v) => <ReelCard key={v.id} video={v} onOpen={() => onOpen(v.id)} />)}</ReelGrid>
          ))}

          {tab === 'saved' && (saved.length === 0 ? (
            <EmptyState mood="sleepy" title="Nothing saved yet">Tap the bookmark on a reel to keep it here for review.</EmptyState>
          ) : (
            <ReelGrid>{saved.map((v) => <ReelCard key={v.id} video={v} onOpen={() => onOpen(v.id)} />)}</ReelGrid>
          ))}

          {tab === 'courses' && (
            <div className="space-y-4">
              <Card>
                <SectionTitle icon={School} tone="lilac">University</SectionTitle>
                <p className="-mt-1 mb-3 text-sm text-soft">{ubc ? 'UBC’s courses and majors are listed for you.' : 'Add your courses by their code; classmates who join see the ones you add.'}</p>
                <UniversityPicker value={state.university} onChange={changeUniversity} />
              </Card>

              <Card>
                <SectionTitle icon={NotebookPen} tone="mint">Courses I’m taking</SectionTitle>
                <p className="-mt-1 mb-3 text-sm text-soft">These fill your “My courses” feed.</p>
                {state.courses.length === 0 && <p className="mb-3 text-sm font-semibold text-faint">No courses yet. Add one below.</p>}
                <ul className="flex flex-wrap gap-2">
                  {state.courses.map((c) => {
                    const on = state.myCourses.includes(c.code)
                    const t = TONES[courseTone(c.code)]
                    return (
                      <li key={c.code}>
                        <button onClick={() => void toggleCourse(c.code)} aria-pressed={on} title={c.title === c.code ? undefined : c.title}
                          className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-sm font-extrabold ring-2 transition active:scale-95 ${on ? `${t.soft} ${t.text} ${t.ring}` : 'bg-paper text-faint ring-line'}`}>
                          <span className={`grid h-5 w-5 place-items-center rounded-full ${on ? `${t.solid} text-white` : 'ring-2 ring-line'}`}>{on && <Check className="h-3 w-3" strokeWidth={3} />}</span>
                          {c.code}
                        </button>
                      </li>
                    )
                  })}
                </ul>
                {catalog && <div className="mt-3"><CoursePicker key={state.university} catalog={catalog} taken={state.myCourses} onAdd={(code, title) => void addCourse(code, title)} /></div>}
              </Card>

              {ubc && <Card>
                <SectionTitle icon={GraduationCap} tone="sky">Major</SectionTitle>
                <p className="-mt-1 mb-3 text-sm text-soft">{state.major ? `${state.major}: its subjects come next in For you, after your courses.` : 'Pick one to bring its subjects up in For you.'}</p>
                {ubcCatalog && <MajorPicker catalog={ubcCatalog} value={state.major} onChange={m => void setMajor(m)} />}
              </Card>}

              <Card>
                <SectionTitle icon={Mic} tone="peach">Default narrator</SectionTitle>
                <p className="-mt-1 mb-3 text-sm text-soft">New reels start with this voice. Tap play to hear each one.</p>
                <VoicePicker name="default-voice" value={state.voice} onChange={(v) => void setVoice(v)} />
              </Card>

              <Card>
                <SectionTitle icon={Bug} tone="lilac">Debug</SectionTitle>
                <button type="button" role="switch" aria-checked={state.showSource} onClick={() => void setShowSource(!state.showSource)}
                  className="flex w-full items-center gap-3 rounded-2xl bg-cream px-4 py-3 text-left">
                  <span className="flex-1">
                    <span className="block font-bold text-ink">Show reel source</span>
                    <span className="block text-sm text-soft">Adds a Source tab to “See more” with each generated reel’s Manim export.</span>
                  </span>
                  <span className={`relative h-6 w-11 shrink-0 rounded-full transition ${state.showSource ? 'bg-lilac' : 'bg-line'}`}>
                    <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition ${state.showSource ? 'left-[22px]' : 'left-0.5'}`} />
                  </span>
                </button>
              </Card>

              <InstallCard />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function Stat({ icon: Icon, tone, value, label }: { icon: typeof Sparkles; tone: keyof typeof TONES; value: number; label: string }) {
  const t = TONES[tone]
  return (
    <div className="rounded-3xl bg-paper p-3 text-center shadow-soft ring-1 ring-line/70">
      <span className={`mx-auto grid h-8 w-8 place-items-center rounded-xl ${t.soft} ${t.text}`}><Icon className="h-4 w-4" /></span>
      <p className="mt-1 font-display text-2xl font-semibold text-ink">{value}</p>
      <p className="text-xs font-bold text-soft">{label}</p>
    </div>
  )
}

function InstallCard() {
  const { installed, canPrompt, iosSteps, install } = useInstall()
  if (installed) {
    return <Card className="flex items-center gap-3"><Buddy size={44} /><p className="text-sm font-semibold text-soft">You’re using the ScholarReel app. Nice!</p></Card>
  }
  return (
    <Card>
      <SectionTitle icon={Download} tone="sky">Get the app</SectionTitle>
      {canPrompt ? (
        <>
          <p className="-mt-1 mb-3 text-sm text-soft">Add ScholarReel to your home screen. It opens full screen like a real app.</p>
          <button onClick={() => void install()} className={btn('primary')}><Download className="h-4 w-4" /> Install ScholarReel</button>
        </>
      ) : iosSteps ? (
        <p className="-mt-1 text-sm text-soft">On iPhone or iPad: tap <Share className="inline h-4 w-4 align-[-2px] text-[#2b7fc2]" /> <b>Share</b>, then <b>Add to Home Screen</b>.</p>
      ) : (
        <p className="-mt-1 text-sm text-soft">Open your browser’s menu and choose <b>Install app</b> or <b>Add to Home screen</b>. (Some browsers only offer this over HTTPS.)</p>
      )}
    </Card>
  )
}

const REQUEST_STATUS = {
  pending: { text: 'Waiting for the admin', className: 'bg-butter-soft text-[#8a5d05]' },
  approved: { text: 'Approved: being made', className: 'bg-mint-soft text-[#25936a]' },
  declined: { text: 'Declined', className: 'bg-rose-soft text-rose' },
} as const

/** Reel requests this person sent. Approved ones also appear as jobs, then as drafts. */
function RequestList() {
  const { state } = useStore()
  const recent = state.requests.filter(r => r.state !== 'approved' || Date.now() - r.createdAt < 86400000)
  if (!recent.length) return null
  return (
    <Card>
      <SectionTitle icon={Inbox} tone="sky">Requests</SectionTitle>
      <ul className="space-y-2.5">
        {recent.map(r => (
          <li key={r.id} className="flex flex-wrap items-center justify-between gap-2">
            <span className="min-w-0 truncate font-bold text-ink">{r.title}</span>
            <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${REQUEST_STATUS[r.state].className}`}>
              {REQUEST_STATUS[r.state].text}{r.state === 'declined' && r.reason ? `: ${r.reason}` : ''}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  )
}
