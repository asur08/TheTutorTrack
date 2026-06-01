const CACHE_NAME = 'tutortrack-v1';
const ASSETS_TO_CACHE = [
  '/static/manifest.json',
  'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.1/font/bootstrap-icons.css',
  'https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(ASSETS_TO_CACHE);
    })
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((cache) => {
          if (cache !== CACHE_NAME) {
            return caches.delete(cache);
          }
        })
      );
    })
  );
});

self.addEventListener('fetch', (event) => {
  // Only intercept HTTP/HTTPS GET requests (prevent caching API POSTs or Chrome extensions)
  if (event.request.method !== 'GET' || !event.request.url.startsWith(self.location.origin) && !event.request.url.startsWith('https://')) {
    return;
  }
  
  event.respondWith(
    caches.match(event.request).then((cachedResponse) => {
      if (cachedResponse) {
        return cachedResponse;
      }
      
      return fetch(event.request).then((response) => {
        if (!response || response.status !== 200 || response.type !== 'basic') {
          return response;
        }
        
        const responseToCache = response.clone();
        caches.open(CACHE_NAME).then((cache) => {
          // Cache stylesheet, javascript, image and font assets dynamically
          const url = event.request.url;
          if (url.includes('/static/') || url.includes('fonts.gstatic.com') || url.includes('cdn.jsdelivr.net')) {
            cache.put(event.request, responseToCache);
          }
        });
        
        return response;
      }).catch(() => {
        // Fallback offline handler
        return caches.match('/student-dashboard') || new Response("You are currently offline.", {
          status: 503,
          statusText: "Service Unavailable",
          headers: new Headers({ 'Content-Type': 'text/plain' })
        });
      });
    })
  );
});
