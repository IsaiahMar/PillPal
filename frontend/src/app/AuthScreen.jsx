import { useEffect, useState } from 'react'
import { Check } from 'lucide-react'
import { AuthProvider, useAuth } from '../lib/AuthContext'
import { supabase } from '../lib/supabase'
import { DEV_LOGIN } from '../lib/config'
import { go, redirect } from '../lib/nav'

const PERKS = ['Today’s medicines on one screen', 'Pill counts that update themselves', 'Help and emergency contacts on every page']

function Form({ mode }) {
  const { session } = useAuth()
  const signingUp = mode === 'signup'
  const carried = history.state?.pillpal ?? {}
  const [email, setEmail] = useState(carried.email ?? '')
  const [password, setPassword] = useState(carried.password ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(carried.notice ?? '')

  // Already signed in? Go straight to the app.
  useEffect(() => { if (session) redirect('/today') }, [session])

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    const { data, error } = signingUp
      ? await supabase.auth.signUp({ email, password })
      : await supabase.auth.signInWithPassword({ email, password })
    setBusy(false)
    if (error) return setError(error.message)
    if (signingUp && !data.session) {
      setNotice('Check your email and click the link to confirm your account. Then sign in.')
    }
  }

  function useDemo(demo) {
    if (signingUp) {
      sessionStorage.setItem('pillpal-demo-email', demo)
      return go('/signin')
    }
    setEmail(demo)
    setPassword('pillpal123')
  }

  useEffect(() => {
    const demo = sessionStorage.getItem('pillpal-demo-email')
    if (demo && !signingUp) {
      sessionStorage.removeItem('pillpal-demo-email')
      setEmail(demo)
      setPassword('pillpal123')
    }
  }, [signingUp])

  return (
    <div className="w-full max-w-sm">
      <h1 className="text-[1.75rem] sm:text-[2rem]">{signingUp ? 'Create your account' : 'Sign in to PillPal'}</h1>
      <p className="mt-2 text-ink-2">
        {signingUp ? 'Takes about a minute. You can add medicines right after.' : 'See what to take today.'}
      </p>

      {DEV_LOGIN && (
        <div className="mt-6 rounded-[10px] border border-dashed border-line-strong bg-surface p-4 text-sm">
          <p className="font-semibold">Demo accounts <span className="font-normal text-ink-3">(password pillpal123)</span></p>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
            {['rose@example.com', 'dana@example.com'].map((demo) => (
              <button key={demo} type="button" className="link" onClick={() => useDemo(demo)}>Use {demo}</button>
            ))}
          </div>
        </div>
      )}

      <form onSubmit={submit} className="mt-6 flex flex-col gap-4">
        {error && <p className="notice notice-error" role="alert">{error}</p>}
        {notice && <p className="notice notice-info" role="status">{notice}</p>}
        <label className="field">Email<input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label className="field">
          Password
          <input type="password" autoComplete={signingUp ? 'new-password' : 'current-password'} minLength={signingUp ? 8 : undefined}
            required value={password} onChange={(e) => setPassword(e.target.value)} />
          {signingUp && <span className="hint">At least 8 characters.</span>}
        </label>
        <button className="btn btn-lg btn-primary mt-2 w-full" disabled={busy}>
          {busy ? 'Please wait…' : signingUp ? 'Create account' : 'Sign in'}
        </button>
      </form>
      <p className="mt-6 text-sm text-ink-2">
        {signingUp ? 'Already have an account? ' : 'New to PillPal? '}
        <a className="link" href={signingUp ? '/signin' : '/signup'}>{signingUp ? 'Sign in' : 'Create an account'}</a>
      </p>
      {signingUp && (
        <ul className="mt-8 flex flex-col gap-2 border-t border-line pt-6 text-sm text-ink-2">
          {PERKS.map((p) => (
            <li key={p} className="flex items-center gap-2"><Check aria-hidden size={16} className="text-brand" /> {p}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default function AuthScreen({ mode }) {
  return (
    <AuthProvider>
      <Form mode={mode} />
    </AuthProvider>
  )
}
