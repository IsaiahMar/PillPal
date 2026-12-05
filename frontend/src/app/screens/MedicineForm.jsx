import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, Plus, ScanLine, X } from 'lucide-react'
import { api } from '../../lib/api'
import { capsuleFor } from '../../lib/colors'
import { formatDays, formatTime, joinWords } from '../../lib/format'
import { go } from '../../lib/nav'
import CapsuleDot from '../../components/CapsuleDot'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const EMPTY = { name: '', dose: '', instructions: '', pills_remaining: 30, pills_per_dose: 1, times: ['08:00'], days_of_week: '0123456' }

// The form is a real sequence, so the sections are numbered.
function Section({ n, title, children }) {
  return (
    <fieldset className="grid gap-4 border-t border-line px-6 py-6 first:border-t-0 sm:grid-cols-[11rem_1fr] sm:gap-8">
      <legend className="sr-only">{title}</legend>
      <div aria-hidden="true" className="flex items-baseline gap-2 sm:flex-col sm:gap-1">
        <span className="text-sm font-semibold text-brand tabular-nums">Step {n}</span>
        <span className="font-semibold">{title}</span>
      </div>
      <div className="flex flex-col gap-4">{children}</div>
    </fieldset>
  )
}

function Preview({ form, colors }) {
  const perDay = Number(form.pills_per_dose || 0) * form.times.length * (form.days_of_week.length / 7)
  const days = perDay > 0 ? Math.floor(Number(form.pills_remaining || 0) / perDay) : null
  return (
    <section className="panel" aria-label="Preview">
      <div className="panel-head"><h2 className="panel-title">Preview</h2></div>
      <div className="flex flex-col gap-4 p-5">
        <div className="flex items-center gap-3">
          <CapsuleDot colors={colors} size={1.3} />
          <div className="min-w-0">
            <p className="truncate text-lg font-semibold">{form.name || 'Medicine name'}</p>
            <p className="text-sm text-ink-3">{form.dose || 'Strength'}</p>
          </div>
        </div>
        <dl className="grid grid-cols-[5.5rem_1fr] gap-y-2 text-sm">
          <dt className="text-ink-3">Times</dt>
          <dd className="font-semibold tabular-nums">{joinWords(form.times.filter(Boolean).map(formatTime)) || '–'}</dd>
          <dt className="text-ink-3">Days</dt>
          <dd>{form.days_of_week ? formatDays(form.days_of_week) : 'none picked'}</dd>
          <dt className="text-ink-3">Supply</dt>
          <dd className={days !== null && days <= 7 ? 'font-semibold text-warn' : ''}>
            {form.pills_remaining || 0} pills{days !== null && `, ~${days} days`}
          </dd>
        </dl>
      </div>
    </section>
  )
}

const FIELD_NAMES = { name: 'name', dose: 'strength', instructions: 'instructions', pills_remaining: 'pill count', pills_per_dose: 'pills each time', times: 'times' }

// Reads a photo of a prescription label and pre-fills the form. The photo is read on this device
// (it is never uploaded); only the text that was found is sent to PillPal to be sorted into fields.
function LabelScan({ onDraft }) {
  const input = useRef(null)
  const [state, setState] = useState({ step: 'idle' })

  async function scan(file) {
    if (!file) return
    setState({ step: 'reading', progress: 0 })
    try {
      const { createWorker } = await import('tesseract.js')
      const worker = await createWorker('eng', 1, {
        logger: (m) => m.status === 'recognizing text' && setState({ step: 'reading', progress: m.progress }),
      })
      const { data } = await worker.recognize(file)
      await worker.terminate()
      const draft = await api('/api/medications/parse-label', { method: 'POST', body: { text: data.text.slice(0, 6000) } })
      if (draft.found.length === 0) return setState({ step: 'nothing' })
      onDraft(draft)
      setState({ step: 'done', found: draft.found })
    } catch (err) {
      setState({ step: 'error', message: err?.status ? err.message : 'We couldn’t read that photo. Check your connection and try again, or type the details in.' })
    } finally {
      if (input.current) input.current.value = ''
    }
  }

  const reading = state.step === 'reading'
  return (
    <section className="panel mb-6 flex flex-col gap-3 p-5" aria-labelledby="scan-title">
      <div className="flex flex-wrap items-center gap-4">
        <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-soft text-brand-deep"><ScanLine size={18} /></span>
        <div className="min-w-0 flex-1">
          <h2 id="scan-title" className="panel-title">Have the bottle? Scan the label</h2>
          <p className="text-sm text-ink-2">Take a clear photo of the pharmacy label and we’ll fill in what we can read.</p>
        </div>
        <input ref={input} type="file" accept="image/*" capture="environment" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={(e) => scan(e.target.files?.[0])} />
        <button type="button" className="btn btn-secondary" disabled={reading} onClick={() => input.current?.click()}>
          {reading ? `Reading… ${Math.round((state.progress ?? 0) * 100)}%` : state.step === 'idle' ? 'Scan a label' : 'Scan another photo'}
        </button>
      </div>
      <div aria-live="polite" className="empty:hidden">
        {state.step === 'done' && (
          <p className="notice notice-warn">
            We filled in the {joinWords(state.found.map((f) => FIELD_NAMES[f]))}. Scanning makes mistakes: check every field against the bottle before you save.
          </p>
        )}
        {state.step === 'nothing' && <p className="notice notice-warn">We couldn’t find medicine details in that photo. Try again with better light and the label flat, or type them in below.</p>}
        {state.step === 'error' && <p className="notice notice-error">{state.message}</p>}
      </div>
    </section>
  )
}

