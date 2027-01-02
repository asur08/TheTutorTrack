/*
 * The Tutor Track offline helper (plan E8).
 *
 * Served from /sw.js so it covers the whole site.
 * - Pages always come from the network and are never stored, because they
 *   hold children's marks and fees and a phone may be shared. With no
 *   internet, the offline page is shown instead.
 * - Files under /static/ (styles, scripts, pictures) are shown from storage
 *   at once and refreshed in the background, so the app opens fast.
 */
const CACHE_NAME = 'tutortrack-v2';
const OFFLINE_URL = '/offline';
const PRECACHE = [OFFLINE_URL, '/static/manifest.json'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(
        names.filter((name) => name !== CACHE_NAME).map((name) => caches.delete(name))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(() => caches.match(OFFLINE_URL))
    );
    return;
  }

  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.open(CACHE_NAME).then((cache) =>
        cache.match(request).then((cached) => {
          const fresh = fetch(request).then((response) => {
            if (response && response.status === 200 && response.type === 'basic') {
              cache.put(request, response.clone());
            }
            return response;
          }).catch(() => cached);
          return cached || fresh;
        })
      )
    );
  }
});
