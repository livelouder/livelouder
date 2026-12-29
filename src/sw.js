// Live Louder service worker: lets phones install the site like an app, and keeps the last-seen pages
// (including My gigs, which lives on the phone) working when there's no signal at a gig.
// Always tries the network first, so people never see stale gigs when they're online.
const CACHE = 'll-v4';
const CORE = ['/', '/my-gigs.html', '/gigs/index.html', '/style.css', '/app.js', '/account.js', '/friends.js', '/profile.js', '/messages.html', '/messages.js', '/icon-192.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(CORE.map(u => new Request(u, {cache: 'reload'})))).catch(() => {}));
  self.skipWaiting();
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  // Only plain page and file requests from this site. Sign-in, functions and data services always go straight to the network.
  if (req.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/.netlify/')) return;
  const page = req.mode === 'navigate', key = page ? url.origin + url.pathname : req;   // one saved copy per page, whatever comes after the "?"
  // Pages, scripts and styles: always check with the site, never the browser's own saved copy (it can be weeks old when a
  // phone reopens the app, and an old page with new scripts breaks).
  let ask = req;
  if (page || req.destination === 'script' || req.destination === 'style') { try { ask = new Request(req, {cache: 'no-cache'}); } catch (x) {} }
  e.respondWith(
    fetch(ask).then(res => {
      if (res.ok && res.type === 'basic') { const copy = res.clone(); caches.open(CACHE).then(c => c.put(key, copy)).catch(() => {}); }
      return res;
    }).catch(() => caches.match(key).then(hit => hit || (page ? caches.match('/my-gigs.html') : undefined)))
  );
});
