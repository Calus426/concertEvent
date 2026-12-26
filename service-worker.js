/* Offline support.
 * App shell: cache-first (bump VERSION when shell files change).
 * data/*.json: network-first; when offline, serve the last copy and mark it
 * with an "x-sw-cache: 1" header so the page can say the data is not fresh. */
const VERSION = "v4";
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

async function networkFirstData(req) {
  const cache = await caches.open(DATA);
  try {
    const res = await fetch(req, { cache: "no-store" });
    if (res.ok) cache.put(req.url.split("?")[0], res.clone());
    return res;
  } catch {
    const hit = await cache.match(req.url.split("?")[0]);
    if (!hit) throw new Error("offline and no cached data");
    const headers = new Headers(hit.headers);
    headers.set("x-sw-cache", "1");
    return new Response(await hit.blob(), { status: 200, headers });
  }
}

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.includes("/data/")) {
    e.respondWith(networkFirstData(e.request));
    return;
  }
  e.respondWith(
    caches.match(e.request, { ignoreSearch: true }).then(hit => hit || fetch(e.request).catch(() =>
      e.request.mode === "navigate" ? caches.match("index.html") : Response.error())),
  );
});
