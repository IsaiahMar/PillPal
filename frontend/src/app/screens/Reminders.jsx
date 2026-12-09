import { useEffect, useState } from 'react'
import { Bell, Mail, PhoneCall, Play, ShieldCheck } from 'lucide-react'
import { api } from '../../lib/api'
import * as browser from '../../lib/browserReminders'
import Switch from '../Switch'

const KIND = { due: 'Dose reminder', missed: 'Missed-dose alert', test: 'Test call', demo: 'Demo reminder call', invite: 'Caregiver invitation', verify: 'Verification call', pressed: 'Marked taken by phone' }
const STATUS = {
  sent: { text: 'Sent', dot: 'bg-ok', cls: 'text-ok' },
  simulated: { text: 'Demo only', dot: 'bg-warn-dot', cls: 'text-warn' },
  failed: { text: 'Failed', dot: 'bg-bad', cls: 'text-bad' },
  queued: { text: 'Sending', dot: 'bg-line-strong', cls: 'text-ink-3' },
}
const when = (iso) => new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

function Row({ icon: Icon, title, body, checked, onChange, disabled, children }) {
  return (
    <div className="flex flex-col gap-4 border-t border-line px-5 py-5 first:border-t-0">
      <div className="flex items-start gap-4">
        <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-soft text-brand-deep"><Icon size={18} /></span>
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold">{title}</h3>
          <p className="mt-0.5 text-sm text-ink-2">{body}</p>
        </div>
        <Switch checked={checked} onChange={onChange} label={title} disabled={disabled} />
      </div>
      {children && <div className="sm:pl-14">{children}</div>}
    </div>
  )
}

// What the browser pop-up looks like, drawn on the page so it can be shown even before
// notifications are allowed (or when the system hides them).
function NotificationPreview({ time, doses, caption = true }) {
  return (
    <figure className="max-w-md">
      <div className="flex gap-3 rounded-2xl border border-line bg-white p-3.5 shadow-[0_8px_24px_rgb(13_27_26/0.12)]">
        <img src="/icon-192.png" alt="" className="size-10 shrink-0 rounded-[10px]" />
        <div className="min-w-0 flex-1 text-sm">
          <div className="flex items-baseline justify-between gap-2">
            <span className="text-xs font-medium uppercase tracking-wide text-ink-3">PillPal · now</span>
          </div>
          <p className="mt-0.5 font-semibold text-ink">💊 Time for your {time} medicine</p>
          {doses.map((d) => (
            <p key={d.id} className="text-ink-2">{d.medication_name} {d.dose}{d.instructions ? ` · ${d.instructions}` : ''}</p>
          ))}
          <p className="text-ink-3">Click to mark {doses.length > 1 ? 'them' : 'it'} as taken.</p>
        </div>
      </div>
      {caption && <figcaption className="mt-2 text-xs text-ink-3">Preview of the pop-up for your next dose. It stays on screen until you close it, and clicking it opens Today.</figcaption>}
    </figure>
  )
}

