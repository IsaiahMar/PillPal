import { useCallback, useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Check, Plus, TriangleAlert, Undo2 } from 'lucide-react'
import { useAuth } from '../../lib/AuthContext'
import { api } from '../../lib/api'
import { clockTime, greeting } from '../../lib/format'
import { useReducedMotion } from '../../lib/useReducedMotion'
import CapsuleDot from '../../components/CapsuleDot'
import AdherenceChart from '../AdherenceChart'
import { BlisterScene, Scene3D } from '../../three/Scene3D'

const STATUS = {
  taken: { text: 'Taken', dot: 'bg-ok', cls: 'text-ok' },
  due: { text: 'Due now', dot: 'bg-warn-dot', cls: 'text-warn' },
  missed: { text: 'Missed', dot: 'bg-bad', cls: 'text-bad' },
  upcoming: { text: 'Later', dot: 'bg-line-strong', cls: 'text-ink-3' },
}

function useDoseAction(dose, onChange) {
  const [busy, setBusy] = useState(false)
  const [warning, setWarning] = useState('')
  async function act(action) {
    setBusy(true)
    setWarning('')
    try {
      onChange(await api(`/api/doses/${dose.id}/${action}`, { method: 'POST' }))
    } catch (e) {
      setWarning(e.message)
      if (e.status === 409) onChange(null)
    } finally {
      setBusy(false)
    }
  }
  return { busy, warning, act }
}

function ProgressRing({ value }) {
  const r = 24
  const c = 2 * Math.PI * r
  return (
    <svg viewBox="0 0 60 60" className="size-16 -rotate-90" aria-hidden="true">
      <circle cx="30" cy="30" r={r} fill="none" stroke="var(--color-line)" strokeWidth="6" />
      <motion.circle
        cx="30" cy="30" r={r} fill="none" stroke="var(--color-brand)" strokeWidth="6" strokeLinecap="round"
        strokeDasharray={c}
        initial={{ strokeDashoffset: c }}
        animate={{ strokeDashoffset: c * (1 - value) }}
        transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
      />
    </svg>
  )
}

