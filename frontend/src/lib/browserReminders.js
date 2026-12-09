// Browser notifications for due doses. They are a per-device choice (stored in localStorage) and
// only work while PillPal is open in a tab; phone calls and emails cover the rest.
const KEY = 'pillpal-browser-reminders'
const SEEN = 'pillpal-notified-doses'
const TWO_DAYS = 2 * 24 * 60 * 60 * 1000

export const supported = () => typeof window !== 'undefined' && 'Notification' in window
/** iPhone and iPad only allow notifications in PillPal added to the Home Screen. */
export const needsHomeScreen = () =>
  typeof window !== 'undefined' && /iPhone|iPad|iPod/.test(navigator.userAgent) && !('Notification' in window)
export const permission = () => (supported() ? Notification.permission : 'unsupported')
export const enabled = () => supported() && Notification.permission === 'granted' && localStorage.getItem(KEY) === '1'

/** Asks the browser for permission. Returns 'granted', 'denied', 'default' or 'unsupported'. */
export async function enable() {
  if (!supported()) return 'unsupported'
  const result = await Notification.requestPermission()
  if (result === 'granted') localStorage.setItem(KEY, '1')
  return result
}

export function disable() {
  localStorage.removeItem(KEY)
}

const ICON = '/icon-192.png'

function line(d) {
  return `${d.medication_name} ${d.dose}${d.instructions ? ` · ${d.instructions}` : ''}`
}

/** The service worker is how phones show notifications (Android Chrome refuses
 *  `new Notification`; iPhone only allows them in a Home Screen app). Desktops use it too. */
async function registration() {
  if (!('serviceWorker' in navigator)) return null
  try {
    await navigator.serviceWorker.register('/sw.js')
    return await Promise.race([navigator.serviceWorker.ready, new Promise((r) => setTimeout(() => r(null), 3000))])
  } catch {
    return null
  }
}

/** One pop-up for a set of doses due at the same time. It stays until dismissed, and a click
 *  brings PillPal forward on the Today page so the dose can be marked taken. */
async function show(time, doses, tag) {
  const title = `💊 Time for your ${time} medicine`
  const options = {
    body: `${doses.map(line).join('\n')}\nClick to mark ${doses.length > 1 ? 'them' : 'it'} as taken.`,
    icon: ICON,
    badge: ICON,
    tag,
    renotify: true,
    requireInteraction: true,
  }
  const reg = await registration()
  if (reg) return reg.showNotification(title, options)
  const n = new Notification(title, options)
  n.onclick = () => {
    window.focus()
    if (!window.location.pathname.startsWith('/today')) window.location.href = '/today'
    n.close()
  }
}

/** Show one notification per dose that has just become due. Safe to call repeatedly. */
export function notifyDue(doses) {
  if (!enabled()) return
  let seen = {}
  try {
    seen = JSON.parse(localStorage.getItem(SEEN)) ?? {}
  } catch {
    /* ignore bad data */
  }
  const now = Date.now()
  for (const id of Object.keys(seen)) if (now - seen[id] > TWO_DAYS) delete seen[id]
  const fresh = doses.filter((d) => d.status === 'due' && !seen[d.id])
  for (const time of [...new Set(fresh.map((d) => d.local_time))]) {
    const group = fresh.filter((d) => d.local_time === time)
    for (const d of group) seen[d.id] = now
    show(time, group, `pillpal-dose-${group[0].id}`).catch(() => {})
  }
  localStorage.setItem(SEEN, JSON.stringify(seen))
}

/** Show a reminder pop-up right now for the next dose today (or the first dose if none are left),
 *  so the notification can be shown to someone without waiting for a dose time. */
export async function demo(doses) {
  if (!supported()) return 'unsupported'
  const result = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission()
  if (result !== 'granted') return result
  const next = doses.find((d) => d.status === 'due') ?? doses.find((d) => d.status === 'upcoming') ?? doses[0]
  if (!next) return 'empty'
  await show(next.local_time, doses.filter((d) => d.local_time === next.local_time), 'pillpal-demo')
  return 'shown'
}
