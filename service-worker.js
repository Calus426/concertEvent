/* Offline support. Network first for everything, so a phone with signal
 * always shows the newest page and data; the cached copy is only used offline.
 * Offline data responses carry "x-sw-cache: 1" so the page can say the data
 * is not fresh. */
const VERSION = "v6";
const SHELL = `shell-${VERSION}`;
const DATA = "data";
const SHELL_FILES = [
  "./", "index.html", "css/style.css", "js/app.js", "manifest.json",
  "icons/icon.svg", "icons/icon-192.png", "icons/icon-512.png", "icons/apple-touch-icon.png",
];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== SHELL && k !== DATA).map(k => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

function cacheKey(req) {
  return req.url.split("?")[0];
}

async function networkFirst(req, cacheName, markOffline) {
  const cache = await caches.open(cacheName);
  try {
    // "no-cache" = always ask the server; cheap thanks to ETags.
    const res = await fetch(req, { cache: "no-cache" });
    if (res.ok) cache.put(cacheKey(req), res.clone());
    return res;
  } catch {
    let hit = await cache.match(cacheKey(req));
    if (!hit && req.mode === "navigate") hit = await caches.match("index.html", { ignoreSearch: true });
    if (!hit) return Response.error();
    if (!markOffline) return hit;
    const headers = new Headers(hit.headers);
    headers.set("x-sw-cache", "1");
    return new Response(await hit.blob(), { status: 200, headers });
  }
}

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  const isData = url.pathname.includes("/data/");
  e.respondWith(networkFirst(e.request, isData ? DATA : SHELL, isData));
});
