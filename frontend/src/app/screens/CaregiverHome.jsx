import { useCallback, useEffect, useState } from 'react'
import { ChevronRight, HandHeart } from 'lucide-react'
import { useAuth } from '../../lib/AuthContext'
import { api } from '../../lib/api'
import { greeting } from '../../lib/format'
import { Record } from './DoctorPortal'

const INVITE_KEY = 'pillpal-invite'
const initials = (name) => name.split(' ').map((w) => w[0]).slice(0, 2).join('').toUpperCase()
const scheduled = (c) => c.taken + c.due + c.missed + c.upcoming

export default function CaregiverHome() {
  const { profile } = useAuth()
  const [patients, setPatients] = useState(null)
  const [invites, setInvites] = useState([])
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(null)

  const load = useCallback(async () => {
    try {
      const [list, pending] = await Promise.all([api('/api/care/patients'), api('/api/care/invites')])
      setPatients(list)
      setInvites(pending)
      setSelected((cur) => (list.some((p) => p.id === cur) ? cur : list[0]?.id ?? null))
    } catch (e) {
      setError(e.message)
    }
  }, [])

  useEffect(() => {
    // Arrived from an invitation link? Accept it first, then load.
    const token = localStorage.getItem(INVITE_KEY)
    localStorage.removeItem(INVITE_KEY)
    const start = token
      ? api('/api/care/accept', { method: 'POST', body: { token } })
          .then(() => setNote('Invitation accepted.'))
          .catch((e) => setError(e.message))
      : Promise.resolve()
    start.then(load)
    const t = setInterval(load, 60_000)
    return () => clearInterval(t)
  }, [load])

  async function accept(inv) {
    setBusy(inv.id)
    setError('')
    try {
      await api(`/api/care/invites/${inv.id}/accept`, { method: 'POST' })
      setNote(`You’re now ${inv.patient_name}’s caregiver.`)
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(null)
    }
  }

  const today = new Date().toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })

  return (
    <>
      <header className="mb-8">
        <p className="text-ink-3">{today}</p>
        <h1 className="mt-1 text-[clamp(2rem,4vw,3rem)] leading-[0.98]">{greeting()}, {profile.full_name.split(' ')[0]}.</h1>
      </header>

      {error && <p className="notice notice-error mb-6" role="alert">{error}</p>}
      {note && <p className="notice notice-info mb-6" role="status">{note}</p>}

      {invites.length > 0 && (
        <section className="panel mb-6 overflow-hidden" aria-labelledby="inv-title">
          <div className="panel-head"><h2 id="inv-title" className="panel-title">Invitations</h2></div>
          <ul className="divide-y divide-line">
            {invites.map((inv) => (
              <li key={inv.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-soft text-brand-deep"><HandHeart size={18} /></span>
                <p className="min-w-0 flex-1">
                  <span className="font-semibold">{inv.patient_name}</span>{' '}
                  <span className="text-ink-2">invited you to be their caregiver.</span>
                </p>
                <button className="btn btn-sm btn-primary" onClick={() => accept(inv)} disabled={busy === inv.id}>
                  {busy === inv.id ? 'Accepting…' : 'Accept'}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!patients && !error && <p role="status" className="text-ink-3">Loading…</p>}

      {patients?.length === 0 && invites.length === 0 && (
        <section className="panel flex flex-col items-start gap-2 p-8">
          <h2 className="text-xl">Nobody has invited you yet</h2>
          <p className="max-w-lg text-ink-2">
            Ask the person you help to open <strong>Caregivers</strong> in their PillPal and invite you at {profile.email}. Then open the link in the invitation email, and their medicines will show up here.
          </p>
        </section>
      )}

      {patients?.length > 0 && (
        <div className={`grid items-start gap-6 ${patients.length > 1 ? 'lg:grid-cols-[20rem_minmax(0,1fr)]' : ''}`}>
          {patients.length > 1 && (
            <section className="panel overflow-hidden lg:sticky lg:top-24" aria-labelledby="cg-pt-title">
              <div className="panel-head"><h2 id="cg-pt-title" className="panel-title">People you help</h2></div>
              <ul className="divide-y divide-line">
                {patients.map((p) => {
                  const active = p.id === selected
                  const total = scheduled(p.counts)
                  return (
                    <li key={p.id}>
                      <button
                        onClick={() => setSelected(p.id)}
                        aria-current={active ? 'true' : undefined}
                        className={`flex w-full items-center gap-3 px-5 py-3.5 text-left transition-colors ${active ? 'bg-brand-soft' : 'hover:bg-canvas'}`}
                      >
                        <span aria-hidden className={`grid size-9 shrink-0 place-items-center rounded-full text-xs font-bold ${active ? 'bg-brand text-white' : 'bg-stage text-ink-2'}`}>{initials(p.full_name)}</span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-semibold">{p.full_name}</span>
                          <span className="block text-sm text-ink-3 tabular-nums">{total ? `${p.counts.taken} of ${total} doses today` : 'Nothing scheduled today'}</span>
                        </span>
                        {p.needs_review && <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-bad"><span className="dot bg-bad" /> Missed</span>}
                        <ChevronRight aria-hidden size={16} className="shrink-0 text-ink-3" />
                      </button>
                    </li>
                  )
                })}
              </ul>
            </section>
          )}
          {selected && <Record key={selected} id={selected} base="/api/care" />}
        </div>
      )}
    </>
  )
}
