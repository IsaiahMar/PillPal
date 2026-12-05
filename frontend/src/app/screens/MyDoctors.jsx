import { useEffect, useState } from 'react'
import { Eye, EyeOff, Stethoscope } from 'lucide-react'
import { api } from '../../lib/api'

const SHARED = ['Today’s schedule: taken, due and missed doses', 'Your medicines, times and pill counts', 'The last 7 days of doses taken']
const since = (iso) => new Date(iso).toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' })

export default function MyDoctors() {
  const [doctors, setDoctors] = useState(null)
  const [email, setEmail] = useState('')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const [busy, setBusy] = useState(false)

  const load = () => api('/api/doctors').then(setDoctors).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  async function share(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setSaved('')
    try {
      const d = await api('/api/doctors', { method: 'POST', body: { email } })
      setSaved(`${d.full_name} can now see your medicine records.`)
      setEmail('')
      load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function stop(d) {
    if (!window.confirm(`Stop sharing your records with ${d.full_name}? They will lose access right away.`)) return
    setSaved('')
    try {
      await api(`/api/doctors/${encodeURIComponent(d.id)}`, { method: 'DELETE' })
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <>
      <header className="mb-8">
        <p className="eyebrow">You decide who sees your records</p>
        <h1 className="mt-1 text-[1.75rem] sm:text-[2rem]">My doctors</h1>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-6">
          <section className="panel overflow-hidden" aria-labelledby="doc-list-title">
            <div className="panel-head">
              <h2 id="doc-list-title" className="panel-title">Sharing with</h2>
              {doctors && <span className="text-sm text-ink-3">{doctors.length} doctor{doctors.length === 1 ? '' : 's'}</span>}
            </div>
            {!doctors && !error && <p role="status" className="px-5 py-4 text-ink-3">Loading…</p>}
            {doctors?.length === 0 && (
              <p className="px-5 py-4 text-sm text-ink-3">You aren’t sharing your records with any doctor yet.</p>
            )}
            {doctors?.length > 0 && (
              <ul className="divide-y divide-line">
                {doctors.map((d) => (
                  <li key={d.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                    <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-soft text-brand-deep">
                      <Stethoscope size={18} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold">{d.full_name}</p>
                      <p className="truncate text-sm text-ink-3">{d.email} · since {since(d.shared_at)}</p>
                    </div>
                    <button className="btn btn-sm btn-secondary" onClick={() => stop(d)}>
                      <EyeOff aria-hidden size={15} /> Stop sharing
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="panel p-5" aria-labelledby="what-title">
            <h2 id="what-title" className="panel-title flex items-center gap-2"><Eye aria-hidden size={17} className="text-brand" /> What your doctor can see</h2>
            <ul className="mt-3 flex flex-col gap-1.5 text-sm text-ink-2">
              {SHARED.map((s) => <li key={s} className="flex gap-2"><span aria-hidden className="dot mt-2 bg-brand" />{s}</li>)}
            </ul>
            <p className="mt-3 text-sm text-ink-3">They can’t change anything, and they never see your emergency contacts.</p>
          </section>
        </div>

        <form className="panel lg:sticky lg:top-24" onSubmit={share}>
          <div className="panel-head"><h2 className="panel-title">Share with a doctor</h2></div>
          <div className="flex flex-col gap-4 p-5">
            {error && <p className="notice notice-error" role="alert">{error}</p>}
            {saved && <p className="notice notice-info" role="status">{saved}</p>}
            <label className="field">
              Doctor’s email
              <input type="email" required autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="dr.name@clinic.org" />
              <span className="hint">Use the email your doctor signs in to PillPal with.</span>
            </label>
            <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Sharing…' : 'Share my records'}</button>
          </div>
        </form>
      </div>
    </>
  )
}
