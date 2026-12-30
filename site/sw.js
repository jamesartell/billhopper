/* Shows alerts and opens the right page when one is tapped. It stores nothing and does not change how the site loads. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('push', e => { let m = {}; try { m = e.data.json(); } catch {} e.waitUntil(self.registration.showNotification(m.t || 'News from Congress', {body: m.b || 'Something you follow has changed.', icon: 'icon-192.png', badge: 'badge.png', data: {u: m.u || '#list'}})); });
self.addEventListener('notificationclick', e => { e.notification.close(); const u = String(e.notification.data?.u || ''), to = new URL(/^#[a-z0-9-]+$/i.test(u) ? u : '#today', self.registration.scope).href;
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(async l => { const c = l.find(c => c.url.startsWith(self.registration.scope)); if (c) { try { await c.navigate(to); return c.focus(); } catch {} } return self.clients.openWindow(to); })); });
