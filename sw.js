// Canadian Road service worker: the app opens with no internet, showing the last saved data.
const CACHE = 'cr-v7';
const SHELL = ['./', './index.html', './leaflet.js', './leaflet.css', './manifest.json', './icon.svg', './icon-192.png', './icon-512.png',
  './images/layers.png', './images/layers-2x.png', './images/marker-icon.png', './images/marker-icon-2x.png', './images/marker-shadow.png'];
self.addEventListener('install', e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return; // live data from other sites is never cached here
  const key = u.origin + u.pathname; // official.json?t=123 and official.json share one copy
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok) { const c = r.clone(); caches.open(CACHE).then(ca => ca.put(key, c)); }
    return r;
  }).catch(() => caches.match(key).then(r => r || caches.match('./index.html'))));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({type: 'window'}).then(cs => cs.length ? cs[0].focus() : self.clients.openWindow('./')));
});
