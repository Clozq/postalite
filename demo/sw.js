// Offline copy of the demo: every file is cached on install and served cache-first, so after
// one visit the page, the WebAssembly module and the model all load with the network off.
const CACHE = "postalite-demo-dev"; // build-demo.mjs stamps a hash of the files here
const FILES = [
  "./",
  "index.html",
  "style.css",
  "app.js",
  "postalite/index.js",
  "postalite/parser.bin.gz",
  "postalite/pkg/postalite_wasm.js",
  "postalite/pkg/postalite_wasm_bg.wasm",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  event.respondWith(
    caches.match(event.request, { ignoreSearch: true }).then((hit) => hit ?? fetch(event.request)),
  );
});
