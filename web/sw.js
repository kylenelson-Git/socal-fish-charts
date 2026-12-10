/* Offline support: app shell cached on install, map and depth tiles cached as you look at them (or when you tap Save offline).
   Tiles are fetched with CORS, so the cache stores real responses (opaque ones count as megabytes each against storage). */
const SHELL = 'sfc-shell-v92', DATA = 'sfc-data', TILES = 'sfc-tiles2', KEEP = 'sfc-keep', KEEP_ALL = 'sfc-keep-all', OCR = 'sfc-ocr-7', MAX_TILES = 4000;   // OCR: the screenshot text reader (15 MB of big files that only change with its version, so they outlive app updates)   // KEEP_ALL: "Save the whole map"   // KEEP: the tiles "Ready for the boat" saved (never trimmed; the page manages it)
const FILES = ['./', 'index.html', 'app.css', 'app.js', 'depth.js', 'relief.js', 'depthwork.js', 'native.js', 'vendor/leaflet.js', 'vendor/leaflet.css', 'manifest.webmanifest',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/apple-touch-icon.png', 'data/spots.json', 'data/app.json', 'data/mpa.json', 'data/structure.json', 'data/blocks.json', 'data/places.json', 'data/rock.json', 'data/usgs.json', 'data/bottom.json', 'data/zones.json', 'data/grounds.json', 'privacy.html'];
const TILE_HOSTS = ['gis.charttools.noaa.gov', 'gis.ngdc.noaa.gov', 'basemap.nationalmap.gov'];   // not Esri's imagery: its terms allow offline use only through Esri's own packages, so its tiles are never kept

// install fetches every file fresh from the server (cache: 'reload'), so a new version never picks up old copies from the browser's HTTP cache
self.addEventListener('install', e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES.map(f => new Request(f, { cache: 'reload' })))).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys()   // drops old caches, including v0.1's opaque tile cache
  .then(ks => Promise.all(ks.filter(k => ![SHELL, DATA, TILES, KEEP, KEEP_ALL, OCR].includes(k)).map(k => caches.delete(k))))
  // v0.6.7 loads relief as JPEG: the old PNG relief tiles (about 10x bigger) will never be asked for again
  .then(() => caches.open(TILES)).then(c => c.keys().then(ks => Promise.all(ks.filter(r => r.url.includes('DEM_global_mosaic_hillshade') && r.url.includes('format=png')).map(r => c.delete(r)))))
  .catch(() => {})
  .then(() => self.clients.claim())));
// a copy served because the network failed is marked, so ↻ Refresh can say "no connection" instead of "up to date"
const saved = r => { if (!r) return r; const h = new Headers(r.headers); h.set('X-SFC-Saved', '1'); return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h }); };

const DATA_WAIT = 9000;   // how long the data may take to start answering before the saved copy is used (the iPhone app waits the same)
async function trim(extra = 0) {   // oldest first
  const c = await caches.open(TILES), keys = await c.keys(), n = keys.length - MAX_TILES + extra;
  for (let i = 0; i < n && i < keys.length; i++) await c.delete(keys[i]);
}
let puts = 0;
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const u = new URL(req.url);
  if (TILE_HOSTS.includes(u.hostname) || (u.origin === location.origin && u.pathname.includes('/tiles/usgs/'))) {   // the app's own depth tiles live with the map tiles
    if (u.pathname.endsWith('/identify')) return;                     // depth lookups need the network
    e.respondWith((async () => {
      const c = await caches.open(TILES);
      const hit = await c.match(req) || await caches.open(KEEP).then(k => k.match(req)) || await caches.open(KEEP_ALL).then(k => k.match(req)); if (hit) return hit;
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
  if (u.pathname.includes('/vendor/ocr/')) {   // the text reader: fetched once, then kept (ok.json is asked fresh when there's a network, so a missing reader is noticed)
    const fresh = u.pathname.endsWith('/ok.json');
    e.respondWith(caches.open(OCR).then(async c => { const hit = await c.match(req, { ignoreSearch: true }); if (hit && !fresh) return hit;
      try { const r = await fetch(req); if (r.ok) c.put(req, r.clone()).catch(() => {}); return r.ok || !hit ? r : hit; } catch (err) { return hit || Response.error(); } }));
    return;
  }
  if (/\/data\/(app|currents|curfc|now|history|wind|bait|landings|kelp|baja|storms)\.json$/.test(u.pathname) || u.pathname.includes('/tiles/kelp/')) {   // newest data when online, last good copy offline (kelp: rebuilt weekly)
    // v0.18.4: the last good copy comes from the data cache first (the copy saved at install can be older), and a network that
    // hasn't answered in 9 seconds (a weak signal offshore) gives way to it, as in the iPhone app; the answer, if it ever comes,
    // still updates the saved copy for next time. With no saved copy there's nothing to fall back on, so it keeps waiting.
    const last = () => caches.open(DATA).then(c => c.match(req, { ignoreSearch: true })).then(hit => hit || caches.match(req, { ignoreSearch: true })).then(saved);
    const net = fetch(req).then(r => {
      if (!r.ok) return last().then(hit => hit || r);   // a server hiccup (404/500 during a deploy) never replaces the last good copy
      const cp = r.clone(); e.waitUntil(caches.open(DATA).then(c => c.put(req, cp)).catch(() => {})); return r;
    });
    e.waitUntil(net.then(() => {}, () => {}));
    e.respondWith(new Promise(done => {
      const slow = setTimeout(() => last().then(hit => { if (hit) done(hit); }).catch(() => {}), DATA_WAIT);
      net.then(r => { clearTimeout(slow); done(r); }, () => { clearTimeout(slow); last().then(hit => done(hit || Response.error()), () => done(Response.error())); });
    }));
    return;
  }
  e.respondWith(caches.match(req, { ignoreSearch: true }).then(hit => {
    const net = fetch(req).then(r => { if (r.ok) { const cp = r.clone(); caches.open(SHELL).then(c => c.put(req, cp)).catch(() => {}); } return r; }).catch(() => hit);
    return hit || net;
  }));
});
