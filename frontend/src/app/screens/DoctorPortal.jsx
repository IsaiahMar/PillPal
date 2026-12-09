import { useCallback, useEffect, useMemo, useState } from 'react'
import { ChevronRight, Search, TriangleAlert } from 'lucide-react'
import { useAuth } from '../../lib/AuthContext'
import { api } from '../../lib/api'
import { formatDays, formatTime, greeting, joinWords } from '../../lib/format'
import CapsuleDot from '../../components/CapsuleDot'
import DoctorFollowUp from './DoctorFollowUp'
import AdherenceChart from '../AdherenceChart'

const STATUS = {
  taken: { text: 'Taken', dot: 'bg-ok', cls: 'text-ok' },
  due: { text: 'Due now', dot: 'bg-warn-dot', cls: 'text-warn' },
  missed: { text: 'Not confirmed', dot: 'bg-bad', cls: 'text-bad' },
  upcoming: { text: 'Later', dot: 'bg-line-strong', cls: 'text-ink-3' },
}
const FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'review', label: 'Review' },
  { value: 'ok', label: 'On track' },
]

const initials = (name) => name.split(' ').map((w) => w[0]).slice(0, 2).join('').toUpperCase()
const scheduled = (c) => c.taken + c.due + c.missed + c.upcoming
const lastName = (name) => name.replace(/^Dr\.?\s+/i, '').split(' ').at(-1)

function Stat({ label, value, note, tone }) {
  return (
    <div className="bg-surface px-5 py-4">
      <p className="text-sm text-ink-3">{label}</p>
      <p className={`display mt-1 text-[1.75rem] font-bold leading-none tabular-nums ${tone ?? ''}`}>{value}</p>
      <p className="mt-1.5 text-xs text-ink-3">{note}</p>
    </div>
  )
}

function PatientRow({ p, active, onSelect }) {
  const total = scheduled(p.counts)
  return (
    <li>
      <button
        onClick={() => onSelect(p.id)}
        aria-current={active ? 'true' : undefined}
        className={`flex w-full items-center gap-3 px-5 py-3.5 text-left transition-colors ${active ? 'bg-brand-soft' : 'hover:bg-canvas'}`}
      >
        <span aria-hidden className={`grid size-9 shrink-0 place-items-center rounded-full text-xs font-bold ${active ? 'bg-brand text-white' : 'bg-stage text-ink-2'}`}>
          {initials(p.full_name)}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold">{p.full_name}</span>
          <span className="block text-sm text-ink-3 tabular-nums">
            {total ? `${p.counts.taken} of ${total} doses today` : 'Nothing scheduled today'}
          </span>
        </span>
        {p.needs_review ? (
          <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-bad"><span className="dot bg-bad" /> Review</span>
        ) : (
          <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-ok"><span className="dot bg-ok" /> On track</span>
        )}
        <ChevronRight aria-hidden size={16} className="shrink-0 text-ink-3" />
      </button>
    </li>
  )
}

