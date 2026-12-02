// A stand-in for supabase.auth used when VITE_DEV_LOGIN=true, so the team can demo
// PillPal without a Supabase project. Same method names, so the rest of the app is unchanged.
import { API_URL } from './config'

const KEY = 'pillpal-dev-session'
const listeners = new Set()

function read() {
  try {
    const s = JSON.parse(localStorage.getItem(KEY))
    if (s && s.expires_at * 1000 > Date.now()) return s
  } catch {
    /* ignore bad data */
  }
  return null
}

function emit(session) {
  listeners.forEach((cb) => cb(session ? 'SIGNED_IN' : 'SIGNED_OUT', session))
}

export const devAuthClient = {
  auth: {
    async getSession() {
      return { data: { session: read() } }
    },
    onAuthStateChange(cb) {
      listeners.add(cb)
      return { data: { subscription: { unsubscribe: () => listeners.delete(cb) } } }
    },
    async signInWithPassword({ email, password }) {
      try {
        const res = await fetch(`${API_URL}/api/dev/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, password }),
        })
        const json = await res.json().catch(() => null)
        if (!res.ok) return { data: {}, error: { message: json?.detail ?? 'Sign-in failed. Try again.' } }
        localStorage.setItem(KEY, JSON.stringify(json))
        emit(json)
        return { data: { session: json }, error: null }
      } catch {
        return { data: {}, error: { message: "Can't reach the PillPal server. Is the backend running?" } }
      }
    },
    async signUp() {
      return { data: {}, error: { message: 'Demo mode: sign in with one of the demo accounts shown below.' } }
    },
    async signOut() {
      localStorage.removeItem(KEY)
      emit(null)
      return { error: null }
    },
  },
}
