/* Offline support: app shell cached on install, map tiles cached as you look at them (or when you tap Save offline). */
const SHELL = 'sfc-shell-v2', DATA = 'sfc-data', TILES = 'sfc-tiles', MAX_TILES = 4000;
const FILES = ['./', 'index.html', 'app.css', 'app.js', 'depth.js', 'vendor/leaflet.js', 'vendor/leaflet.css', 'manifest.webmanifest',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/apple-touch-icon.png', 'data/spots.json', 'data/app.json'];
const TILE_HOSTS = ['gis.charttools.noaa.gov', 'gis.ngdc.noaa.gov'];

self.addEventListener('install', e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys()
  .then(ks => Promise.all(ks.filter(k => ![SHELL, DATA, TILES].includes(k)).map(k => caches.delete(k))))
  .then(() => self.clients.claim())));

async function trim() {
  const c = await caches.open(TILES), keys = await c.keys();
  for (let i = 0; i < keys.length - MAX_TILES; i++) await c.delete(keys[i]);   // oldest first
}
let puts = 0;
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const u = new URL(req.url);
  if (TILE_HOSTS.includes(u.hostname)) {
    if (u.pathname.endsWith('/identify')) return;                     // depth lookups need the network
    e.respondWith(caches.open(TILES).then(async c => {
      const hit = await c.match(req); if (hit) return hit;
      try { const r = await fetch(req); if (r.ok || r.type === 'opaque') { await c.put(req, r.clone()); if (++puts % 200 === 0) trim(); } return r; }
      catch (err) { return Response.error(); }
    }));
    return;
  }
  if (u.origin !== location.origin) return;
  if (u.pathname.endsWith('/data/app.json') || u.pathname.endsWith('/data/currents.json')) {   // newest data when online, last good copy offline
    e.respondWith(fetch(req).then(r => { const cp = r.clone(); caches.open(DATA).then(c => c.put(req, cp)); return r; })
      .catch(() => caches.match(req, { ignoreSearch: true })));
    return;
  }
  e.respondWith(caches.match(req, { ignoreSearch: true }).then(hit => {
    const net = fetch(req).then(r => { if (r.ok) { const cp = r.clone(); caches.open(SHELL).then(c => c.put(req, cp)); } return r; }).catch(() => hit);
    return hit || net;
  }));
});