export default function Reminders() {
  const [data, setData] = useState(null)
  const [form, setForm] = useState({ phone: '', call_enabled: false, email_enabled: false })
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const [busy, setBusy] = useState(false)
  const [calling, setCalling] = useState(false)
  const [demoing, setDemoing] = useState(false)
  const [browserOn, setBrowserOn] = useState(browser.enabled())
  const [browserNote, setBrowserNote] = useState('')
  const [browserShown, setBrowserShown] = useState(false)
  const [inPage, setInPage] = useState(false)
  const [doses, setDoses] = useState([])
  // Phone verification: null = not started, otherwise { demoCode } while waiting for the code.
  const [verify, setVerify] = useState(null)
  const [code, setCode] = useState('')
  const [verifying, setVerifying] = useState(false)

  const apply = (d) => {
    setData(d)
    setForm({ phone: d.phone, call_enabled: d.call_enabled, email_enabled: d.email_enabled })
  }
  useEffect(() => { api('/api/reminders').then(apply).catch((e) => setError(e.message)) }, [])

  const dirty = data && (form.phone !== data.phone || form.call_enabled !== data.call_enabled || form.email_enabled !== data.email_enabled)

  async function save(e) {
    e?.preventDefault()
    setBusy(true)
    setError('')
    setSaved('')
    try {
      const d = await api('/api/reminders', { method: 'PUT', body: form })
      apply(d)
      setVerify(null)
      setSaved(d.call_enabled && d.phone_verified ? `Saved. We’ll call ${d.phone} when a dose is due.` : d.call_enabled ? 'Saved. One more step: verify your number below.' : 'Saved.')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function testCall() {
    setCalling(true)
    setError('')
    setSaved('')
    try {
      const n = await api('/api/reminders/test-call', { method: 'POST' })
      if (n.status === 'sent') setSaved(`Calling ${n.recipient} now. Your phone should ring in a few seconds.`)
      else if (n.status === 'simulated') setSaved('Demo mode: the test call was recorded below, but no phone rang.')
      else setError(n.detail || 'The call didn’t go through.')
      apply(await api('/api/reminders'))
    } catch (err) {
      setError(err.message)
    } finally {
      setCalling(false)
    }
  }

  // Demo: place a real reminder call now for the next dose, instead of waiting for its time.
  async function demoCall() {
    setDemoing(true)
    setError('')
    setSaved('')
    try {
      const n = await api('/api/reminders/demo-call', { method: 'POST' })
      if (n.status === 'sent') {
        setSaved(data.press_one_live
          ? `Calling ${n.recipient} now with your ${n.medication_name} reminder. Press 1 on the call to mark it as taken.`
          : `Calling ${n.recipient} now with your ${n.medication_name} reminder.`)
      } else if (n.status === 'simulated') setSaved('Demo mode: the reminder call was recorded below, but no phone rang.')
      else setError(n.detail || 'The call didn’t go through.')
      apply(await api('/api/reminders'))
    } catch (err) {
      setError(err.message)
    } finally {
      setDemoing(false)
    }
  }

  async function startVerify() {
    setVerifying(true)
    setError('')
    setSaved('')
    try {
      const r = await api('/api/reminders/verify', { method: 'POST' })
      if (r.status === 'failed') setError(r.detail || 'The call didn’t go through.')
      else {
        setCode('')
        setVerify({ demoCode: r.demo_code })
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setVerifying(false)
    }
  }

  async function confirmVerify(e) {
    e.preventDefault()
    setVerifying(true)
    setError('')
    try {
      apply(await api('/api/reminders/verify/confirm', { method: 'POST', body: { code } }))
      setVerify(null)
      setSaved('Your number is verified. Reminder calls will go to it.')
    } catch (err) {
      setError(err.message)
      if (err.status === 410 || err.status === 409) setVerify(null)
    } finally {
      setVerifying(false)
    }
  }

  async function toggleBrowser(on) {
    setBrowserNote('')
    if (!on) {
      browser.disable()
      return setBrowserOn(false)
    }
    const result = await browser.enable()
    setBrowserOn(result === 'granted')
    if (result === 'denied') setBrowserNote('Notifications are blocked for this site. Allow them in your browser’s site settings, then try again.')
    else if (result === 'unsupported') setBrowserNote('This browser can’t show notifications.')
  }

  useEffect(() => {
    api('/api/today').then((t) => setDoses(t.doses)).catch(() => {})
  }, [])
  const next = doses.find((d) => d.status === 'due') ?? doses.find((d) => d.status === 'upcoming') ?? doses[0]
  const nextGroup = next ? doses.filter((d) => d.local_time === next.local_time) : []

  // Demo: show the browser pop-up now for the next dose, instead of waiting for its time.
  async function demoNotification() {
    setBrowserNote('')
    setBrowserShown(false)
    try {
      const result = await browser.demo((await api('/api/today')).doses)
      if (result === 'shown') {
        setBrowserShown(true)
        // The same pop-up inside the page too, so the demo always shows something even if the
        // computer's settings hide notifications from the browser.
        setInPage(true)
        setTimeout(() => setInPage(false), 8000)
      }
      if (result === 'denied') setBrowserNote('Notifications are blocked for this site. Allow them in your browser’s site settings, then try again.')
      else if (result === 'empty') setBrowserNote('Add a medicine with a time first, so there’s something to remind you about.')
      else if (result === 'unsupported') setBrowserNote('This browser can’t show notifications.')
    } catch (err) {
      setBrowserNote(err.message)
    }
  }

  if (!data) return error ? <p className="notice notice-error" role="alert">{error}</p> : <p role="status" className="text-ink-3">Loading…</p>

  return (
    <>
      <header className="mb-8">
        <p className="eyebrow">Choose how PillPal reaches you</p>
        <h1 className="mt-1 text-[1.75rem] sm:text-[2rem]">Reminders</h1>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <form className="panel overflow-hidden" onSubmit={save} aria-label="Reminder settings">
          {(error || saved) && (
            <div className="px-5 pt-5">
              {error && <p className="notice notice-error" role="alert">{error}</p>}
              {saved && <p className="notice notice-info" role="status">{saved}</p>}
            </div>
          )}

          <div>
          <Row
            icon={PhoneCall}
            title="Phone call"
            body={data.press_one_live
              ? 'Your phone rings at each dose time and a voice tells you which medicine to take. Press 1 once you’ve taken it and PillPal marks it as taken.'
              : 'Your phone rings at each dose time and a voice tells you which medicine to take.'}
            checked={form.call_enabled}
            onChange={(on) => setForm({ ...form, call_enabled: on })}
          >
            <div className="flex flex-col gap-3">
              <label className="field max-w-sm">
                Your phone number
                <input
                  type="tel" inputMode="tel" autoComplete="tel" maxLength={30} placeholder="(415) 555-0123"
                  value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })}
                />
                <span className="hint">A US or Canadian number, typed as 10 digits.</span>
              </label>
              {data.phone && !dirty && !data.phone_verified && !verify && (
                <div className="notice notice-warn flex flex-wrap items-center gap-3">
                  <span className="min-w-0 flex-1">Reminder calls won’t start until you verify this number. We’ll call it and read you a 6-digit code.</span>
                  <button type="button" className="btn btn-sm btn-primary" onClick={startVerify} disabled={verifying}>
                    {verifying ? 'Calling…' : 'Verify this number'}
                  </button>
                </div>
              )}
              {verify && !data.phone_verified && (
                <div className="flex flex-col gap-3 rounded-[10px] border border-line-strong p-4">
                  <p className="text-sm text-ink-2">
                    {verify.demoCode
                      ? <>Demo mode: no phone can ring, so here is your code: <strong className="tabular-nums text-ink">{verify.demoCode}</strong></>
                      : <>We’re calling {data.phone} now. Type the 6-digit code you hear. It works for 10 minutes.</>}
                  </p>
                  <div className="flex flex-wrap items-end gap-2">
                    <label className="field w-40">
                      Code
                      <input
                        inputMode="numeric" autoComplete="one-time-code" maxLength={6} pattern="[0-9]{6}" placeholder="123456"
                        value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
                        onKeyDown={(e) => e.key === 'Enter' && code.length === 6 && confirmVerify(e)}
                      />
                    </label>
                    <button type="button" className="btn btn-primary" onClick={confirmVerify} disabled={verifying || code.length !== 6}>Confirm</button>
                    <button type="button" className="btn btn-ghost" onClick={startVerify} disabled={verifying}>Call again</button>
                  </div>
                </div>
              )}
              {data.phone && !dirty && data.phone_verified && (
                <div className="flex flex-wrap items-center gap-3">
                  <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-ok"><ShieldCheck aria-hidden size={16} /> Verified</span>
                  <button type="button" className="btn btn-sm btn-secondary" onClick={testCall} disabled={calling}>
                    <PhoneCall aria-hidden size={15} /> {calling ? 'Calling…' : 'Call me now to test'}
                  </button>
                  <button type="button" className="btn btn-sm btn-primary" onClick={demoCall} disabled={demoing} title="Calls you right now with the reminder for your next dose today">
                    <Play aria-hidden size={15} /> {demoing ? 'Calling…' : 'Demo'}
                  </button>
                </div>
              )}
              {dirty && data.phone !== form.phone && <span className="hint">Save first, then verify the new number.</span>}
              <p className="hint">The call says your medicine names out loud, and may leave them on voicemail. Only use a phone that’s yours.</p>
              {!data.calls_live && (
                <p className="notice notice-warn">
                  Demo mode: calling isn’t connected on this server yet, so reminders are recorded on this page but your phone won’t ring.
                </p>
              )}
            </div>
          </Row>

          <Row
            icon={Mail}
            title="Email"
            body={data.email ? `An email to ${data.email} at each dose time.` : 'Your account has no email address.'}
            checked={form.email_enabled}
            onChange={(on) => setForm({ ...form, email_enabled: on })}
            disabled={!data.email}
          >
          </Row>

          <Row
            icon={Bell}
            title="Notification on this device"
            body="A pop-up from your browser when a dose is due. Works while PillPal is open in a tab."
            checked={browserOn}
            onChange={toggleBrowser}
            disabled={!browser.supported()}
          >
            {browser.needsHomeScreen() && (
              <p className="notice notice-warn">On iPhone and iPad, notifications only work in PillPal added to your Home Screen: tap Share, then Add to Home Screen, and open PillPal from there. Phone calls work on any phone.</p>
            )}
            {browser.supported() && (
              <div className="flex flex-col gap-4">
                {next && <NotificationPreview time={next.local_time} doses={nextGroup} />}
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" className="btn btn-sm btn-primary" onClick={demoNotification} title="Shows the pop-up right now for your next dose today">
                    <Play aria-hidden size={15} /> Demo
                  </button>
                  <span className="text-sm text-ink-3" role="status">
                    {browserShown ? 'Sent. Look at the top-right corner of your screen.' : 'Shows the real pop-up now for your next dose.'}
                  </span>
                </div>
                {browserShown && (
                  <p className="text-sm text-ink-3">
                    Nothing appeared? The computer may be hiding it. On a Mac, open System Settings, then Notifications, choose your browser (for example Google Chrome) and turn on Allow notifications, and make sure Focus or Do Not Disturb is off. On Windows, check Settings, then System, then Notifications.
                  </p>
                )}
                {inPage && next && (
                  <div className="fixed right-4 top-20 z-50 w-[min(24rem,calc(100vw-2rem))] animate-[slidein_.25s_ease-out]" role="status" aria-live="polite">
                    <NotificationPreview time={next.local_time} doses={nextGroup} caption={false} />
                  </div>
                )}
              </div>
            )}
            {browserNote && <p className="notice notice-warn">{browserNote}</p>}
          </Row>
          </div>

          <div className="flex items-center justify-end gap-3 border-t border-line bg-canvas px-5 py-4">
            {dirty && <span className="text-sm text-ink-3">You have unsaved changes</span>}
            <button className="btn btn-primary" disabled={busy || !dirty}>{busy ? 'Saving…' : 'Save reminders'}</button>
          </div>
        </form>

        <section className="panel overflow-hidden lg:sticky lg:top-24" aria-labelledby="log-title">
          <div className="panel-head"><h2 id="log-title" className="panel-title">Recent activity</h2></div>
          {data.recent.length === 0 ? (
            <p className="px-5 py-4 text-sm text-ink-3">Calls and emails PillPal sends will be listed here.</p>
          ) : (
            <ul className="divide-y divide-line">
              {data.recent.map((n) => {
                const s = n.kind === 'pressed' ? { text: 'Taken', dot: 'bg-ok', cls: 'text-ok' } : STATUS[n.status] ?? STATUS.queued
                return (
                  <li key={n.id} className="px-5 py-3">
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="truncate text-sm font-semibold">{KIND[n.kind] ?? n.kind}{n.medication_name && `: ${n.medication_name}`}</span>
                      <span className={`inline-flex shrink-0 items-center gap-1.5 text-xs font-semibold ${s.cls}`}><span className={`dot ${s.dot}`} /> {s.text}</span>
                    </div>
                    <p className="truncate text-xs text-ink-3">{n.kind === 'pressed' ? 'You pressed 1 on the call' : `${n.channel === 'call' ? 'Call to' : 'Email to'} ${n.recipient}`} · {when(n.created_at)}</p>
                    {n.status === 'failed' && n.detail && <p className="mt-1 text-xs text-bad">{n.detail}</p>}
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      </div>
    </>
  )
}
