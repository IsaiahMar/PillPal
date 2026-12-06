import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/AuthContext'

function Thread({ id, refresh }) {
  const [thread, setThread] = useState(null)
  const [body, setBody] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [version, setVersion] = useState(0)
  useEffect(() => {
    let live = true
    async function load() {
      if (document.hidden) return
      try {
        const t = await api(`/api/conversations/${id}`)
        if (!live) return
        setThread(t); setError('')
        const last = t.messages.at(-1)
        if (last) await api(`/api/conversations/${id}/read`, { method: 'POST', body: { through_id: last.id } })
        if (live) refresh()
      } catch (e) { if (live) { setThread(null); setError(e.message) } }
    }
    load()
    const timer = setInterval(load, 15000)
    return () => { live = false; clearInterval(timer) }
  }, [id, version])
  async function send(e) {
    e.preventDefault(); setBusy(true); setError('')
    try {
      await api(`/api/conversations/${id}/reply`, { method: 'POST', body: { body } })
      setBody(''); setVersion(v => v + 1)
    } catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }
  return <section className="panel p-5 space-y-4">
    {error && <p role="alert" className="notice notice-error">{error}</p>}
    {!thread && !error && <p role="status">Loading conversation…</p>}
    {thread && <><h2 className="text-xl">{thread.subject}</h2>
      <ol className="space-y-4">{thread.messages.map(m => <li key={m.id} className="border-b border-line pb-3">
        <p className="font-semibold">{m.sender_name} <time className="text-sm font-normal text-ink-3">{new Date(m.created_at).toLocaleString()}</time></p>
        <p className="whitespace-pre-wrap break-words">{m.body}</p>
      </li>)}</ol>
      <form onSubmit={send} className="space-y-3"><label className="field">Reply<textarea required maxLength={4000} value={body} onChange={e => setBody(e.target.value)} /></label>
      <button disabled={busy || !body.trim()} className="btn btn-primary">{busy ? 'Sending…' : 'Send reply'}</button></form></>}
  </section>
}

export default function Messages() {
  const { profile } = useAuth()
  const [list, setList] = useState([])
  const [selected, setSelected] = useState(null)
  const [doctors, setDoctors] = useState([])
  const [meds, setMeds] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [doctor, setDoctor] = useState('')
  const [med, setMed] = useState('')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  async function refresh() {
    try { const rows = await api('/api/conversations'); setList(rows); setLoaded(true); setError(''); setSelected(id => rows.some(r => r.id === id) ? id : null) }
    catch (e) { setError(e.message) }
  }
  useEffect(() => {
    refresh()
    if (profile.role === 'patient') Promise.all([api('/api/doctors'), api('/api/medications')]).then(([d,m]) => { setDoctors(d); setMeds(m); setDoctor(d[0]?.id ?? '') }).catch(e => setError(e.message))
    const timer = setInterval(() => { if (!document.hidden) refresh() }, 15000)
    return () => clearInterval(timer)
  }, [])
  async function start(e) {
    e.preventDefault(); setBusy(true); setError('')
    try {
      const c = await api('/api/conversations', { method:'POST', body:{doctor_id:doctor, medication_id:med ? Number(med) : null, subject, body} })
      setSubject(''); setBody(''); await refresh(); setSelected(c.id)
    } catch(e) { setError(e.message) } finally { setBusy(false) }
  }
  return <div className="space-y-6"><h1 className="text-3xl">Messages</h1>
    <p className="text-ink-3">Questions for your care team. Messages are not monitored for emergencies.</p>
    {error && <p role="alert" className="notice notice-error">{error} <button className="link" onClick={refresh}>Retry</button></p>}
    {profile.role === 'patient' && <details className="panel p-5"><summary className="font-semibold cursor-pointer">Ask your doctor a question</summary>
      {doctors.length === 0 ? <p className="mt-4">Add a doctor in <a className="link" href="/doctors">My doctors</a> to start messaging.</p> :
      <form onSubmit={start} className="mt-4 space-y-3">
        <label className="field">Doctor<select required value={doctor} onChange={e=>setDoctor(e.target.value)}>{doctors.map(d=><option key={d.id} value={d.id}>{d.full_name}</option>)}</select></label>
        <label className="field">Regarding<select value={med} onChange={e=>setMed(e.target.value)}><option value="">General question</option>{meds.map(m=><option key={m.id} value={m.id}>{m.name} — {m.dose}</option>)}</select></label>
        <label className="field">Subject<input required maxLength={120} value={subject} onChange={e=>setSubject(e.target.value)} /></label>
        <label className="field">Question<textarea required maxLength={4000} value={body} onChange={e=>setBody(e.target.value)} /></label>
        <button disabled={busy || !subject.trim() || !body.trim()} className="btn btn-primary">{busy ? 'Sending…' : 'Send question'}</button>
      </form>}
    </details>}
    <div className="grid gap-6 md:grid-cols-[18rem_1fr]"><section className="panel p-4 space-y-2" aria-label="Conversations">
      {!loaded ? <p role="status">Loading…</p> : list.length === 0 && <p>No conversations yet.</p>}
      {list.map(c=><button key={c.id} onClick={()=>setSelected(c.id)} aria-pressed={selected===c.id} className={`w-full p-3 text-left border border-line ${selected===c.id?'bg-brand-soft':''}`}>
        <span className="block font-semibold">{c.subject}</span><span className="block text-sm">{c.person} · {c.medication || 'General question'}</span>{c.unread>0 && <span className="font-bold text-brand">{c.unread} unread</span>}
      </button>)}
    </section>{selected ? <Thread key={selected} id={selected} refresh={refresh} /> : <p>Select a conversation to read and reply.</p>}</div>
  </div>
}
