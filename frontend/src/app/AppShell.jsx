import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { motion } from 'motion/react'
import { Bell, HandHeart, House, LogOut, Phone, Pill, Siren, Stethoscope, UsersRound } from 'lucide-react'
import { useAuth } from '../lib/AuthContext'
import { api } from '../lib/api'
import { isCurrent } from '../lib/nav'
import { enabled as browserRemindersOn, notifyDue } from '../lib/browserReminders'
import Logo from '../components/Logo'
import Popover from './Popover'

const ContactsContext = createContext({ contacts: [], reload: () => {} })
export const useContacts = () => useContext(ContactsContext)

const NAV = [
  { href: '/today', label: 'Today', icon: House },
  { href: '/medicines', label: 'Medicines', icon: Pill },
  { href: '/reminders', label: 'Reminders', icon: Bell },
  { href: '/contacts', label: 'Contacts', icon: UsersRound },
  { href: '/doctors', label: 'Doctors', icon: Stethoscope },
  { href: '/caregivers', label: 'Caregivers', short: 'Family', icon: HandHeart },
]

const telHref = (phone) => `tel:${phone.replace(/[^0-9+]/g, '')}`

function HelpMenu({ contacts }) {
  return (
    <Popover
      panelClass="w-[min(20rem,calc(100vw-2.5rem))]"
      trigger={({ toggle, ...aria }) => (
        <button className="btn btn-sm btn-danger btn-pill" onClick={toggle} {...aria}>
          <Siren aria-hidden size={16} /> Get help
        </button>
      )}
    >
      {(close) => (
        <div className="flex flex-col p-2">
          <a href="tel:911" className="flex items-center gap-3 rounded-lg px-3 py-3 hover:bg-bad-soft">
            <span className="grid size-9 place-items-center rounded-full bg-bad text-white"><Siren aria-hidden size={18} /></span>
            <span className="flex flex-col leading-tight">
              <span className="font-semibold text-bad">Call 911</span>
              <span className="text-sm text-ink-3">Emergency services</span>
            </span>
          </a>
          {contacts.map((c) => (
            <a key={c.id} href={telHref(c.phone)} className="flex items-center gap-3 rounded-lg px-3 py-3 hover:bg-stage">
              <span className="grid size-9 place-items-center rounded-full bg-brand-soft text-brand-deep"><Phone aria-hidden size={16} /></span>
              <span className="flex flex-col leading-tight">
                <span className="font-semibold">Call {c.name}</span>
                <span className="text-sm text-ink-3">{c.relationship || c.phone}</span>
              </span>
            </a>
          ))}
          <div className="mt-1 border-t border-line px-3 pb-1 pt-3">
            <a href="/contacts" className="link text-sm" onClick={close}>
              {contacts.length ? 'Manage contacts' : 'Add someone to call'}
            </a>
          </div>
        </div>
      )}
    </Popover>
  )
}

const shortName = (p) =>
  p.role === 'doctor' ? `Dr. ${p.full_name.replace(/^Dr\.?\s+/i, '').split(' ').at(-1)}` : p.full_name.split(' ')[0]

function AccountMenu({ profile, onSignOut }) {
  const initials = profile.full_name.replace(/^Dr\.?\s+/i, '').split(' ').map((w) => w[0]).slice(0, 2).join('').toUpperCase()
  return (
    <Popover
      trigger={({ toggle, ...aria }) => (
        <button className="flex h-10 items-center gap-2 rounded-full pl-1 pr-3 hover:bg-stage" onClick={toggle} {...aria} aria-label="Account">
          <span className="grid size-8 place-items-center rounded-full bg-ink text-xs font-bold text-white">{initials}</span>
          <span className="hidden text-sm font-semibold sm:inline">{shortName(profile)}</span>
        </button>
      )}
    >
      {() => (
        <div className="p-2">
          <div className="px-3 py-2">
            {profile.role === 'doctor' && <p className="text-xs font-semibold text-brand-deep">Doctor account</p>}
            <p className="font-semibold">{profile.full_name}</p>
            <p className="truncate text-sm text-ink-3">{profile.email}</p>
          </div>
          <button onClick={onSignOut} className="mt-1 flex w-full items-center gap-2 rounded-lg border-t border-line px-3 py-2.5 text-left text-sm font-semibold hover:bg-stage">
            <LogOut aria-hidden size={16} /> Sign out
          </button>
        </div>
      )}
    </Popover>
  )
}

