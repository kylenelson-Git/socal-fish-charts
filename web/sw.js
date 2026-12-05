/* Offline support: app shell cached on install, map and depth tiles cached as you look at them (or when you tap Save offline).
   Tiles are fetched with CORS, so the cache stores real responses (opaque ones count as megabytes each against storage). */
const SHELL = 'sfc-shell-v13', DATA = 'sfc-data', TILES = 'sfc-tiles2', MAX_TILES = 4000;
const FILES = ['./', 'index.html', 'app.css', 'app.js', 'depth.js', 'native.js', 'vendor/leaflet.js', 'vendor/leaflet.css', 'manifest.webmanifest',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/apple-touch-icon.png', 'data/spots.json', 'data/app.json', 'data/mpa.json', 'data/structure.json', 'data/blocks.json', 'privacy.html'];
const TILE_HOSTS = ['gis.charttools.noaa.gov', 'gis.ngdc.noaa.gov'];

// install fetches every file fresh from the server (cache: 'reload'), so a new version never picks up old copies from the browser's HTTP cache
self.addEventListener('install', e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES.map(f => new Request(f, { cache: 'reload' })))).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys()   // drops old caches, including v0.1's opaque tile cache
  .then(ks => Promise.all(ks.filter(k => ![SHELL, DATA, TILES].includes(k)).map(k => caches.delete(k))))
  .then(() => self.clients.claim())));

async function trim(extra = 0) {   // oldest first
  const c = await caches.open(TILES), keys = await c.keys(), n = keys.length - MAX_TILES + extra;
  for (let i = 0; i < n && i < keys.length; i++) await c.delete(keys[i]);
}
let puts = 0;
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const u = new URL(req.url);
  if (TILE_HOSTS.includes(u.hostname)) {
    if (u.pathname.endsWith('/identify')) return;                     // depth lookups need the network
    e.respondWith((async () => {
      const c = await caches.open(TILES);
      const hit = await c.match(req); if (hit) return hit;
      let r;
      try { r = await fetch(req); } catch (err) { return Response.error(); }
      if (r.ok && r.type !== 'opaque') {                              // a failed cache write never costs the user the tile
        e.waitUntil(c.put(req, r.clone()).then(() => { if (++puts % 200 === 0) return trim(); }).catch(() => trim(500)));
      }
      return r;
    })());
    return;
  }
  if (u.origin !== location.origin) return;
  if (/\/data\/(app|currents|now|history)\.json$/.test(u.pathname)) {   // newest data when online, last good copy offline
    e.respondWith(fetch(req).then(r => { const cp = r.clone(); caches.open(DATA).then(c => c.put(req, cp)).catch(() => {}); return r; })
      .catch(() => caches.match(req, { ignoreSearch: true })));
    return;
  }
  e.respondWith(caches.match(req, { ignoreSearch: true }).then(hit => {
    const net = fetch(req).then(r => { if (r.ok) { const cp = r.clone(); caches.open(SHELL).then(c => c.put(req, cp)).catch(() => {}); } return r; }).catch(() => hit);
    return hit || net;
  }));
});
