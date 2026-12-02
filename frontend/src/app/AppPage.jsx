import { useEffect } from 'react'
import { AuthProvider, useAuth } from '../lib/AuthContext'
import { redirect } from '../lib/nav'
import AppShell from './AppShell'
import Today from './screens/Today'
import Medicines from './screens/Medicines'
import MedicineForm from './screens/MedicineForm'
import Contacts from './screens/Contacts'

const SCREENS = { today: Today, medicines: Medicines, 'medicine-form': MedicineForm, contacts: Contacts }

function Gate({ screen }) {
  const { session, profile, error, retry } = useAuth()

  useEffect(() => {
    if (session === null) redirect('/signin')
    else if (session && profile === null) redirect('/welcome')
  }, [session, profile])

  if (error)
    return (
      <div className="container-app flex max-w-lg flex-col gap-4 py-20">
        <p className="notice notice-error" role="alert">{error}</p>
        <button className="btn btn-primary self-start" onClick={retry}>Try again</button>
      </div>
    )
  if (!session || !profile) return <p className="container-app py-20 text-ink-3" role="status">Loading…</p>

  if (profile.role === 'caregiver') {
    return (
      <AppShell>
        <h1 className="text-[1.75rem]">Hello, {profile.full_name.split(' ')[0]}</h1>
        <div className="panel mt-6 max-w-2xl p-6">
          <h2 className="panel-title">Caregiver view is on its way</h2>
          <p className="mt-2 text-ink-2">Once a patient invites you, their daily medicines and any missed doses will show up here.</p>
        </div>
      </AppShell>
    )
  }

  const Screen = SCREENS[screen]
  return (
    <AppShell>
      <Screen />
    </AppShell>
  )
}

/** Entry island for every signed-in page. */
export default function AppPage({ screen }) {
  return (
    <AuthProvider>
      <Gate screen={screen} />
    </AuthProvider>
  )
}
