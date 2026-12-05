import { useEffect, useState } from 'react'
import { Copy, Eye, HandHeart, UserMinus } from 'lucide-react'
import { api } from '../../lib/api'

const SEES = ['Today’s schedule: taken, due and missed doses', 'Your medicines, times and pill counts', 'The last 7 days of doses taken', 'An email when a dose goes an hour without being marked as taken']
const day = (iso) => new Date(iso).toLocaleDateString([], { month: 'short', day: 'numeric' })
const STATE = {
  accepted: { text: 'Caregiver', dot: 'bg-ok', cls: 'text-ok' },
  pending: { text: 'Invited', dot: 'bg-warn-dot', cls: 'text-warn' },
  expired: { text: 'Invitation expired', dot: 'bg-bad', cls: 'text-bad' },
}

export default function Caregivers() {
  const [list, setList] = useState(null)
  const [email, setEmail] = useState('')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(null)

  const load = () => api('/api/caregivers').then(setList).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  async function invite(address) {
    setBusy(true)
    setError('')
    setSaved('')
    try {
      const c = await api('/api/caregivers', { method: 'POST', body: { email: address } })
      setSaved(
        c.email_status === 'sent'
          ? `Invitation emailed to ${c.email}. It works for 7 days.`
          : `Invitation created for ${c.email}. Email isn’t connected on this server, so copy the link below and send it to them yourself.`,
      )
      setEmail('')
      load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove(c) {
    const who = c.full_name ?? c.email
    const question = c.status === 'accepted' ? `Remove ${who} as your caregiver? They will lose access right away.` : `Cancel the invitation to ${who}?`
    if (!window.confirm(question)) return
    setSaved('')
    try {
      await api(`/api/caregivers/${c.id}`, { method: 'DELETE' })
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  async function copy(c) {
    try {
      await navigator.clipboard.writeText(c.invite_url)
      setCopied(c.id)
      setTimeout(() => setCopied(null), 2500)
    } catch {
      window.prompt('Copy this invitation link:', c.invite_url)
    }
  }

  return (
    <>
      <header className="mb-8">
        <p className="eyebrow">Someone to look out for you</p>
        <h1 className="mt-1 text-[1.75rem] sm:text-[2rem]">My caregivers</h1>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-6">
          <section className="panel overflow-hidden" aria-labelledby="cg-list-title">
            <div className="panel-head">
              <h2 id="cg-list-title" className="panel-title">Caregivers and invitations</h2>
              {list && <span className="text-sm text-ink-3">{list.length}</span>}
            </div>
            {!list && !error && <p role="status" className="px-5 py-4 text-ink-3">Loading…</p>}
            {list?.length === 0 && <p className="px-5 py-4 text-sm text-ink-3">You haven’t invited a caregiver yet.</p>}
            {list?.length > 0 && (
              <ul className="divide-y divide-line">
                {list.map((c) => {
                  const s = STATE[c.status]
                  return (
                    <li key={c.id} className="flex flex-wrap items-center gap-x-4 gap-y-3 px-5 py-4">
                      <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-soft text-brand-deep"><HandHeart size={18} /></span>
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-semibold">{c.full_name ?? c.email}</p>
                        <p className="truncate text-sm text-ink-3">
                          {c.full_name && `${c.email} · `}
                          {c.status === 'pending' ? `invited ${day(c.invited_at)}, link works until ${day(c.expires_at)}` : c.status === 'expired' ? `expired ${day(c.expires_at)}` : `since ${day(c.invited_at)}`}
                        </p>
                      </div>
                      <span className={`inline-flex items-center gap-1.5 text-sm font-semibold ${s.cls}`}><span className={`dot ${s.dot}`} /> {s.text}</span>
                      <div className="flex gap-2">
                        {c.status === 'pending' && (
                          <button className="btn btn-sm btn-secondary" onClick={() => copy(c)}>
                            <Copy aria-hidden size={15} /> {copied === c.id ? 'Copied' : 'Copy link'}
                          </button>
                        )}
                        {c.status === 'expired' && (
                          <button className="btn btn-sm btn-secondary" onClick={() => invite(c.email)} disabled={busy}>Send again</button>
                        )}
                        <button className="btn btn-sm btn-secondary" onClick={() => remove(c)}>
                          <UserMinus aria-hidden size={15} /> {c.status === 'accepted' ? 'Remove' : 'Cancel'}
                        </button>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </section>

          <section className="panel p-5" aria-labelledby="cg-what-title">
            <h2 id="cg-what-title" className="panel-title flex items-center gap-2"><Eye aria-hidden size={17} className="text-brand" /> What a caregiver gets</h2>
            <ul className="mt-3 flex flex-col gap-1.5 text-sm text-ink-2">
              {SEES.map((s) => <li key={s} className="flex gap-2"><span aria-hidden className="dot mt-2 bg-brand" />{s}</li>)}
            </ul>
            <p className="mt-3 text-sm text-ink-3">They can’t change anything, and you can remove them at any time.</p>
          </section>
        </div>

        <form className="panel lg:sticky lg:top-24" onSubmit={(e) => { e.preventDefault(); invite(email) }}>
          <div className="panel-head"><h2 className="panel-title">Invite a caregiver</h2></div>
          <div className="flex flex-col gap-4 p-5">
            {error && <p className="notice notice-error" role="alert">{error}</p>}
            {saved && <p className="notice notice-info" role="status">{saved}</p>}
            <label className="field">
              Their email
              <input type="email" required autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="daughter@example.com" />
              <span className="hint">We’ll email them a private link. They open it and sign up as “I help someone else”.</span>
            </label>
            <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Sending…' : 'Send invitation'}</button>
          </div>
        </form>
      </div>
    </>
  )
}