export default function MedicineForm() {
  const id = new URLSearchParams(window.location.search).get('id')
  const editing = Boolean(id)
  const [form, setForm] = useState(editing ? null : EMPTY)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (editing) api(`/api/medications/${id}`).then(setForm).catch((e) => setError(e.message))
  }, [editing, id])

  if (!form) return error ? <p className="notice notice-error" role="alert">{error}</p> : <p role="status" className="text-ink-3">Loading…</p>

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const setTime = (i, value) => setForm({ ...form, times: form.times.map((t, j) => (j === i ? value : t)) })
  const everyDay = form.days_of_week.length === 7

  function toggleDay(d) {
    const s = String(d)
    const days = form.days_of_week.includes(s) ? form.days_of_week.replace(s, '') : [...form.days_of_week, s].sort().join('')
    setForm({ ...form, days_of_week: days })
  }

  async function submit(e) {
    e.preventDefault()
    if (!form.days_of_week) return setError('Pick at least one day.')
    setBusy(true)
    setError('')
    try {
      await api(editing ? `/api/medications/${id}` : '/api/medications', {
        method: editing ? 'PUT' : 'POST',
        body: { ...form, pills_remaining: Number(form.pills_remaining), pills_per_dose: Number(form.pills_per_dose) },
      })
      go(editing ? '/medicines' : '/today')
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  // Only overwrite the fields the scan actually found.
  const applyDraft = (draft) =>
    setForm((f) => ({
      ...f,
      name: draft.name || f.name,
      dose: draft.dose || f.dose,
      instructions: draft.instructions || f.instructions,
      pills_remaining: draft.pills_remaining ?? f.pills_remaining,
      pills_per_dose: draft.pills_per_dose ?? f.pills_per_dose,
      times: draft.times.length ? draft.times : f.times,
    }))

  const chip = (on) =>
    `flex h-10 cursor-pointer items-center justify-center rounded-[10px] border px-3 text-sm font-semibold transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand ${
      on ? 'border-brand bg-brand text-white' : 'border-line-strong bg-surface text-ink hover:border-ink-3'
    }`

  return (
    <>
      <a href="/medicines" className="btn btn-sm btn-ghost -ml-3 mb-3"><ChevronLeft aria-hidden size={16} /> Medicines</a>
      <h1 className="mb-8 text-[1.75rem] sm:text-[2rem]">{editing ? `Edit ${form.name}` : 'Add a medicine'}</h1>

      {!editing && <LabelScan onDraft={applyDraft} />}

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <form className="panel overflow-hidden" onSubmit={submit}>
          {error && <p className="notice notice-error m-6 mb-0" role="alert">{error}</p>}

          <Section n={1} title="What is it?">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="field">Medicine name<input required maxLength={120} value={form.name} onChange={set('name')} placeholder="Lisinopril" /></label>
              <label className="field">Strength<input required maxLength={60} value={form.dose} onChange={set('dose')} placeholder="10 mg" /></label>
            </div>
            <label className="field">
              <span>Instructions <span className="hint">(optional)</span></span>
              <input maxLength={255} value={form.instructions} onChange={set('instructions')} placeholder="Take with food" />
            </label>
          </Section>

          <Section n={2} title="When">
            <div className="flex flex-col gap-3">
              {form.times.map((t, i) => (
                <div className="flex items-end gap-2" key={i}>
                  <label className="field flex-1">
                    {form.times.length > 1 ? `Time ${i + 1}` : 'Time'}
                    <input type="time" required value={t} onChange={(e) => setTime(i, e.target.value)} />
                  </label>
                  {form.times.length > 1 && (
                    <button type="button" aria-label={`Remove time ${i + 1}`} className="btn btn-secondary w-11 px-0"
                      onClick={() => setForm({ ...form, times: form.times.filter((_, j) => j !== i) })}>
                      <X aria-hidden size={16} />
                    </button>
                  )}
                </div>
              ))}
              {form.times.length < 8 && (
                <button type="button" className="link inline-flex items-center gap-1 self-start text-sm"
                  onClick={() => setForm({ ...form, times: [...form.times, '20:00'] })}>
                  <Plus aria-hidden size={16} /> Add another time
                </button>
              )}
            </div>
            <div role="group" aria-label="Days" className="flex flex-col gap-2">
              <span className="text-sm font-semibold">Days</span>
              <div className="flex flex-wrap gap-2">
                <label className={chip(everyDay)}>
                  <input type="checkbox" className="sr-only" checked={everyDay}
                    onChange={() => setForm({ ...form, days_of_week: everyDay ? '' : '0123456' })} />
                  Every day
                </label>
                {!everyDay &&
                  DAYS.map((name, d) => (
                    <label key={d} className={chip(form.days_of_week.includes(String(d)))}>
                      <input type="checkbox" className="sr-only" checked={form.days_of_week.includes(String(d))} onChange={() => toggleDay(d)} />
                      {name}
                    </label>
                  ))}
              </div>
            </div>
          </Section>

          <Section n={3} title="How many">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="field">Pills each time
                <input type="number" inputMode="numeric" min={1} max={20} required value={form.pills_per_dose} onChange={set('pills_per_dose')} />
              </label>
              <label className="field">Pills you have now
                <input type="number" inputMode="numeric" min={0} max={10000} required value={form.pills_remaining} onChange={set('pills_remaining')} />
              </label>
            </div>
          </Section>

          <div className="flex items-center justify-end gap-2 border-t border-line bg-canvas px-6 py-4">
            <a href="/medicines" className="btn btn-ghost">Cancel</a>
            <button className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : editing ? 'Save changes' : 'Add medicine'}</button>
          </div>
        </form>

        <aside className="lg:sticky lg:top-24">
          <Preview form={form} colors={editing ? capsuleFor(Number(id)) : { a: '#0f766e', b: '#f4f4f2' }} />
        </aside>
      </div>
    </>
  )
}