export default function AppShell({ children }) {
  const { profile, signOut } = useAuth()
  const isPatient = profile.role === 'patient'
  const isDoctor = profile.role === 'doctor'
  const [contacts, setContacts] = useState([])

  const reload = useCallback(() => {
    if (!isPatient) return
    api('/api/contacts').then(setContacts).catch(() => {})
  }, [isPatient])
  useEffect(reload, [reload])

  // Browser notifications: while PillPal is open, check once a minute for doses that became due.
  useEffect(() => {
    if (!isPatient) return
    const check = () => {
      if (browserRemindersOn()) api('/api/today').then((t) => notifyDue(t.doses)).catch(() => {})
    }
    check()
    const t = setInterval(check, 60_000)
    return () => clearInterval(t)
  }, [isPatient])

  async function handleSignOut() {
    await signOut()
    window.location.assign(isDoctor ? '/doctor/signin' : '/')
  }

  return (
    <ContactsContext.Provider value={{ contacts, reload }}>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-4 focus:py-2">
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 px-3 pt-3 sm:pt-4">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 rounded-full border border-line bg-surface pl-5 pr-2 shadow-[0_10px_30px_-18px_rgb(13_27_26/0.35)]">
          <a href={isPatient ? '/today' : isDoctor ? '/doctor' : '/'} aria-label="PillPal home"><Logo /></a>
          {isDoctor && (
            <span className="hidden items-center gap-1.5 rounded-full bg-brand-soft px-3 py-1 text-sm font-semibold text-brand-deep sm:inline-flex">
              <Stethoscope aria-hidden size={15} /> Doctor portal
            </span>
          )}
          {isPatient && (
            <nav aria-label="Main" className="hidden items-center gap-0.5 lg:flex">
              {NAV.map(({ href, label }) => {
                const active = isCurrent(href)
                return (
                  <a
                    key={href}
                    href={href}
                    aria-current={active ? 'page' : undefined}
                    className={`relative flex items-center rounded-full px-3 py-1.5 text-[0.9375rem] font-semibold transition-colors ${active ? 'text-ink' : 'text-ink-3 hover:text-ink'}`}
                  >
                    {active && <motion.span layoutId="nav-active" aria-hidden className="absolute inset-0 rounded-full bg-stage" transition={{ type: 'spring', stiffness: 400, damping: 34 }} />}
                    <span className="relative">{label}</span>
                  </a>
                )
              })}
            </nav>
          )}
          <div className="ml-auto flex items-center gap-2">
            {(isPatient || isDoctor) && <a className="link text-sm" href="/messages">Messages</a>}
            {isPatient && <HelpMenu contacts={contacts} />}
            <AccountMenu profile={profile} onSignOut={handleSignOut} />
          </div>
        </div>
      </header>

      <main id="main" className="container-app pb-28 pt-8 md:pt-10 lg:pb-16" style={{ viewTransitionName: 'main' }}>
        {children}
      </main>

      {isPatient && (
        <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-6 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden">
          {NAV.map(({ href, label, short, icon: Icon }) => {
            const active = isCurrent(href)
            return (
              <a
                key={href}
                href={href}
                aria-current={active ? 'page' : undefined}
                className={`flex h-16 min-w-0 flex-col items-center justify-center gap-1 text-[0.6875rem] font-semibold ${active ? 'text-brand' : 'text-ink-3'}`}
              >
                <Icon aria-hidden size={21} strokeWidth={active ? 2.4 : 2} /> {short ?? label}
              </a>
            )
          })}
        </nav>
      )}
    </ContactsContext.Provider>
  )
}
