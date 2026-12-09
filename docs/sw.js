// Mein Feed: Offline-Speicher für die Web-Version (in der Android-App nicht aktiv).
// Seite zuerst aus dem Netz (mit kurzer Wartezeit), Gestaltung und Logik versioniert aus dem Speicher.
const V = 'meinfeed-__BUILD__';
const SHELL = ['./', 'index.html', 'app.css?v=__BUILD__', 'app.js?v=__BUILD__', 'manifest.json', 'icon.svg', 'icon-192.png'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).catch(() => {}).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
const timeout = (p, ms) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms))]);
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  const isPage = e.request.mode === 'navigate' || u.pathname.endsWith('/') || u.pathname.endsWith('index.html');
  const isData = u.pathname.endsWith('feed.json') || u.pathname.endsWith('app.json');
  if (isPage || isData) {
    e.respondWith(timeout(fetch(e.request), isPage ? 2500 : 8000).then(r => {
      if (r.ok) { const c = r.clone(); caches.open(V).then(x => x.put(isPage ? 'index.html' : u.pathname.split('/').pop(), c)); }
      return r;
    }).catch(() => caches.match(isPage ? 'index.html' : u.pathname.split('/').pop())));
    return;
  }
  e.respondWith(caches.match(e.request).then(hit => hit || fetch(e.request).then(r => {
    if (r.ok) { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); }
    return r;
  })));
});
