/* Gym Progress service worker, version {{ version }}.
 *
 * Pages always come from the network, so they're never out of date or someone else's.
 * The app's own files are cached, so pages open fast, and if you're offline you get
 * a friendly page instead of the browser's error. The food scanner's engine and model
 * are big, so they're kept across app updates and only replaced when they change.
 */
const VERSION = {{ version|tojson }};
const STATIC_CACHE = "static-" + VERSION;
const SCANNER_CACHE = "scanner-v1";
const PRECACHE = {{ precache|tojson }};
const OFFLINE_URL = {{ offline|tojson }};

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE)
      .then((cache) => cache.addAll(PRECACHE.map((url) => new Request(url, { credentials: "omit" }))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys
        .filter((key) => key.startsWith("static-") && key !== STATIC_CACHE)
        .map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
    return;
  }
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(cacheFirst(request, STATIC_CACHE, false));
    return;
  }
  if (url.pathname.startsWith("/runtime/") || url.pathname.startsWith("/food-model/")) {
    event.respondWith(cacheFirst(request, SCANNER_CACHE, true));
  }
});

async function cacheFirst(request, name, replaceOlder) {
  const cache = await caches.open(name);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response.ok && response.type === "basic") {
    if (replaceOlder) {
      // A new model or engine has a new ?v=, so drop the old copy of the same file
      const path = new URL(request.url).pathname;
      for (const key of await cache.keys()) {
        if (new URL(key.url).pathname === path && key.url !== request.url) await cache.delete(key);
      }
    }
    await cache.put(request, response.clone());
  }
  return response;
}
