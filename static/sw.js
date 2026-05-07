// TutorTrack service worker.
// Strategy:
//   - Pre-cache the offline shell + brand assets on install.
//   - GET navigations: network-first, fall back to /offline cached shell.
//   - GET static assets: cache-first with background revalidate.
//   - Anything else (POST, mutating fetch, /api/*): always go to the
//     network — we never cache mutations, and stale auth state is worse
//     than no response.

const CACHE_VERSION = 'tt-v1';
const SHELL_CACHE = `${CACHE_VERSION}-shell`;
const ASSET_CACHE = `${CACHE_VERSION}-assets`;
const SHELL_ASSETS = [
  '/offline',
  '/static/manifest.json',
  '/static/images/icon-192x192.webp',
  '/static/images/icon-512x512.webp',
  '/static/images/logo_v8.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) =>
      // addAll fails the whole install if ANY asset 404s. Wrap each
      // entry so a missing optional asset (e.g. an image we renamed)
      // doesn't stop the worker from installing.
      Promise.all(SHELL_ASSETS.map((url) =>
        cache.add(url).catch(() => null)
      ))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.map((k) => {
        if (!k.startsWith(CACHE_VERSION)) return caches.delete(k);
        return null;
      }))
    ).then(() => self.clients.claim())
  );
});

function isStaticAsset(url) {
  return url.pathname.startsWith('/static/');
}

function isApi(url) {
  return url.pathname.startsWith('/api/');
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  const url = new URL(req.url);

  // Never cache cross-origin or mutating requests.
  if (req.method !== 'GET' || url.origin !== location.origin || isApi(url)) {
    return; // default network fetch
  }

  // Static assets: cache-first with background revalidate.
  if (isStaticAsset(url)) {
    event.respondWith(
      caches.open(ASSET_CACHE).then((cache) =>
        cache.match(req).then((hit) => {
          const networkFetch = fetch(req).then((res) => {
            if (res.ok) cache.put(req, res.clone());
            return res;
          }).catch(() => hit);
          return hit || networkFetch;
        })
      )
    );
    return;
  }

  // Page navigations: network-first, offline fallback.
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req).catch(() =>
        caches.open(SHELL_CACHE).then((cache) => cache.match('/offline'))
      )
    );
  }
});
