import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'

/** Shared look for the study-app chrome. */

export const field =
  'w-full rounded-2xl bg-paper px-4 py-3 text-base text-ink outline-none ring-2 ring-line placeholder:text-faint transition focus:ring-lilac/60'
export const label = 'mb-1.5 block text-sm font-bold text-ink'

const button = {
  primary: 'bg-lilac text-white shadow-pop hover:bg-lilac-deep',
  soft: 'bg-lilac-soft text-lilac-deep hover:bg-lilac/20',
  ghost: 'bg-paper text-ink ring-2 ring-line hover:ring-lilac/40',
  danger: 'bg-rose-soft text-rose hover:bg-rose/15',
  dangerSolid: 'bg-rose text-white hover:bg-rose/90',
}

export function btn(kind: keyof typeof button = 'primary', size: 'sm' | 'md' | 'lg' = 'md') {
  const sizes = { sm: 'px-3.5 py-1.5 text-sm', md: 'px-5 py-2.5 text-[15px]', lg: 'w-full px-6 py-3.5 text-base' }
  return `inline-flex items-center justify-center gap-2 rounded-full font-bold transition active:scale-[0.97] disabled:pointer-events-none disabled:opacity-40 ${button[kind]} ${sizes[size]}`
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-3xl bg-paper p-4 shadow-soft ring-1 ring-line/70 ${className}`}>{children}</div>
}

/** Big friendly page heading with an optional little line under it. */
export function PageTitle({ title, subtitle, right }: { title: ReactNode; subtitle?: ReactNode; right?: ReactNode }) {
  return (
    <header className="flex items-start gap-3">
      <div className="min-w-0 flex-1">
        <h1 className="font-display text-[28px] font-semibold leading-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-1 text-[15px] text-soft">{subtitle}</p>}
      </div>
      {right}
    </header>
  )
}

export function SectionTitle({ children, icon: Icon, tone = 'lilac' }: { children: ReactNode; icon?: LucideIcon; tone?: Tone }) {
  return (
    <h2 className="mb-2.5 flex items-center gap-2 font-display text-lg font-semibold text-ink">
      {Icon && <span className={`grid h-7 w-7 place-items-center rounded-xl ${TONES[tone].soft} ${TONES[tone].text}`}><Icon className="h-4 w-4" /></span>}
      {children}
    </h2>
  )
}

export type Tone = 'lilac' | 'peach' | 'mint' | 'butter' | 'sky' | 'rose'
export const TONES: Record<Tone, { soft: string; text: string; solid: string; ring: string }> = {
  lilac: { soft: 'bg-lilac-soft', text: 'text-lilac-deep', solid: 'bg-lilac', ring: 'ring-lilac/50' },
  peach: { soft: 'bg-peach-soft', text: 'text-[#d9634a]', solid: 'bg-peach', ring: 'ring-peach/60' },
  mint: { soft: 'bg-mint-soft', text: 'text-[#25936a]', solid: 'bg-mint', ring: 'ring-mint/60' },
  butter: { soft: 'bg-butter-soft', text: 'text-[#b37a0b]', solid: 'bg-butter', ring: 'ring-butter/60' },
  sky: { soft: 'bg-sky-soft', text: 'text-[#2b7fc2]', solid: 'bg-sky', ring: 'ring-sky/60' },
  rose: { soft: 'bg-rose-soft', text: 'text-rose', solid: 'bg-rose', ring: 'ring-rose/50' },
}

const COURSE_TONES: Tone[] = ['lilac', 'peach', 'mint', 'sky', 'butter']
/** Each course keeps the same pastel everywhere it appears. */
export function courseTone(code: string): Tone {
  let h = 0
  for (const ch of code) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return COURSE_TONES[h % COURSE_TONES.length]
}

export function CourseTag({ code, className = '' }: { code: string; className?: string }) {
  const t = TONES[courseTone(code)]
  return <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-extrabold tracking-wide ${t.soft} ${t.text} ${className}`}>{code}</span>
}

/** Little scroll-buddy mascot used in empty states and the header. */
export function Buddy({ size = 72, mood = 'happy', className = '' }: { size?: number; mood?: 'happy' | 'sleepy' | 'wow'; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 80 80" className={className} aria-hidden="true">
      <ellipse cx="40" cy="73" rx="22" ry="4" fill="#2e2a47" opacity="0.08" />
      <rect x="14" y="10" width="52" height="58" rx="16" fill="#8b7cf6" />
      <rect x="20" y="16" width="40" height="46" rx="11" fill="#fff8f0" />
      <rect x="27" y="22" width="26" height="3.5" rx="1.75" fill="#efe6da" />
      {mood === 'sleepy' ? (
        <>
          <path d="M28 40 q4 3 8 0" stroke="#2e2a47" strokeWidth="2.6" fill="none" strokeLinecap="round" />
          <path d="M44 40 q4 3 8 0" stroke="#2e2a47" strokeWidth="2.6" fill="none" strokeLinecap="round" />
        </>
      ) : (
        <>
          <circle cx="32" cy="39" r={mood === 'wow' ? 3.6 : 3.2} fill="#2e2a47" />
          <circle cx="48" cy="39" r={mood === 'wow' ? 3.6 : 3.2} fill="#2e2a47" />
          <circle cx="33.2" cy="37.8" r="1" fill="#fff" />
          <circle cx="49.2" cy="37.8" r="1" fill="#fff" />
        </>
      )}
      <circle cx="26" cy="46" r="3.4" fill="#ff9b85" opacity="0.55" />
      <circle cx="54" cy="46" r="3.4" fill="#ff9b85" opacity="0.55" />
      {mood === 'wow' ? <ellipse cx="40" cy="49" rx="3" ry="3.6" fill="#2e2a47" /> : <path d="M35 47 q5 5 10 0" stroke="#2e2a47" strokeWidth="2.6" fill="none" strokeLinecap="round" />}
      <path d="M62 8 l1.6 3.6 3.6 1.6 -3.6 1.6 -1.6 3.6 -1.6 -3.6 -3.6 -1.6 3.6 -1.6z" fill="#f5b83d" />
    </svg>
  )
}

export function EmptyState({ title, children, action, mood = 'happy' }: { title: string; children?: ReactNode; action?: ReactNode; mood?: 'happy' | 'sleepy' | 'wow' }) {
  return (
    <div className="flex flex-col items-center px-6 py-10 text-center">
      <Buddy mood={mood} size={84} className="bob" />
      <p className="mt-3 font-display text-xl font-semibold text-ink">{title}</p>
      {children && <p className="mt-1 max-w-xs text-[15px] text-soft">{children}</p>}
      {action && <div className="mt-4 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  )
}

/** Segmented pill tabs. */
export function Segmented<T extends string>({ value, options, onChange, label: aria }: {
  value: T; options: { id: T; label: ReactNode }[]; onChange: (v: T) => void; label: string
}) {
  return (
    <div role="tablist" aria-label={aria} className="no-scrollbar flex gap-0.5 overflow-x-auto rounded-full bg-paper p-1 shadow-soft ring-1 ring-line/70">
      {options.map(o => (
        <button key={o.id} role="tab" aria-selected={value === o.id} onClick={() => onChange(o.id)}
          className={`shrink-0 grow whitespace-nowrap rounded-full px-3 py-2 text-[13px] font-bold transition ${value === o.id ? 'bg-lilac text-white shadow-pop' : 'text-soft hover:text-ink'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}
