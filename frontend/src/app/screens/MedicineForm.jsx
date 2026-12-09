import { useEffect, useRef, useState } from 'react'
import { Camera, ChevronLeft, Flashlight, FlashlightOff, ImageUp, Plus, ScanLine, X } from 'lucide-react'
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

const CAMERA_ERRORS = {
  NotAllowedError: 'Camera access was blocked. Allow the camera in your browser’s site settings, or choose a photo instead.',
  NotFoundError: 'We couldn’t find a camera on this device. Choose a photo instead.',
  NotReadableError: 'Another app is using the camera. Close it and try again, or choose a photo instead.',
}

// A live camera view: full screen on phones, a card on larger screens. Frame the label, take
// the photo, then use it or retake. Nothing leaves the device here; the photo goes back as a Blob.
function CameraDialog({ open, onClose, onPhoto, onChooseFile }) {
  const dialog = useRef(null)
  const video = useRef(null)
  const stream = useRef(null)
  const [shot, setShot] = useState(null) // { blob, url }
  const [status, setStatus] = useState('starting') // starting | live | error
  const [message, setMessage] = useState('')
  const [torch, setTorch] = useState({ supported: false, on: false })

  function stopCamera() {
    stream.current?.getTracks().forEach((t) => t.stop())
    stream.current = null
    setTorch({ supported: false, on: false })
  }

  async function startCamera() {
    setStatus('starting')
    if (!navigator.mediaDevices?.getUserMedia) {
      setMessage(window.isSecureContext
        ? 'This browser can’t open the camera. Choose a photo instead.'
        : 'The camera only works on a secure (https) page. Choose a photo instead.')
      return setStatus('error')
    }
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      })
      if (!dialog.current?.open) return stopCamera() // closed while we were asking for permission
      video.current.srcObject = stream.current
      await video.current.play().catch(() => {})
      const track = stream.current.getVideoTracks()[0]
      setTorch({ supported: Boolean(track?.getCapabilities?.().torch), on: false })
      setStatus('live')
    } catch (err) {
      setMessage(CAMERA_ERRORS[err?.name] ?? 'We couldn’t start the camera. Choose a photo instead.')
      setStatus('error')
    }
  }

  async function toggleTorch() {
    const track = stream.current?.getVideoTracks()[0]
    if (!track) return
    const on = !torch.on
    try {
      await track.applyConstraints({ advanced: [{ torch: on }] })
      setTorch({ supported: true, on })
    } catch {
      setTorch({ supported: false, on: false })
    }
  }

  useEffect(() => {
    const d = dialog.current
    if (!open) {
      if (d.open) d.close()
      return
    }
    d.showModal()
    startCamera()
    const root = document.documentElement
    const overflow = root.style.overflow
    root.style.overflow = 'hidden' // stop the page behind from scrolling on phones
    return () => {
      root.style.overflow = overflow
      stopCamera()
    }
  }, [open])

  useEffect(() => () => shot && URL.revokeObjectURL(shot.url), [shot])

  function takePhoto() {
    const v = video.current
    const canvas = document.createElement('canvas')
    canvas.width = v.videoWidth
    canvas.height = v.videoHeight
    canvas.getContext('2d').drawImage(v, 0, 0)
    canvas.toBlob((blob) => {
      if (!blob) return
      stopCamera()
      setShot({ blob, url: URL.createObjectURL(blob) })
    }, 'image/jpeg', 0.92)
  }

  function retake() {
    setShot(null)
    startCamera()
  }

  function close() {
    stopCamera()
    setShot(null)
    onClose()
  }

  const chooseFile = () => { close(); onChooseFile() }
  const live = status === 'live'

  return (
    <dialog ref={dialog} onCancel={(e) => { e.preventDefault(); close() }} aria-labelledby="camera-title"
      className="fixed inset-0 m-0 h-dvh max-h-none w-screen max-w-none overflow-hidden bg-black p-0 text-white backdrop:bg-ink/60
        sm:m-auto sm:h-auto sm:max-h-[calc(100dvh-2rem)] sm:w-[min(40rem,calc(100vw-2rem))] sm:rounded-[var(--radius-panel)] sm:border sm:border-line sm:bg-surface sm:text-ink">
      <div className="flex h-full flex-col sm:h-auto">
        <div className="flex items-center justify-between gap-4 px-4 pb-2 pt-[max(env(safe-area-inset-top),0.75rem)] sm:border-b sm:border-line sm:px-5 sm:py-3">
          <h2 id="camera-title" className="panel-title text-white sm:text-ink">{shot ? 'Can you read the label?' : 'Photograph the label'}</h2>
          <button type="button" className="btn btn-ghost w-11 px-0 text-white hover:bg-white/10 hover:text-white sm:h-9 sm:w-9 sm:text-ink-2 sm:hover:bg-stage sm:hover:text-ink"
            aria-label="Close camera" onClick={close}><X size={20} /></button>
        </div>

        <div className="relative min-h-0 flex-1 bg-black sm:mx-5 sm:mt-5 sm:aspect-[4/3] sm:max-h-[55vh] sm:flex-none sm:overflow-hidden sm:rounded-xl">
          <video ref={video} playsInline muted aria-label="Camera preview" hidden={Boolean(shot)} className="size-full object-cover" />
          {shot ? (
            <img src={shot.url} alt="The photo you just took" className="size-full object-contain" />
          ) : (
            <>
              {live && <div aria-hidden className="pointer-events-none absolute inset-x-[6%] top-1/2 h-[45%] -translate-y-1/2 rounded-lg border-2 border-dashed border-white/90 shadow-[0_0_0_1px_rgb(0_0_0/0.35),0_0_0_100vmax_rgb(0_0_0/0.3)]" />}
              {status === 'starting' && <p role="status" className="absolute inset-0 grid place-items-center text-sm text-white/80">Starting the camera…</p>}
              {status === 'error' && <p role="alert" className="absolute inset-0 grid place-items-center px-8 text-center text-base text-white sm:text-sm">{message}</p>}
            </>
          )}
        </div>

        <p className="px-5 pt-3 text-center text-sm text-white/80 sm:text-left sm:text-ink-2">
          {shot ? 'If the words look blurry or cut off, retake it.' : 'Lay the bottle on its side in good light and fit the label inside the box.'}
        </p>

        <div className="px-5 pb-[max(env(safe-area-inset-bottom),1rem)] pt-4 sm:pb-5">
          {shot ? (
            <div className="flex gap-3 sm:justify-end">
              <button type="button" className="btn btn-secondary btn-lg flex-1 sm:h-11 sm:flex-none sm:px-5 sm:text-sm" onClick={retake}>Retake</button>
              <button type="button" className="btn btn-primary btn-lg flex-1 sm:h-11 sm:flex-none sm:px-5 sm:text-sm" onClick={() => { const b = shot.blob; close(); onPhoto(b) }}>Use this photo</button>
            </div>
          ) : (
            <>
              {/* Phones: thumb-sized shutter in the middle, photo library on the left, flashlight on the right. */}
              <div className="grid grid-cols-[1fr_auto_1fr] items-center sm:hidden">
                <button type="button" onClick={chooseFile} aria-label="Choose a photo instead"
                  className="grid size-12 place-items-center justify-self-start rounded-full bg-white/15 text-white active:bg-white/25"><ImageUp size={22} /></button>
                <button type="button" onClick={takePhoto} disabled={!live} aria-label="Take photo"
                  className="grid size-[4.5rem] place-items-center rounded-full border-4 border-white disabled:opacity-40">
                  <span className="size-14 rounded-full bg-white transition-transform active:scale-90" />
                </button>
                {torch.supported ? (
                  <button type="button" onClick={toggleTorch} aria-label={torch.on ? 'Turn flashlight off' : 'Turn flashlight on'} aria-pressed={torch.on}
                    className={`grid size-12 place-items-center justify-self-end rounded-full ${torch.on ? 'bg-white text-ink' : 'bg-white/15 text-white'}`}>
                    {torch.on ? <Flashlight size={22} /> : <FlashlightOff size={22} />}
                  </button>
                ) : <span />}
              </div>
              {/* Larger screens */}
              <div className="hidden flex-wrap justify-end gap-3 sm:flex">
                <button type="button" className="btn btn-secondary" onClick={chooseFile}>Choose a photo instead</button>
                <button type="button" className="btn btn-primary" disabled={!live} onClick={takePhoto}><Camera size={18} /> Take photo</button>
              </div>
            </>
          )}
        </div>
      </div>
    </dialog>
  )
}

