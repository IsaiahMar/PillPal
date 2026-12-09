// PillPal service worker. It only shows reminder pop-ups and handles clicks on them: phones
// (Android Chrome, iPhone apps added to the Home Screen) can only show notifications this way.
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const target = new URL('/today', self.location.origin).href
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((wins) => {
      const open = wins.find((w) => new URL(w.url).origin === self.location.origin)
      if (open) return open.navigate(target).then((w) => (w ?? open).focus())
      return self.clients.openWindow(target)
    }),
  )
})
