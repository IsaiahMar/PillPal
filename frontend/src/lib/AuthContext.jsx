import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { supabase } from './supabase'
import { api } from './api'

const AuthContext = createContext(null)

// session / profile: undefined = still loading, null = none.
export function AuthProvider({ children }) {
  const [session, setSession] = useState(undefined)
  const [profile, setProfile] = useState(undefined)
  const [error, setError] = useState(null)

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session))
    const { data } = supabase.auth.onAuthStateChange((_event, s) => setSession(s))
    return () => data.subscription.unsubscribe()
  }, [])

  const userId = session?.user?.id
  const loadProfile = useCallback(async () => {
    setError(null)
    try {
      const p = await api('/api/me')
      sessionStorage.setItem('pillpal-profile', JSON.stringify(p))
      setProfile(p)
    } catch (e) {
      if (e.status === 404) setProfile(null)
      else setError(e.message)
    }
  }, [])

  useEffect(() => {
    if (session === undefined) return
    if (!userId) {
      setProfile(null)
      return
    }
    try {
      const cached = JSON.parse(sessionStorage.getItem('pillpal-profile'))
      setProfile(cached?.id === userId ? cached : undefined)
    } catch {
      setProfile(undefined)
    }
    loadProfile()
  }, [userId, session === undefined, loadProfile]) // eslint-disable-line react-hooks/exhaustive-deps

  const signOut = async () => {
    sessionStorage.removeItem('pillpal-profile')
    await supabase.auth.signOut()
  }
  const saveProfile = (p) => {
    sessionStorage.setItem('pillpal-profile', JSON.stringify(p))
    setProfile(p)
  }

  return (
    <AuthContext.Provider value={{ session, profile, setProfile: saveProfile, error, retry: loadProfile, signOut }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