const FIELD_NAMES = { name: 'name', dose: 'strength', instructions: 'instructions', pills_remaining: 'pill count', pills_per_dose: 'pills each time', times: 'times' }

// Phone photos can be 12+ megapixels, which makes reading slow and can run a phone out of memory.
// Scale down to at most 2000px on the long side (enough for label text) and apply the photo's rotation.
async function shrink(file, max = 2000) {
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, max / Math.max(bitmap.width, bitmap.height))
    if (scale === 1) { bitmap.close(); return file }
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bitmap.width * scale)
    canvas.height = Math.round(bitmap.height * scale)
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    bitmap.close()
    return await new Promise((resolve) => canvas.toBlob((b) => resolve(b ?? file), 'image/jpeg', 0.9))
  } catch {
    return file // e.g. HEIC on a browser that can't decode it: let the reader try the original
  }
}

function toBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '')
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(blob)
  })
}

// Reads a photo of a prescription label and pre-fills the form. There are two readers:
// - on this device (tesseract.js): the photo never leaves the device, only the text found is
//   sent to PillPal to be sorted into fields;
// - on the server (Google Gemini), when the server has it set up: the photo is sent to be read,
//   which copes much better with curved bottles and poor light. PillPal doesn't keep the photo.
// The screen says which one is in use before a photo is taken.
function LabelScan({ onDraft }) {
  const input = useRef(null)
  const [state, setState] = useState({ step: 'idle' })
  const [cameraOpen, setCameraOpen] = useState(false)
  const [photoReader, setPhotoReader] = useState(false)

  useEffect(() => {
    api('/api/medications/label-reader').then((r) => setPhotoReader(Boolean(r.photo_reader))).catch(() => {})
  }, [])

  async function readOnDevice(file) {
    const { createWorker } = await import('tesseract.js')
    const worker = await createWorker('eng', 1, {
      logger: (m) => m.status === 'recognizing text' && setState({ step: 'reading', progress: m.progress }),
    })
    const { data } = await worker.recognize(await shrink(file))
    await worker.terminate()
    return api('/api/medications/parse-label', { method: 'POST', body: { text: data.text.slice(0, 6000) } })
  }

  async function readOnServer(file) {
    // Phone photos are shrunk to a JPEG small enough to send. A photo the server can't take
    // (too large, or a format it doesn't read) is refused, and is then read on this device.
    const photo = await shrink(file, 1600)
    const mime = ['image/jpeg', 'image/png', 'image/webp'].includes(photo.type) ? photo.type : 'image/jpeg'
    return api('/api/medications/scan-label', { method: 'POST', body: { image_base64: await toBase64(photo), mime_type: mime } })
  }

  async function scan(file) {
    if (!file) return
    setState({ step: 'reading', progress: photoReader ? null : 0 })
    try {
      let draft
      if (photoReader) {
        try {
          draft = await readOnServer(file)
        } catch (err) {
          if (err?.status === 401) throw err
          draft = await readOnDevice(file) // the photo reader is down or refused it: read it here instead
        }
      } else {
        draft = await readOnDevice(file)
      }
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
          <p className="hint mt-1">
            {photoReader
              ? 'The photo is sent to Google’s Gemini to be read. PillPal doesn’t keep it.'
              : 'The photo is read on this device and never leaves it.'}
          </p>
        </div>
        <input ref={input} type="file" accept="image/*" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={(e) => scan(e.target.files?.[0])} />
        <div className="grid w-full gap-2 sm:flex sm:w-auto">
          <button type="button" className="btn btn-primary" disabled={reading} onClick={() => setCameraOpen(true)}>
            <Camera size={18} />
            {reading ? (state.progress == null ? 'Reading…' : `Reading… ${Math.round(state.progress * 100)}%`) : state.step === 'idle' ? 'Open camera' : 'Take another photo'}
          </button>
          <button type="button" className="btn btn-secondary" disabled={reading} onClick={() => input.current?.click()}>
            <ImageUp size={18} /> Choose a photo
          </button>
        </div>
      </div>
      <CameraDialog open={cameraOpen} onClose={() => setCameraOpen(false)} onPhoto={scan} onChooseFile={() => input.current?.click()} />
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