function Status({ status }) {
  const s = STATUS[status]
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm font-semibold ${s.cls}`}>
      <span className={`dot ${s.dot}`} /> {s.text}
    </span>
  )
}

function DoseRow({ dose, onChange }) {
  const { busy, warning, act } = useDoseAction(dose, onChange)
  const taken = dose.status === 'taken'
  return (
    <li id={`dose-${dose.id}`} className="scroll-mt-24 px-5 py-4">
      <div className="grid grid-cols-[4.5rem_1fr] items-center gap-x-4 gap-y-3 sm:grid-cols-[5rem_1fr_auto]">
        <span className="font-semibold tabular-nums">{dose.local_time}</span>
        <div className="flex min-w-0 items-center gap-3">
          <span className="relative grid size-9 shrink-0 place-items-center">
            <AnimatePresence mode="popLayout" initial={false}>
              {taken ? (
                <motion.span
                  key="check"
                  initial={{ scale: 0, rotate: -40 }}
                  animate={{ scale: 1, rotate: 0 }}
                  exit={{ scale: 0 }}
                  transition={{ type: 'spring', stiffness: 500, damping: 22 }}
                  className="grid size-8 place-items-center rounded-full bg-ok text-white"
                >
                  <Check aria-hidden size={16} strokeWidth={3} />
                </motion.span>
              ) : (
                <motion.span key="pill" initial={{ scale: 0 }} animate={{ scale: 1 }} exit={{ scale: 0, y: -14, opacity: 0 }} transition={{ duration: 0.3 }}>
                  <CapsuleDot medicationId={dose.medication_id} />
                </motion.span>
              )}
            </AnimatePresence>
          </span>
          <div className="min-w-0">
            <p className="truncate font-semibold">
              {dose.medication_name} <span className="font-normal text-ink-3">{dose.dose}</span>
            </p>
            <p className="truncate text-sm text-ink-3">
              {taken ? `Taken at ${clockTime(dose.taken_at)}` : dose.instructions || `${dose.pills_remaining} pills left`}
            </p>
          </div>
        </div>
        <div className="col-start-2 flex items-center gap-4 sm:col-start-3 sm:justify-end">
          <Status status={dose.status} />
          {taken ? (
            <button className="btn btn-sm btn-ghost" disabled={busy} onClick={() => act('undo')}>
              <Undo2 aria-hidden size={15} /> Undo
            </button>
          ) : (
            <button
              className={`btn btn-sm ${dose.status === 'upcoming' ? 'btn-secondary' : 'btn-primary'}`}
              disabled={busy}
              onClick={() => act('take')}
            >
              {busy ? 'Saving…' : dose.status === 'upcoming' ? 'Take early' : 'Mark taken'}
            </button>
          )}
        </div>
      </div>
      {warning && <p className="notice notice-warn mt-3" role="alert">{warning}</p>}
    </li>
  )
}

function NextDose({ dose, upcoming, onChange }) {
  const { busy, warning, act } = useDoseAction(dose ?? {}, onChange)
  return (
    <section className="panel" aria-labelledby="next-title">
      <div className="panel-head">
        <h2 id="next-title" className="panel-title">Next dose</h2>
        {dose && <Status status={dose.status} />}
      </div>
      <div className="p-5">
        {dose ? (
          <>
            <div className="flex items-center gap-3">
              <CapsuleDot medicationId={dose.medication_id} size={1.3} />
              <div className="min-w-0">
                <p className="truncate text-xl font-semibold">{dose.medication_name}</p>
                <p className="text-sm text-ink-3">
                  {dose.dose}, {dose.status === 'missed' ? 'was due' : 'due'} at {dose.local_time}
                </p>
              </div>
            </div>
            {dose.instructions && <p className="mt-3 text-sm text-ink-2">{dose.instructions}</p>}
            <button className="btn btn-lg btn-primary mt-5 w-full" disabled={busy} onClick={() => act('take')}>
              <Check aria-hidden size={18} strokeWidth={2.6} /> {busy ? 'Saving…' : 'Mark as taken'}
            </button>
            {dose.status === 'missed' && (
              <p className="mt-3 text-xs text-ink-3">Not sure whether to take a late dose? Ask your pharmacist.</p>
            )}
            {warning && <p className="notice notice-warn mt-3" role="alert">{warning}</p>}
          </>
        ) : (
          <div className="flex items-start gap-3">
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-ok-soft text-ok"><Check aria-hidden size={18} /></span>
            <div>
              <p className="font-semibold">Nothing due right now</p>
              <p className="text-sm text-ink-3">
                {upcoming ? `Next is ${upcoming.medication_name} at ${upcoming.local_time}.` : 'You’re done for today.'}
              </p>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}

function RunningLow({ meds }) {
  const low = meds.filter((m) => m.days_left !== null && m.days_left <= 7).sort((a, b) => a.days_left - b.days_left)
  if (!low.length) return null
  return (
    <section className="panel" aria-labelledby="low-title">
      <div className="panel-head">
        <h2 id="low-title" className="panel-title">Running low</h2>
        <a href="/medicines" className="link text-sm">All medicines</a>
      </div>
      <ul className="divide-y divide-line">
        {low.map((m) => (
          <li key={m.id} className="flex items-center gap-3 px-5 py-3.5">
            <TriangleAlert aria-hidden size={16} className="shrink-0 text-warn" />
            <span className="min-w-0 flex-1 truncate font-semibold">{m.name}</span>
            <span className="text-sm font-semibold text-warn tabular-nums">
              {m.pills_remaining} left, ~{m.days_left} day{m.days_left === 1 ? '' : 's'}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Today() {
  const { profile } = useAuth()
  const reduced = useReducedMotion()
  const [today, setToday] = useState(null)
  const [meds, setMeds] = useState([])
  const [history, setHistory] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api('/api/today').then((d) => { setToday(d); setError('') }).catch((e) => setError(e.message))
    api('/api/medications').then(setMeds).catch(() => {})
    api('/api/adherence?days=7').then(setHistory).catch(() => {})
  }, [])

  useEffect(() => {
    load()
    const t = setInterval(load, 60_000)
    return () => clearInterval(t)
  }, [load])

  function onDoseChange(updated) {
    if (!updated) return load()
    setToday((t) => {
      const doses = t.doses.map((d) =>
        d.id === updated.id ? updated : d.medication_id === updated.medication_id ? { ...d, pills_remaining: updated.pills_remaining } : d,
      )
      const counts = { taken: 0, due: 0, missed: 0, upcoming: 0 }
      doses.forEach((d) => counts[d.status]++)
      return { ...t, doses, counts }
    })
    api('/api/adherence?days=7').then(setHistory).catch(() => {})
    api('/api/medications').then(setMeds).catch(() => {})
  }

  function focusDose(id) {
    const row = document.getElementById(`dose-${id}`)
    row?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'center' })
    row?.querySelector('button')?.focus({ preventScroll: true })
  }

  const doses = today?.doses ?? []
  const total = doses.length
  const takenCount = today?.counts.taken ?? 0
  const next = doses.find((d) => d.status === 'due') ?? doses.find((d) => d.status === 'missed')
  const upcoming = doses.find((d) => d.status === 'upcoming')
  const dateLabel = today
    ? new Date(today.date + 'T12:00:00').toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })
    : ''

  return (
    <>
      <header className="mb-10 flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="text-ink-3">{dateLabel}</p>
          <h1 className="mt-1 text-[clamp(2.2rem,4.6vw,3.5rem)] leading-[0.98]">{greeting()}, {profile.full_name.split(' ')[0]}.</h1>
        </div>
        {total > 0 && (
          <div className="flex items-center gap-4" role="img" aria-label={`${takenCount} of ${total} doses taken today`}>
            <ProgressRing value={takenCount / total} />
            <div className="leading-tight">
              <p className="display text-2xl font-bold tabular-nums">{takenCount} of {total}</p>
              <p className="text-sm text-ink-3">{takenCount === total ? 'All done for today' : 'doses taken today'}</p>
            </div>
          </div>
        )}
      </header>

      {error && (
        <p className="notice notice-error mb-6" role="alert">
          {error} <button className="link ml-2" onClick={load}>Try again</button>
        </p>
      )}
      {!today && !error && <p role="status" className="text-ink-3">Loading today’s medicines…</p>}

      {today && total === 0 && (
        <section className="panel flex flex-col items-start gap-3 p-8">
          <h2 className="text-xl">No medicines scheduled today</h2>
          <p className="text-ink-2">Add your first medicine and it will appear here at the right times.</p>
          <a href="/medicines/new" className="btn btn-primary mt-2"><Plus aria-hidden size={18} /> Add a medicine</a>
        </section>
      )}

      {today && total > 0 && (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="flex min-w-0 flex-col gap-6">
            <section aria-label="Today’s pills" className="panel overflow-hidden">
              <div aria-hidden="true" className="h-44 bg-stage sm:h-72">
                <Scene3D>
                  <BlisterScene doses={doses} onSelect={focusDose} />
                </Scene3D>
              </div>
              <div className="flex flex-wrap gap-x-5 gap-y-1 border-t border-line px-5 py-3 text-sm text-ink-3">
                <span className="inline-flex items-center gap-1.5"><span className="dot bg-warn-dot" /> Due now</span>
                <span className="inline-flex items-center gap-1.5"><span className="dot bg-ok" /> Taken, bubble is empty</span>
                <span className="inline-flex items-center gap-1.5"><span className="dot bg-bad" /> Missed</span>
              </div>
            </section>

            <section className="panel" aria-labelledby="sched-title">
              <div className="panel-head">
                <h2 id="sched-title" className="panel-title">Schedule</h2>
                <span className="text-sm text-ink-3">{total} dose{total === 1 ? '' : 's'}</span>
              </div>
              <ul className="divide-y divide-line">
                {doses.map((d) => <DoseRow key={d.id} dose={d} onChange={onDoseChange} />)}
              </ul>
            </section>
          </div>

          <aside className="flex flex-col gap-6">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={next?.id ?? 'none'}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.2 }}
              >
                <NextDose dose={next} upcoming={upcoming} onChange={onDoseChange} />
              </motion.div>
            </AnimatePresence>
            {history && <AdherenceChart days={history} />}
            <RunningLow meds={meds} />
          </aside>
        </div>
      )}
    </>
  )
}
