/* Service worker: cache-first for static assets, network-first for data/pages. */
const STATIC_CACHE = 'treeside-static-v1';
const STATIC_ASSETS = [
  '/static/css/tokens.css',
  '/static/css/app.css',
  '/static/css/mobile.css',
  '/static/js/htmx.min.js',
  '/static/js/alpine.min.js',
  '/static/js/swipe.js',
  '/static/img/logo.svg',
  '/static/img/favicon.svg',
  '/static/manifest.webmanifest'
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(STATIC_CACHE).then((c) => c.addAll(STATIC_ASSETS)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== STATIC_CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET') return;

  // cache-first for /static/
  if (url.pathname.startsWith('/static/')) {
    e.respondWith(
      caches.match(e.request).then((hit) => hit || fetch(e.request).then((res) => {
        const copy = res.clone();
        caches.open(STATIC_CACHE).then((c) => c.put(e.request, copy));
        return res;
      }))
    );
    return;
  }

  // network-first for data/pages, fall back to cache
  e.respondWith(
    fetch(e.request).then((res) => {
      const copy = res.clone();
      caches.open(STATIC_CACHE).then((c) => c.put(e.request, copy));
      return res;
    }).catch(() => caches.match(e.request))
  );
});
