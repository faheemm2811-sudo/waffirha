// Waffirha Bahrain — Network-First Service Worker (v8.3)
// Always loads the latest index.html, images.json, prices.csv, and electronics.json when online,
// with safe offline fallback so the app never gets stuck on an old cached version.
const CACHE_NAME = 'waffirha-v126';

self.addEventListener('install', (event) => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  event.respondWith(
    fetch(req, { cache: 'no-cache' })
      .then((res) => {
        if (res && res.status === 200) {
          const clone = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, clone)).catch(() => {});
        }
        return res;
      })
      .catch(() => caches.match(req, { ignoreSearch: /\.(json|csv)(\?|$)/i.test(url.pathname) }).then((r) => r || (req.mode === 'navigate' ? caches.match('./') : undefined)))
  );
});
