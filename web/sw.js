// Atelia — service worker : l'application s'ouvre et fonctionne sans connexion.
// - Coquille de l'application (HTML, CSS, JS, polices, KaTeX…) : mise en cache à l'installation.
// - Chapitres hors-ligne : gardés par l'application dans IndexedDB (bouton « Download offline pack »).
// - Petit modèle Qwen2.5 (optionnel) : la bibliothèque Transformers.js est gardée ici après le premier
//   téléchargement ; les fichiers du modèle sont gardés par Transformers.js dans le cache du navigateur.
// Changer SW_VERSION à chaque mise à jour des fichiers de /web pour que les téléphones la reçoivent.
const SW_VERSION = "atelia-v12-2026-12-10";
// Le serveur répond « Vary: Origin, Accept-Encoding » : les modules JS et les polices arrivent avec un en-tête
// Origin que le précache n'avait pas. Les fichiers sont statiques, donc on ignore Vary pour les retrouver hors-ligne.
const MATCH = { ignoreVary: true };
const SHELL = `${SW_VERSION}-shell`;
const RUNTIME = `${SW_VERSION}-runtime`;
const AI_LIB = "atelia-ai-lib-v1"; // gardé d'une version à l'autre : la bibliothèque IA pèse plusieurs Mo

const KATEX_FONTS = [
  "AMS-Regular", "Caligraphic-Bold", "Caligraphic-Regular", "Fraktur-Bold", "Fraktur-Regular",
  "Main-Bold", "Main-BoldItalic", "Main-Italic", "Main-Regular", "Math-BoldItalic", "Math-Italic",
  "SansSerif-Bold", "SansSerif-Italic", "SansSerif-Regular", "Script-Regular",
  "Size1-Regular", "Size2-Regular", "Size3-Regular", "Size4-Regular", "Typewriter-Regular",
].map((name) => `/web/vendor/fonts/KaTeX_${name}.woff2`);

const PRECACHE = [
  "/",
  "/manifest.webmanifest",
  "/web/styles.css",
  "/web/app.js",
  "/web/offline-rag.js",
  "/web/offline-llm.js",
  "/web/vendor/katex.min.js",
  "/web/vendor/katex.min.css",
  "/web/vendor/marked.min.js",
  "/web/vendor/purify.min.js",
  "/web/vendor/fonts-ui/fonts.css",
  "/web/vendor/fonts-ui/atkinson-hyperlegible-next-latin-wght-normal.woff2",
  "/web/vendor/fonts-ui/atkinson-hyperlegible-next-latin-ext-wght-normal.woff2",
  "/web/vendor/fonts-ui/lexend-latin-wght-normal.woff2",
  "/web/vendor/fonts-ui/lexend-latin-ext-wght-normal.woff2",
  "/web/icons/favicon-32.png",
  "/web/icons/apple-touch-icon-180.png",
  "/web/icons/icon-192.png",
  "/web/icons/icon-512.png",
  "/web/icons/icon-maskable-512.png",
  "/web/units/unit-1.jpg",
  "/web/units/unit-2.jpg",
  "/web/units/unit-3.jpg",
  "/web/units/unit-4.jpg",
  "/web/units/unit-5.jpg",
  "/web/units/unit-6.jpg",
  "/web/units/unit-7.jpg",
  "/web/units/unit-8.jpg",
  "/web/units/unit-9.jpg",
  "/web/units/unit-10.jpg",
  "/web/units/unit-11.jpg",
  "/web/units/unit-12.jpg",
  "/web/units/unit-13.jpg",
  "/web/units/unit-14.jpg",
  ...KATEX_FONTS,
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((cache) => cache.addAll(PRECACHE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("atelia-v") && !k.startsWith(SW_VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function isAiLibrary(url) {
  return url.hostname === "cdn.jsdelivr.net" &&
    (url.pathname.startsWith("/npm/@huggingface/transformers") || url.pathname.startsWith("/npm/onnxruntime-web"));
}

async function cacheFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(request, MATCH);
  if (hit) return hit;
  const res = await fetch(request);
  if (res.ok) cache.put(request, res.clone());
  return res;
}

async function staleWhileRevalidate(request) {
  const cache = await caches.open(SHELL);
  const hit = await cache.match(request, { ignoreSearch: true, ignoreVary: true });
  const update = fetch(request).then((res) => {
    if (res.ok) cache.put(request, res.clone());
    return res;
  }).catch(() => null);
  return hit || (await update) || Response.error();
}

async function networkFirst(request, fallbackUrl) {
  const cache = await caches.open(RUNTIME);
  try {
    const res = await fetch(request);
    if (res.ok) cache.put(fallbackUrl || request, res.clone());
    return res;
  } catch {
    const hit = (await cache.match(fallbackUrl || request, MATCH)) || (await caches.match(fallbackUrl || request, MATCH));
    return hit || Response.error();
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);

  if (isAiLibrary(url)) { event.respondWith(cacheFirst(request, AI_LIB)); return; }
  if (url.origin !== self.location.origin) return;

  // Seule la page de l'application (« / ») est gardée pour le hors-ligne. Les autres pages du serveur
  // (/docs, /api…) passent par le réseau sans toucher au cache, sinon elles remplaceraient l'application.
  if (request.mode === "navigate") {
    if (url.pathname === "/") event.respondWith(networkFirst(request, "/"));
    return;
  }
  if (url.pathname === "/web/config") { event.respondWith(networkFirst(request)); return; }
  // Figures des manuels : gardées après la première lecture, pour relire une leçon hors-ligne.
  if (url.pathname.startsWith("/media/")) { event.respondWith(cacheFirst(request, RUNTIME)); return; }
  if (url.pathname.startsWith("/web/") || url.pathname === "/manifest.webmanifest") {
    event.respondWith(staleWhileRevalidate(request));
  }
  // Les autres appels (questions, chapitres, espace enseignant) passent toujours par le réseau :
  // hors-ligne, l'application répond elle-même avec le pack téléchargé.
});

// Un rappel du planning touché dans la barre de notifications : on ouvre (ou on remet devant) l'application.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((list) => {
      const open = list.find((c) => new URL(c.url).pathname === "/");
      return open ? open.focus() : self.clients.openWindow("/");
    })
  );
});
