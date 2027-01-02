/* The {{ app_name }} service worker, version {{ version }}.
 *
 * It makes pages open quickly. While you look at one page it loads the others in the tab bar, and
 * touching a link starts loading that page before you've let go. A page loaded this way is shown for
 * a few minutes at most, and every one is thrown away as soon as you save something or sign out, so
 * you never see old numbers or someone else's.
 *
 * Opening the installed app shows Home as you left it straight away, then swaps in today's as soon
 * as it arrives.
 *
 * The app's own files are kept too, and the last copy of every page you've seen, for when there's no signal.
 * Today's workout is loaded before you start it, so all of it works offline: outbox.js keeps your sets until they
 * can be sent. Anything else gets a friendly page instead of the browser's error. The food scanner's engine and model are
 * big, so they're kept across app updates and only replaced when they change.
 */
const VERSION = {{ version|tojson }};
const STATIC_CACHE = "static-" + VERSION;
const PAGES_CACHE = "pages-" + VERSION;
const KEPT_CACHE = "kept-" + VERSION; // the last copy of each page, for when there's no signal
const SCANNER_CACHE = "scanner-v1";
const PRECACHE = {{ precache|tojson }};
const OFFLINE_URL = {{ offline|tojson }};
const LISTS = {{ lists|tojson }}; // every exercise and the everyday foods, to search as you type

const SHOW_FOR = 5 * 60 * 1000; // how long a kept page can be shown without asking the server
const FRESH_FOR = 60 * 1000; // how long before it's worth loading again in the background
const START_WITH = 3 * 24 * 60 * 60 * 1000; // how old Home can be for the moment the app opens
const APP_START = {{ app_start|tojson }}; // the address the installed app opens at
const MOST_PAGES = 40;
const SIGN_IN = /^\/(login|logout|welcome|signup)/;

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
        .filter((key) => /^(static|pages|kept)-/.test(key) && ![STATIC_CACHE, PAGES_CACHE, KEPT_CACHE].includes(key))
        .map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.method !== "GET" || SIGN_IN.test(url.pathname)) {
    event.waitUntil(forgetPages());
    // Signing in or out, another person could be next. A set from the outbox changes nothing a kept workout
    // page can't work out for itself, but swapping an exercise does.
    if (SIGN_IN.test(url.pathname)) event.waitUntil(caches.delete(KEPT_CACHE));
    else if (!request.headers.has("X-Queued")) event.waitUntil(forgetWorkout());
    return;
  }
  if (request.mode === "navigate") {
    event.respondWith(openPage(request, url.pathname + url.search));
    return;
  }
  // Phones ask for videos a piece at a time, which a kept copy can't answer. The browser keeps those itself.
  if (request.headers.has("range") || url.pathname.endsWith(".mp4")) return;
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(cacheFirst(request, STATIC_CACHE, false));
    return;
  }
  if (LISTS.includes(url.pathname) && url.search) {
    event.respondWith(cacheFirst(request, STATIC_CACHE, true));
    return;
  }
  if (url.pathname.startsWith("/runtime/") || url.pathname.startsWith("/food-model/")) {
    event.respondWith(cacheFirst(request, SCANNER_CACHE, true));
  }
});

self.addEventListener("message", (event) => {
  const { type, pages, page } = event.data || {};
  if (type === "preload" && Array.isArray(pages)) event.waitUntil(preload(pages));
  if (type === "workout" && Array.isArray(pages)) event.waitUntil(keepWorkout(pages));
  if (type === "started" && page) event.waitUntil(bringUpToDate(page, event.source));
});

// ---------- Pages ----------

let saves = 0; // goes up each time something is saved, so a page asked for earlier isn't kept
let forgetting = Promise.resolve();
let justLoaded = ""; // a page loaded again a moment ago, so the reload that shows it is instant
const onTheWay = new Map(); // pages being loaded ahead of time right now

function forgetPages() {
  saves += 1;
  onTheWay.clear();
  forgetting = caches.delete(PAGES_CACHE);
  return forgetting;
}

async function forgetWorkout() {
  const cache = await caches.open(KEPT_CACHE);
  for (const key of await cache.keys()) if (isWorkout(new URL(key.url).pathname)) await cache.delete(key);
}

const isWorkout = (address) => address.split("?")[0] === "/today";
const sameDay = (response) => new Date(Number(response.headers.get("X-Kept-At"))).toDateString() === new Date().toDateString();

// The last copy there is. Yesterday's workout is no use today.
async function lastCopy(address) {
  const cache = await caches.open(KEPT_CACHE);
  const response = await cache.match(address);
  return response && (!isWorkout(address) || sameDay(response)) ? response : null;
}

