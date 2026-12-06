import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
export default function DoctorFollowUp({ id }) {
  const [data,setData]=useState(null), [body,setBody]=useState(''), [date,setDate]=useState(''), [error,setError]=useState(''), [busy,setBusy]=useState(false), [notice,setNotice]=useState('')
  const base=`/api/doctor/patients/${encodeURIComponent(id)}`
  async function load() { const d=await api(`${base}/follow-up`); setData(d); setDate(d.follow_up || '') }
  useEffect(()=>{load().catch(e=>setError(e.message))},[id])
  async function save(e,kind) {
    e.preventDefault(); setBusy(true); setError(''); setNotice('')
    try {
      await api(`${base}/${kind}`, {method:kind==='notes'?'POST':'PUT',body:kind==='notes'?{body}:{follow_up:date||null}})
      if(kind==='notes') setBody('')
      await load(); setNotice(kind==='notes'?'Note saved.':'Review saved.')
    } catch(e){setError(e.message)} finally{setBusy(false)}
  }
  return <section className="panel p-5 space-y-4"><h2 className="text-xl">Doctor follow-up</h2>
    {error && <p role="alert" className="notice notice-error">{error}</p>}{notice && <p role="status">{notice}</p>}
    {data && <><p>{data.reviewed_at ? `Reviewed ${new Date(data.reviewed_at).toLocaleString()}` : 'Not reviewed yet'}</p>
    <form onSubmit={e=>save(e,'review')} className="space-y-3"><label className="field">Follow-up date (optional)<input type="date" value={date} onChange={e=>setDate(e.target.value)} /></label><p className="text-sm text-ink-3">Saved for your reference; this does not send a reminder or change dose records.</p><button disabled={busy} className="btn btn-primary">Mark reviewed and save date</button></form>
    <h3 className="font-semibold">Your private notes</h3><p className="text-sm text-ink-3">Visible only to you while this patient shares their records.</p>
    <form onSubmit={e=>save(e,'notes')} className="space-y-3"><label className="field">New note<textarea required maxLength={2000} value={body} onChange={e=>setBody(e.target.value)} /></label><button disabled={busy||!body.trim()} className="btn btn-primary">Save note</button></form>
    {data.notes.length===0 && <p>No notes yet.</p>}<ul className="space-y-3">{data.notes.map(n=><li key={n.id} className="border-t border-line pt-3"><time className="text-sm text-ink-3">{new Date(n.created_at).toLocaleString()}</time><p className="whitespace-pre-wrap break-words">{n.body}</p></li>)}</ul></>}
  </section>
}
