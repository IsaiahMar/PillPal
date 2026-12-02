import { useEffect, useState } from 'react'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { api } from '../../lib/api'
import { formatDays, formatTime, joinWords } from '../../lib/format'
import CapsuleDot from '../../components/CapsuleDot'

function Supply({ med }) {
  const days = med.days_left
  const low = days !== null && days <= 7
  const pct = days === null ? 0 : Math.max(3, Math.min(100, (days / 30) * 100))
  return (
    <div className="min-w-0">
      <p className={`text-sm font-semibold tabular-nums ${low ? 'text-warn' : ''}`}>
        {med.pills_remaining} pills
        {days !== null && <span className={`font-normal ${low ? '' : 'text-ink-3'}`}>, ~{days} day{days === 1 ? '' : 's'}</span>}
      </p>
      {days !== null && (
        <div className="mt-1.5 h-1 w-full max-w-40 overflow-hidden rounded-full bg-line">
          <div className={`h-full rounded-full ${low ? 'bg-warn-dot' : 'bg-brand'}`} style={{ width: `${pct}%` }} />
        </div>
      )}
      {low && <p className="mt-1 text-xs font-semibold text-warn">Refill soon</p>}
    </div>
  )
}

export default function Medicines() {
  const [meds, setMeds] = useState(null)
  const [error, setError] = useState('')

  const load = () => api('/api/medications').then(setMeds).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  async function remove(med) {
    if (!window.confirm(`Remove ${med.name}? You will stop getting reminders for it.`)) return
    try {
      await api(`/api/medications/${med.id}`, { method: 'DELETE' })
      load()
    } catch (e) {
      setError(e.message)
    }
  }

  const lowCount = meds?.filter((m) => m.days_left !== null && m.days_left <= 7).length ?? 0

  return (
    <>
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">{meds ? `${meds.length} active${lowCount ? `, ${lowCount} running low` : ''}` : ' '}</p>
          <h1 className="mt-1 text-[1.75rem] sm:text-[2rem]">Medicines</h1>
        </div>
        <a className="btn btn-primary" href="/medicines/new"><Plus aria-hidden size={18} /> Add medicine</a>
      </header>

      {error && <p className="notice notice-error mb-6" role="alert">{error}</p>}
      {!meds && !error && <p role="status" className="text-ink-3">Loading…</p>}

      {meds?.length === 0 && (
        <section className="panel flex flex-col items-start gap-3 p-8">
          <h2 className="text-xl">No medicines yet</h2>
          <p className="text-ink-2">Add one to start building your daily schedule.</p>
          <a href="/medicines/new" className="btn btn-primary mt-2"><Plus aria-hidden size={18} /> Add medicine</a>
        </section>
      )}

      {meds?.length > 0 && (
        <section className="panel overflow-hidden" aria-label="Your medicines">
          <div className="hidden grid-cols-[minmax(0,1.4fr)_minmax(0,1.6fr)_minmax(0,1fr)_6rem] gap-6 border-b border-line bg-canvas px-5 py-2.5 text-xs font-semibold text-ink-3 md:grid">
            <span>Medicine</span><span>Schedule</span><span>Supply</span><span className="sr-only">Actions</span>
          </div>
          <ul className="divide-y divide-line">
            {meds.map((m) => (
              <li key={m.id} className="grid gap-4 px-5 py-4 transition-colors hover:bg-canvas md:grid-cols-[minmax(0,1.4fr)_minmax(0,1.6fr)_minmax(0,1fr)_6rem] md:items-center md:gap-6">
                <div className="flex min-w-0 items-center gap-3">
                  <CapsuleDot medicationId={m.id} size={1.15} />
                  <div className="min-w-0">
                    <p className="truncate font-semibold">{m.name}</p>
                    <p className="truncate text-sm text-ink-3">{m.dose}{m.instructions && `, ${m.instructions.toLowerCase()}`}</p>
                  </div>
                </div>
                <div className="text-sm">
                  <p className="font-semibold tabular-nums">{joinWords(m.times.map(formatTime))}</p>
                  <p className="text-ink-3">
                    {m.pills_per_dose} pill{m.pills_per_dose > 1 ? 's' : ''} {formatDays(m.days_of_week)}
                  </p>
                </div>
                <Supply med={m} />
                <div className="flex gap-1 md:justify-end">
                  <a className="btn btn-sm btn-ghost" href={`/medicines/edit?id=${m.id}`} aria-label={`Edit ${m.name}`}>
                    <Pencil aria-hidden size={16} /><span className="md:sr-only">Edit</span>
                  </a>
                  <button className="btn btn-sm btn-ghost hover:text-bad" onClick={() => remove(m)} aria-label={`Remove ${m.name}`}>
                    <Trash2 aria-hidden size={16} /><span className="md:sr-only">Remove</span>
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}
