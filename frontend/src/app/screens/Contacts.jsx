import { useState } from 'react'
import { Phone, Siren, Trash2 } from 'lucide-react'
import { useContacts } from '../AppShell'
import { api } from '../../lib/api'

const EMPTY = { name: '', phone: '', relationship: '' }
const telHref = (phone) => `tel:${phone.replace(/[^0-9+]/g, '')}`

export default function Contacts() {
  const { contacts, reload } = useContacts()
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })

  async function add(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setSaved('')
    try {
      await api('/api/contacts', { method: 'POST', body: form })
      setSaved(`${form.name} added.`)
      setForm(EMPTY)
      reload()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove(c) {
    if (!window.confirm(`Remove ${c.name} from your emergency contacts?`)) return
    try {
      await api(`/api/contacts/${c.id}`, { method: 'DELETE' })
      reload()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <>
      <header className="mb-8">
        <p className="eyebrow">Available from “Get help” on every page</p>
        <h1 className="mt-1 text-[1.75rem] sm:text-[2rem]">Emergency contacts</h1>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <section className="panel overflow-hidden" aria-label="Contacts">
          <ul className="divide-y divide-line">
            <li className="flex flex-wrap items-center gap-4 bg-bad-soft/60 px-5 py-4">
              <span className="grid size-10 shrink-0 place-items-center rounded-full bg-bad text-white"><Siren aria-hidden size={18} /></span>
              <div className="min-w-0 flex-1">
                <p className="font-semibold">Emergency services</p>
                <p className="text-sm text-ink-3">Police, fire, ambulance</p>
              </div>
              <span className="font-semibold tabular-nums">911</span>
              <a href="tel:911" className="btn btn-sm btn-danger"><Phone aria-hidden size={15} /> Call</a>
            </li>
            {contacts.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-soft font-semibold text-brand-deep">
                  {c.name.charAt(0).toUpperCase()}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold">{c.name}</p>
                  <p className="text-sm text-ink-3">{c.relationship || 'Contact'}</p>
                </div>
                <span className="text-sm font-semibold tabular-nums">{c.phone}</span>
                <div className="flex gap-1">
                  <a href={telHref(c.phone)} className="btn btn-sm btn-secondary"><Phone aria-hidden size={15} /> Call</a>
                  <button className="btn btn-sm btn-ghost hover:text-bad" onClick={() => remove(c)} aria-label={`Remove ${c.name}`}>
                    <Trash2 aria-hidden size={16} />
                  </button>
                </div>
              </li>
            ))}
          </ul>
          {contacts.length === 0 && (
            <p className="border-t border-line px-5 py-4 text-sm text-ink-3">
              Add a family member, neighbor or doctor. They’ll appear here and under “Get help”.
            </p>
          )}
        </section>

        <form className="panel lg:sticky lg:top-24" onSubmit={add}>
          <div className="panel-head"><h2 className="panel-title">Add a contact</h2></div>
          <div className="flex flex-col gap-4 p-5">
            {error && <p className="notice notice-error" role="alert">{error}</p>}
            {saved && <p className="notice notice-info" role="status">{saved}</p>}
            <label className="field">Name<input required maxLength={120} autoComplete="name" value={form.name} onChange={set('name')} /></label>
            <label className="field">Phone number<input type="tel" required autoComplete="tel" value={form.phone} onChange={set('phone')} placeholder="(410) 555-0100" /></label>
            <label className="field">
              <span>Relationship <span className="hint">(optional)</span></span>
              <input maxLength={60} value={form.relationship} onChange={set('relationship')} placeholder="Daughter, neighbor, doctor" />
            </label>
            <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Saving…' : 'Add contact'}</button>
          </div>
        </form>
      </div>
    </>
  )
}
