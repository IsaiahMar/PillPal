import { useEffect, useState } from 'react'
import { HandHeart, UserRound } from 'lucide-react'
import { AuthProvider, useAuth } from '../lib/AuthContext'
import { api } from '../lib/api'
import { go, redirect } from '../lib/nav'

const ROLES = [
  { value: 'patient', icon: UserRound, title: 'I take medicines', body: 'Get a daily schedule and keep track of your pills.' },
  { value: 'caregiver', icon: HandHeart, title: 'I help someone else', body: 'See how a family member is doing with their medicines.' },
]

function Welcome() {
  const { session, profile, setProfile } = useAuth()
  const [fullName, setFullName] = useState('')
  const [role, setRole] = useState('patient')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'America/New_York'

  useEffect(() => {
    if (session === null) redirect('/signin')
    else if (profile) redirect('/today')
  }, [session, profile])

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      setProfile(await api('/api/me', { method: 'PUT', body: { full_name: fullName, role, timezone } }))
      go('/today')
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <div className="w-full max-w-lg">
      <h1 className="text-[1.75rem] sm:text-[2rem]">Welcome to PillPal</h1>
      <p className="mt-2 text-ink-2">Two quick questions and you’re set.</p>
      <form className="panel mt-8 flex flex-col gap-6 p-6" onSubmit={submit}>
        {error && <p className="notice notice-error" role="alert">{error}</p>}
        <label className="field">What’s your name?
          <input required maxLength={120} autoComplete="name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
        </label>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-sm font-semibold">How will you use PillPal?</legend>
          {ROLES.map(({ value, icon: Icon, title, body }) => {
            const on = role === value
            return (
              <label key={value}
                className={`flex cursor-pointer items-start gap-3 rounded-[10px] border p-4 transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand ${
                  on ? 'border-brand bg-brand-soft' : 'border-line-strong hover:border-ink-3'
                }`}>
                <input type="radio" name="role" value={value} checked={on} onChange={() => setRole(value)} className="mt-1 accent-[var(--color-brand)]" />
                <Icon aria-hidden size={20} className={`mt-0.5 shrink-0 ${on ? 'text-brand' : 'text-ink-3'}`} />
                <span>
                  <span className="block font-semibold">{title}</span>
                  <span className="text-sm text-ink-2">{body}</span>
                </span>
              </label>
            )
          })}
        </fieldset>
        <p className="hint">Times will be shown for {timezone.replace('_', ' ')}.</p>
        <button className="btn btn-lg btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Continue'}</button>
      </form>
    </div>
  )
}

export default function WelcomeScreen() {
  return (
    <AuthProvider>
      <Welcome />
    </AuthProvider>
  )
}
