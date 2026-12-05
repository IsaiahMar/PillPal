// Browser notifications for due doses. They are a per-device choice (stored in localStorage) and
// only work while PillPal is open in a tab; phone calls and emails cover the rest.
const KEY = 'pillpal-browser-reminders'
const SEEN = 'pillpal-notified-doses'
const TWO_DAYS = 2 * 24 * 60 * 60 * 1000

export const supported = () => typeof window !== 'undefined' && 'Notification' in window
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
  for (const d of doses) {
    if (d.status !== 'due' || seen[d.id]) continue
    seen[d.id] = now
    new Notification(`Time for your ${d.local_time} medicine`, {
      body: `${d.medication_name}, ${d.dose}${d.instructions ? `. ${d.instructions}` : ''}`,
      tag: `pillpal-dose-${d.id}`,
    })
  }
  localStorage.setItem(SEEN, JSON.stringify(seen))
}
