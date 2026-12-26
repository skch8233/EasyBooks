/* EASYTALLY BOOKS service worker: never serves an old app build. Pages and the API always come from the network.
   Only the offline screen is cached, plus hashed /static/ files (their names change with every build). */
const VERSION = "v2";
const SHELL = `et-shell-${VERSION}`;
const STATIC = `et-static-${VERSION}`;

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(["/offline.html", "/logo192.png"])).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== SHELL && k !== STATIC).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  if (/^\/google[0-9a-f]+\.html$/.test(url.pathname) || url.pathname.startsWith("/.well-known/")) return; // site verification files: always straight from the server
  if (url.pathname === "/logo192.png") {
    e.respondWith(fetch(req).catch(() => caches.match("/logo192.png")));
    return;
  }
  if (req.mode === "navigate") {
    e.respondWith(fetch(req, { cache: "no-store" }).catch(() => caches.match("/offline.html")));
    return;
  }
  // only content-hashed build files (main.1a2b3c4d.js); dev bundles and anything unhashed always go to the network
  if (url.pathname.startsWith("/static/") && /\.[0-9a-f]{8}\.(chunk\.)?(js|css)$/.test(url.pathname)) {
    e.respondWith(caches.open(STATIC).then((c) => c.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok) c.put(req, res.clone()).then(() => c.keys()).then((k) => Promise.all(k.slice(0, Math.max(0, k.length - 80)).map((x) => c.delete(x))));
      return res;
    }))));
  }
});
