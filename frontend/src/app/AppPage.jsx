import { useEffect } from 'react'
import { AuthProvider, useAuth } from '../lib/AuthContext'
import { redirect } from '../lib/nav'
import AppShell from './AppShell'
import Today from './screens/Today'
import Medicines from './screens/Medicines'
import MedicineForm from './screens/MedicineForm'
import Contacts from './screens/Contacts'
import MyDoctors from './screens/MyDoctors'
import DoctorPortal from './screens/DoctorPortal'
import Reminders from './screens/Reminders'
import Caregivers from './screens/Caregivers'
import CaregiverHome from './screens/CaregiverHome'

import Messages from './screens/Messages'

const SCREENS = {
  messages: Messages,
  today: Today,
  medicines: Medicines,
  'medicine-form': MedicineForm,
  contacts: Contacts,
  doctors: MyDoctors,
  doctor: DoctorPortal,
  reminders: Reminders,
  caregivers: Caregivers,
}

function Gate({ screen }) {
  const { session, profile, error, retry } = useAuth()

  useEffect(() => {
    if (session === null) redirect(screen === 'doctor' ? '/doctor/signin' : '/signin')
    else if (session && profile === null) redirect('/welcome')
    // Doctors only have the portal; everyone else never sees it.
    else if (profile?.role === 'doctor' && !['doctor', 'messages'].includes(screen)) redirect('/doctor')
    else if (profile && profile.role !== 'doctor' && screen === 'doctor') redirect('/today')
  }, [session, profile, screen])

  if (error)
    return (
      <div className="container-app flex max-w-lg flex-col gap-4 py-20">
        <p className="notice notice-error" role="alert">{error}</p>
        <button className="btn btn-primary self-start" onClick={retry}>Try again</button>
      </div>
    )
  if (!session || !profile) return <p className="container-app py-20 text-ink-3" role="status">Loading…</p>
  if (screen !== 'messages' && (profile.role === 'doctor') !== (screen === 'doctor'))
    return <p className="container-app py-20 text-ink-3" role="status">Loading…</p>

  if (profile.role === 'caregiver') {
    return (
      <AppShell>
        <CaregiverHome />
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
