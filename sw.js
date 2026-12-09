/* Lifelog PWA service worker — caches app shell; relative to SW scope */
const CACHE = 'lifelog-shell-v13';
const SHELL = [
  './',
  './index.html',
  './css/styles.css',
  './js/exif.js',
  './js/db.js',
  './js/photos.js',
  './js/thumbs.js',
  './js/holidays.js',
  './js/calendar.js',
  './js/gantt.js',
  './js/monthplan.js',
  './js/notebook.js',
  './js/memos.js',
  './js/reminders.js',
  './js/pomodoro.js',
  './js/habits.js',
  './js/backup.js',
  './js/transfer.js',
  './js/storage.js',
  './js/collage.js',
  './js/app.js',
  './manifest.json',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/apple-touch-icon.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  // Never cache screenshots or non-GET
  if (event.request.method !== 'GET') return;
  if (url.pathname.includes('/screenshots/')) return;

  event.respondWith(
    caches.match(event.request).then((cached) => {
      if (cached) return cached;
      return fetch(event.request).then((res) => {
        // Cache same-origin navigations / shell assets opportunistically
        if (res.ok && url.origin === self.location.origin) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(event.request, copy));
        }
        return res;
      }).catch(() => cached);
    })
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      for (const c of clients) {
        if ('focus' in c) return c.focus();
      }
      if (self.clients.openWindow) return self.clients.openWindow('./');
    })
  );
});