/** A patient's read-only record. Shared by the doctor portal and the caregiver view (`base`). */
export function Record({ id, base = '/api/doctor' }) {
  const [rec, setRec] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let live = true
    setRec(null)
    setError('')
    api(`${base}/patients/${encodeURIComponent(id)}`)
      .then((r) => live && setRec(r))
      .catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [id, base])

  if (error) return <p className="notice notice-error" role="alert">{error}</p>
  if (!rec) return <p role="status" className="panel p-6 text-ink-3">Loading record…</p>

  const dateLabel = new Date(rec.date + 'T12:00:00').toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <section className="panel" aria-labelledby="rec-name">
        <div className="flex flex-wrap items-center gap-4 px-5 py-5">
          <span aria-hidden className="grid size-12 shrink-0 place-items-center rounded-full bg-ink text-sm font-bold text-white">{initials(rec.full_name)}</span>
          <div className="min-w-0 flex-1">
            <h2 id="rec-name" className="text-xl">{rec.full_name}</h2>
            <p className="truncate text-sm text-ink-3">
              {rec.email} · shared since {new Date(rec.shared_at).toLocaleDateString([], { month: 'short', day: 'numeric' })} · {rec.timezone.replace('_', ' ')}
            </p>
          </div>
          <span className="rounded-full border border-line px-3 py-1 text-xs font-semibold text-ink-3">Read-only</span>
        </div>
        {(rec.needs_review || rec.low_supply > 0) && (
          <div className="flex flex-col gap-2 border-t border-line px-5 py-3">
            {rec.needs_review && (
              <p className="flex items-center gap-2 text-sm font-semibold text-bad">
                <TriangleAlert aria-hidden size={16} /> {rec.counts.missed} dose{rec.counts.missed === 1 ? '' : 's'} not confirmed today
              </p>
            )}
            {rec.low_supply > 0 && (
              <p className="flex items-center gap-2 text-sm font-semibold text-warn">
                <TriangleAlert aria-hidden size={16} /> {rec.low_supply} medicine{rec.low_supply === 1 ? '' : 's'} with a week or less left
              </p>
            )}
          </div>
        )}
      </section>

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <section className="panel" aria-labelledby="rec-today">
          <div className="panel-head">
            <h3 id="rec-today" className="panel-title">Today</h3>
            <span className="text-sm text-ink-3">{dateLabel}</span>
          </div>
          {rec.doses.length === 0 ? (
            <p className="px-5 py-4 text-sm text-ink-3">No doses scheduled today.</p>
          ) : (
            <ul className="divide-y divide-line">
              {rec.doses.map((d) => {
                const s = STATUS[d.status]
                return (
                  <li key={d.id} className="grid grid-cols-[4.5rem_1fr_auto] items-center gap-4 px-5 py-3">
                    <span className="text-sm font-semibold tabular-nums">{d.local_time}</span>
                    <span className="flex min-w-0 items-center gap-2.5">
                      <CapsuleDot medicationId={d.medication_id} />
                      <span className="min-w-0">
                        <span className="block truncate font-semibold">{d.medication_name}</span>
                        <span className="block truncate text-sm text-ink-3">{d.dose}</span>
                      </span>
                    </span>
                    <span className={`inline-flex items-center gap-1.5 text-sm font-semibold ${s.cls}`}>
                      <span className={`dot ${s.dot}`} /> {s.text}
                    </span>
                  </li>
                )
              })}
            </ul>
          )}
        </section>
        <AdherenceChart days={rec.adherence} />
      </div>

      <section className="panel overflow-hidden" aria-labelledby="rec-meds">
        <div className="panel-head">
          <h3 id="rec-meds" className="panel-title">Medicines</h3>
          <span className="text-sm text-ink-3">{rec.medications.length} active</span>
        </div>
        {rec.medications.length === 0 ? (
          <p className="px-5 py-4 text-sm text-ink-3">No medicines added yet.</p>
        ) : (
          <>
            <div className="hidden grid-cols-[minmax(0,1.3fr)_minmax(0,1.6fr)_minmax(0,0.8fr)] gap-6 border-b border-line bg-canvas px-5 py-2.5 text-xs font-semibold text-ink-3 md:grid">
              <span>Medicine</span><span>Schedule</span><span>Supply</span>
            </div>
            <ul className="divide-y divide-line">
              {rec.medications.map((m) => {
                const low = m.days_left !== null && m.days_left <= 7
                return (
                  <li key={m.id} className="grid gap-2 px-5 py-3.5 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1.6fr)_minmax(0,0.8fr)] md:items-center md:gap-6">
                    <div className="flex min-w-0 items-center gap-2.5">
                      <CapsuleDot medicationId={m.id} />
                      <div className="min-w-0">
                        <p className="truncate font-semibold">{m.name}</p>
                        <p className="truncate text-sm text-ink-3">{m.dose}{m.instructions && `, ${m.instructions.toLowerCase()}`}</p>
                      </div>
                    </div>
                    <p className="text-sm">
                      <span className="font-semibold tabular-nums">{joinWords(m.times.map(formatTime))}</span>{' '}
                      <span className="text-ink-3">{formatDays(m.days_of_week)}</span>
                    </p>
                    <p className={`text-sm tabular-nums ${low ? 'font-semibold text-warn' : 'text-ink-2'}`}>
                      {m.pills_remaining} pills{m.days_left !== null && `, ~${m.days_left}d`}
                    </p>
                  </li>
                )
              })}
            </ul>
          </>
        )}
      </section>
      {base === '/api/doctor' && <DoctorFollowUp key={id} id={id} />}
      <p className="text-xs text-ink-3">
        “Not confirmed” means the patient didn’t mark the dose as taken in PillPal. It is a missing record, not proof the dose was missed.
      </p>
    </div>
  )
}