// One at a time, and only once a day, as it's a few pages.
let keeping = Promise.resolve();
function keepWorkout(pages) {
  keeping = keeping.then(async () => {
    for (const page of pages) {
      if (await lastCopy(page)) continue;
      const response = await fetch(page, { credentials: "same-origin", redirect: "error", headers: { "X-Preload": "1" } }).catch(() => null);
      if (!response) return;
      if (!worthKeeping(response)) continue;
      const words = await response.text();
      await put(KEPT_CACHE, page, words, response.headers);
      // Its moving pictures too.
      for (const [, picture] of words.matchAll(/<img src="(\/static\/exercises\/[^"]+)"/g)) {
        await cacheFirst(new Request(picture.replaceAll("&amp;", "&")), STATIC_CACHE, false).catch(() => {});
      }
    }
  }).catch(() => {});
  return keeping;
}

async function openPage(request, address) {
  await forgetting;
  const starting = address === APP_START;
  if (starting) address = "/";
  if (onTheWay.has(address)) await onTheWay.get(address);
  // Reloading means you want it from the server.
  const reloading = request.isReloadNavigation || request.cache === "reload" || request.cache === "no-cache";
  const askServer = reloading && justLoaded !== address;
  justLoaded = "";
  const kept = askServer ? null : await keptPage(address, starting ? START_WITH : SHOW_FOR);
  if (kept) return kept;
  const before = saves;
  const asked = fetch(request).then((response) => {
    if (worthKeeping(response)) keep(address, response.clone(), before).catch(() => {});
    return response;
  });
  const copy = await lastCopy(address);
  try {
    // One bar of signal can take half a minute to fail. A workout shouldn't wait for that.
    if (copy && isWorkout(address)) return await Promise.race([asked, new Promise((done) => { setTimeout(done, 4000, copy); })]);
    return await asked;
  } catch (error) {
    return copy || caches.match(OFFLINE_URL);
  } finally {
    asked.catch(() => {});
  }
}

async function preload(pages) {
  const before = saves;
  // One at a time, so they never hold up a page you've actually asked for.
  for (const page of pages) {
    if (before !== saves) return;
    const url = new URL(page, self.location.origin);
    if (url.origin === self.location.origin) await load(url.pathname + url.search);
  }
}

async function load(address) {
  if (onTheWay.has(address)) return onTheWay.get(address);
  if (await keptPage(address, FRESH_FOR)) return null;
  const before = saves;
  const job = fetch(address, { credentials: "same-origin", redirect: "error", headers: { "X-Preload": "1" } })
    .then((response) => (worthKeeping(response) ? keep(address, response, before) : null))
    .catch(() => null)
    .finally(() => {
      if (onTheWay.get(address) === job) onTheWay.delete(address);
    });
  onTheWay.set(address, job);
  return job;
}

// The app has just opened on a kept page. Fetch it again, and say so if anything on it has changed.
async function bringUpToDate(address, client) {
  const words = async () => {
    const page = await keptPage(address, Infinity);
    return page ? (await page.text()).replace(/(name="csrf_token" value=")[^"]*/g, "$1") : null;
  };
  const shown = await words();
  await load(address);
  const now = await words();
  if (!client || !shown || !now || shown === now) return;
  justLoaded = address;
  client.postMessage({ type: "changed", page: address });
}

function worthKeeping(response) {
  return response.status === 200
    && response.type === "basic"
    && !response.redirected
    && !response.headers.has("X-One-Time")
    && (response.headers.get("Content-Type") || "").startsWith("text/html");
}

async function keep(address, response, before) {
  const body = await response.blob();
  if (before !== saves) return;
  await put(KEPT_CACHE, address, body, response.headers);
  const cache = await put(PAGES_CACHE, address, body, response.headers);
  const keys = await cache.keys();
  await Promise.all(keys.slice(0, Math.max(0, keys.length - MOST_PAGES)).map((key) => cache.delete(key)));
}

async function put(name, address, body, from) {
  const headers = new Headers(from);
  headers.delete("Content-Encoding"); // it's been unpacked by now
  headers.delete("Content-Length");
  headers.set("X-Kept-At", String(Date.now()));
  const cache = await caches.open(name);
  await cache.put(address, new Response(body, { status: 200, headers }));
  return cache;
}

async function keptPage(address, within) {
  const cache = await caches.open(PAGES_CACHE);
  const response = await cache.match(address);
  if (!response) return null;
  return Date.now() - Number(response.headers.get("X-Kept-At")) < within ? response : null;
}

// ---------- Files ----------

async function cacheFirst(request, name, replaceOlder) {
  const cache = await caches.open(name);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response.ok && response.type === "basic") {
    if (replaceOlder) {
      // A new version of the file has a new ?v=, so drop the old copy
      const path = new URL(request.url).pathname;
      for (const key of await cache.keys()) {
        if (new URL(key.url).pathname === path && key.url !== request.url) await cache.delete(key);
      }
    }
    await cache.put(request, response.clone());
  }
  return response;
}
