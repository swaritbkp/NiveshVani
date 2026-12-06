// Service worker: cache the app shell only. API, WebSocket, metrics and health never touch the cache.
const CACHE = "nivesh-vaani-v15";
const SHELL = [
  "/", "/index.html", "/css/tokens.css", "/styles.css", "/manifest.webmanifest", "/icons/icon.svg",
  "/js/app.js", "/js/ws-client.js", "/js/audio.js", "/js/readback.js", "/js/insights.js",
  "/js/ui-kit.js", "/js/demo-ui.js", "/js/wealth-cards.js", "/js/canvas.js",
  "/js/latency.js", "/js/brief.js", "/js/presence.js", "/js/whatif.js",
  "/js/controls.js", "/js/fairness.js", "/js/client-proof.js", "/js/walkin.js",
  "/js/recap-share.js", "/js/tour.js", "/js/xray.js", "/js/guide.js", "/js/rule-tags.js", "/js/fd-slab.js",
  "/worklets/pcm-mixer.js",
];
const BYPASS = ["/api/", "/ws/", "/metrics", "/healthz", "/readyz", "/sim/"];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE)
      .then((c) => Promise.all(SHELL.map((u) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? c.put(u, r) : null)))))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (BYPASS.some((p) => url.pathname.startsWith(p))) return;
  // Network first (bypassing stale HTTP cache) so redeploys take effect immediately; fall back offline.
  e.respondWith(
    fetch(e.request, { cache: "no-cache" })
      .then((resp) => {
        const copy = resp.clone();
        if (resp.ok) caches.open(CACHE).then((c) => c.put(e.request, copy));
        return resp;
      })
      .catch(() => caches.match(e.request).then((hit) => hit || caches.match("/index.html"))),
  );
});