export default function DoctorPortal() {
  const { profile } = useAuth()
  const [patients, setPatients] = useState(null)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [selected, setSelected] = useState(null)

  const load = useCallback(() => {
    api('/api/doctor/patients')
      .then((list) => {
        setPatients(list)
        setError('')
        setSelected((cur) => (list.some((p) => p.id === cur) ? cur : list[0]?.id ?? null))
      })
      .catch((e) => setError(e.message))
  }, [])

  useEffect(() => {
    load()
    const t = setInterval(load, 60_000)
    return () => clearInterval(t)
  }, [load])

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase()
    return (patients ?? []).filter(
      (p) =>
        (!q || `${p.full_name} ${p.email}`.toLowerCase().includes(q)) &&
        (filter === 'all' || (filter === 'review') === p.needs_review),
    )
  }, [patients, query, filter])

  const totals = (patients ?? []).reduce(
    (t, p) => ({ taken: t.taken + p.counts.taken, all: t.all + scheduled(p.counts), review: t.review + (p.needs_review ? 1 : 0), low: t.low + p.low_supply }),
    { taken: 0, all: 0, review: 0, low: 0 },
  )
  const today = new Date().toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })

  return (
    <>
      <header className="mb-8">
        <p className="text-ink-3">{today}</p>
        <h1 className="mt-1 text-[clamp(2rem,4vw,3rem)] leading-[0.98]">{greeting()}, Dr. {lastName(profile.full_name)}.</h1>
      </header>

      {error && (
        <p className="notice notice-error mb-6" role="alert">
          {error} <button className="link ml-2" onClick={load}>Try again</button>
        </p>
      )}
      {!patients && !error && <p role="status" className="text-ink-3">Loading your patients…</p>}

      {patients && (
        <section aria-label="Overview" className="panel mb-6 grid grid-cols-2 gap-px overflow-hidden bg-line md:grid-cols-4">
          <Stat label="Patients" value={patients.length} note="Shared their records with you" />
          <Stat label="Need review" value={totals.review} note="A dose not confirmed today" tone={totals.review ? 'text-bad' : ''} />
          <Stat label="Doses taken today" value={<>{totals.taken}<span className="text-lg text-ink-3"> / {totals.all}</span></>} note="Across all patients" />
          <Stat label="Running low" value={totals.low} note="Medicines with ≤ 7 days left" tone={totals.low ? 'text-warn' : ''} />
        </section>
      )}

      {patients?.length === 0 && (
        <section className="panel flex flex-col items-start gap-2 p-8">
          <h2 className="text-xl">No patients yet</h2>
          <p className="max-w-lg text-ink-2">
            Patients add you from <strong>My doctors</strong> in their PillPal account, using your email ({profile.email}). They’ll show up here right away.
          </p>
        </section>
      )}

      {patients?.length > 0 && (
        <div className="grid items-start gap-6 lg:grid-cols-[22rem_minmax(0,1fr)]">
          <section className="panel overflow-hidden lg:sticky lg:top-24" aria-labelledby="pt-title">
            <div className="panel-head">
              <h2 id="pt-title" className="panel-title">Your patients</h2>
              <span className="text-sm text-ink-3">{shown.length} shown</span>
            </div>
            <div className="flex flex-col gap-3 border-b border-line px-5 py-3">
              <label className="field">
                <span className="sr-only">Search patients</span>
                <span className="relative">
                  <Search aria-hidden size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" />
                  <input type="search" placeholder="Search by name or email" value={query} onChange={(e) => setQuery(e.target.value)} className="!h-10 !pl-9" />
                </span>
              </label>
              <div role="radiogroup" aria-label="Filter patients" className="flex gap-1 rounded-full bg-stage p-1">
                {FILTERS.map((f) => (
                  <button
                    key={f.value}
                    role="radio"
                    aria-checked={filter === f.value}
                    onClick={() => setFilter(f.value)}
                    className={`flex-1 rounded-full px-3 py-1.5 text-sm font-semibold transition-colors ${filter === f.value ? 'bg-surface text-ink shadow-sm' : 'text-ink-3 hover:text-ink'}`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>
            </div>
            {shown.length === 0 ? (
              <p className="px-5 py-4 text-sm text-ink-3">No patients match. Try clearing the search or filter.</p>
            ) : (
              <ul className="divide-y divide-line">
                {shown.map((p) => <PatientRow key={p.id} p={p} active={p.id === selected} onSelect={setSelected} />)}
              </ul>
            )}
          </section>

          {selected && <Record key={selected} id={selected} />}
        </div>
      )}
    </>
  )
}
