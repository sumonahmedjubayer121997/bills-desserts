/* ==========================================================================
   Bill's Desserts — Offline Kitchen Service Worker
   Network-first for app shell & JSON (always fresh online, works offline);
   Cache-first for immutable spec-sheet photographs.
   ========================================================================== */

const SHELL_CACHE = 'bills-desserts-shell-v1';
const PHOTO_CACHE = 'bills-desserts-photos-v1';

const CORE_ASSETS = [
  './',
  './index.html',
  './manifest.webmanifest',
  './assets/tokens.css',
  './assets/app.css',
  './assets/icons.js',
  './assets/app.js',
  './deliverables/bills_desserts_database.json',
  './deliverables/bills_desserts_assessment_questions.json',
  './deliverables/bills_desserts_assessment_answer_key.json'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(SHELL_CACHE).then(function (cache) {
      return cache.addAll(CORE_ASSETS);
    })
  );
  self.skipWaiting();
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(
        keys
          .filter(function (k) {
            return k !== SHELL_CACHE && k !== PHOTO_CACHE;
          })
          .map(function (k) {
            return caches.delete(k);
          })
      );
    })
  );
  self.clients.claim();
});

self.addEventListener('fetch', function (event) {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Spec-sheet photographs: cache-first
  if (url.pathname.includes('/source/gallery/')) {
    event.respondWith(
      caches.open(PHOTO_CACHE).then(function (cache) {
        return cache.match(req).then(function (hit) {
          if (hit) return hit;
          return fetch(req).then(function (res) {
            if (res.ok) cache.put(req, res.clone());
            return res;
          });
        });
      })
    );
    return;
  }

  // App shell & JSON: network-first with offline cache fallback
  event.respondWith(
    fetch(req)
      .then(function (res) {
        if (res.ok) {
          const copy = res.clone();
          caches.open(SHELL_CACHE).then(function (cache) {
            cache.put(req, copy);
          });
        }
        return res;
      })
      .catch(function () {
        return caches.match(req).then(function (cached) {
          return cached || caches.match('./index.html');
        });
      })
  );
});
