/* Offline support: app shell cached on install, map and depth tiles cached as you look at them (or when you tap Save offline).
   Tiles are fetched with CORS, so the cache stores real responses (opaque ones count as megabytes each against storage). */
// Another site's build writes the next line: a name made from its files' contents, its own files to keep, and path starts that are never kept or answered here
const SITE = { build: '', files: [], skip: [] };
// tools/app_sums.py writes the next line when the app is sent out: what each file of this version must be. Empty: nothing is compared
const SUMS = {};
const SHELL = 'sfc-shell-v173' + (SITE.build && `-${SITE.build}`), DATA = 'sfc-data', TILES = 'sfc-tiles2', KEEP = 'sfc-keep', KEEP_ALL = 'sfc-keep-all', OCR = 'sfc-ocr-7', MAX_TILES = 4000;   // OCR: the screenshot text reader (15 MB of big files that only change with its version, so they outlive app updates)   // KEEP_ALL: "Save the whole map"   // KEEP: the tiles "Ready for the boat" saved (never trimmed; the page manages it)
const FISH = ['fish/albacore-360.webp', 'fish/albacore-96.webp', 'fish/barracuda-360.webp', 'fish/barracuda-96.webp', 'fish/black-sea-bass-360.webp', 'fish/black-sea-bass-96.webp', 'fish/bluefin-tuna-360.webp', 'fish/bluefin-tuna-96.webp', 'fish/bocaccio-360.webp', 'fish/bocaccio-96.webp', 'fish/bonefish-360.webp', 'fish/bonefish-96.webp', 'fish/bonito-360.webp', 'fish/bonito-96.webp', 'fish/calico-bass-360.webp', 'fish/calico-bass-96.webp', 'fish/chinook-salmon-360.webp', 'fish/chinook-salmon-96.webp', 'fish/coho-salmon-360.webp', 'fish/coho-salmon-96.webp', 'fish/crab-360.webp', 'fish/crab-96.webp', 'fish/dorado-360.webp', 'fish/dorado-96.webp', 'fish/fish.svg', 'fish/halibut-360.webp', 'fish/halibut-96.webp', 'fish/leopard-shark-360.webp', 'fish/leopard-shark-96.webp', 'fish/lingcod-360.webp', 'fish/lingcod-96.webp', 'fish/mackerel-360.webp', 'fish/mackerel-96.webp', 'fish/mako-shark-360.webp', 'fish/mako-shark-96.webp', 'fish/ocean-whitefish-360.webp', 'fish/ocean-whitefish-96.webp', 'fish/opah-360.webp', 'fish/opah-96.webp', 'fish/rockfish-360.webp', 'fish/rockfish-96.webp', 'fish/sand-bass-360.webp', 'fish/sand-bass-96.webp', 'fish/sardine-360.webp', 'fish/sardine-96.webp', 'fish/sculpin-360.webp', 'fish/sculpin-96.webp', 'fish/sheephead-360.webp', 'fish/sheephead-96.webp', 'fish/skipjack-360.webp', 'fish/skipjack-96.webp', 'fish/spiny-lobster-360.webp', 'fish/spiny-lobster-96.webp', 'fish/spotted-bay-bass-360.webp', 'fish/spotted-bay-bass-96.webp', 'fish/squid-360.webp', 'fish/squid-96.webp', 'fish/striped-bass-360.webp', 'fish/striped-bass-96.webp', 'fish/striped-marlin-360.webp', 'fish/striped-marlin-96.webp', 'fish/swordfish-360.webp', 'fish/swordfish-96.webp', 'fish/thresher-shark-360.webp', 'fish/thresher-shark-96.webp', 'fish/triggerfish-360.webp', 'fish/triggerfish-96.webp', 'fish/vermilion-rockfish-360.webp', 'fish/vermilion-rockfish-96.webp', 'fish/wahoo-360.webp', 'fish/wahoo-96.webp', 'fish/white-seabass-360.webp', 'fish/white-seabass-96.webp', 'fish/yellowfin-tuna-360.webp', 'fish/yellowfin-tuna-96.webp', 'fish/yellowtail-360.webp', 'fish/yellowtail-96.webp'];   // the fish drawings, kept for offline use; this line is written by tools/make_fish_art.py
const FILES = ['icons/ui/alerts-48.webp', 'icons/ui/alerts-96.webp', 'icons/ui/bait-48.webp', 'icons/ui/bait-96.webp', 'icons/ui/boat-48.webp', 'icons/ui/boat-96.webp', 'icons/ui/bottom-48.webp', 'icons/ui/bottom-96.webp', 'icons/ui/camera-48.webp', 'icons/ui/camera-96.webp', 'icons/ui/catch-48.webp', 'icons/ui/catch-96.webp', 'icons/ui/chart-48.webp', 'icons/ui/chart-96.webp', 'icons/ui/chat-48.webp', 'icons/ui/chat-96.webp', 'icons/ui/fishing-48.webp', 'icons/ui/fishing-96.webp', 'icons/ui/groups-48.webp', 'icons/ui/groups-96.webp', 'icons/ui/hotbite-48.webp', 'icons/ui/hotbite-96.webp', 'icons/ui/layers-48.webp', 'icons/ui/layers-96.webp', 'icons/ui/locate-48.webp', 'icons/ui/locate-96.webp', 'icons/ui/mark-48.webp', 'icons/ui/mark-96.webp', 'icons/ui/more-48.webp', 'icons/ui/more-96.webp', 'icons/ui/satellite-48.webp', 'icons/ui/satellite-96.webp', 'icons/ui/settings-48.webp', 'icons/ui/settings-96.webp', 'icons/ui/spot-48.webp', 'icons/ui/spot-96.webp', 'icons/ui/sun-48.webp', 'icons/ui/sun-96.webp', 'icons/ui/temps-48.webp', 'icons/ui/temps-96.webp', 'icons/ui/tide-48.webp', 'icons/ui/tide-96.webp', 'icons/ui/tripplan-48.webp', 'icons/ui/tripplan-96.webp', 'icons/ui/water-48.webp', 'icons/ui/water-96.webp', 'icons/ui/wind-48.webp', 'icons/ui/wind-96.webp', 'icons/ui/rod-400.webp', './', 'index.html', 'app.css', 'app.js', 'depth.js', 'relief.js', 'depthwork.js', 'native.js', 'vendor/leaflet.js', 'vendor/leaflet.css', 'manifest.webmanifest',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/apple-touch-icon.png', 'icons/maskable-512.png', 'icons/tab-32.png', 'fonts/oswald-latin-600-normal.woff2', 'fonts/oswald-latin-700-normal.woff2', 'fonts/barlow-latin-500-normal.woff2', 'fonts/barlow-latin-600-normal.woff2', 'boot.js', 'home.js', 'pages.js', 'logpage.js', 'home.css', 'logpage.css', 'friends.js', 'friends.css', 'data/spots.json', 'data/app.json', 'data/mpa.json', 'data/structure.json', 'data/pipes.json', 'data/blocks.json', 'data/places.json', 'data/rock.json', 'data/usgs.json', 'data/bottom.json', 'data/zones.json', 'data/grounds.json', 'privacy.html', 'fish.js', 'fish.css'].concat(FISH);
const PUSH = 'sfc-push';
// The app's files are one set, named by SHELL: all of them are fetched when a new version comes, none is changed after that, and a request is answered
// from this version's set only, never from the notifications' cache: it holds the group keys, and every site at this address shares the storage. Data files are fetched beside the set: one that fails never holds back an update, but a first install waits for them all.
const ALL = FILES.concat(SITE.files), SET = ALL.filter(f => !f.startsWith('data/')), pathOf = f => new URL(f, location).pathname;
const NAMES = p => [p, ...(p.endsWith('/index.html') ? [p.slice(0, -10)] : p.endsWith('.html') ? [p.slice(0, -5)] : p.endsWith('/') ? [p + 'index.html'] : /\/[^/.]+$/.test(p) ? [p + '.html'] : [])];   // a page's two addresses: some servers send privacy.html on to privacy
const LISTED = new Set(SET.flatMap(f => NAMES(pathOf(f))));
const isHtml = r => /^text\/html\b/i.test(r.headers.get('Content-Type') || ''), isPage = p => /(\/|\.html|\/[^/.]+)$/.test(p);
const wrong = (r, p) => isHtml(r) && !isPage(p);   // a missing file answered with a page
const copyOf = async r => new Response(await r.blob(), { status: r.status, statusText: r.statusText, headers: r.headers });   // a plain copy: one that came by a redirect can't open a page
const readable = async (r, p) => { if (!p.endsWith('.json')) return !wrong(r, p); try { JSON.parse(await r.clone().text()); return true; } catch (e) { return false; } };
async function shellHit(u) {   // (the rock tiles that "Ready for the boat" and "Save the whole map" kept are in the tile caches)
  for (const k of LISTED.has(u.pathname) ? [SHELL] : [SHELL, KEEP, KEEP_ALL, TILES]) { const c = await caches.open(k); for (const p of NAMES(u.pathname)) { const hit = await c.match(new URL(p, location), { ignoreSearch: true }); if (hit) return hit; } }
  return undefined;
}
const within = (ms, f) => { const a = new AbortController(), t = setTimeout(() => a.abort(), ms); return f(a.signal).finally(() => clearTimeout(t)); };
const TILE_HOSTS = ['gis.charttools.noaa.gov', 'gis.ngdc.noaa.gov', 'basemap.nationalmap.gov'];   // not Esri's imagery: its terms allow offline use only through Esri's own packages, so its tiles are never kept

const right = async (f, r) => { const want = SUMS[f === './' ? 'index.html' : f]; if (!want) return true;   // an old file under the new number (a delivery server that lags): the next check tries again
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256', await r.clone().arrayBuffer()))].map(b => b.toString(16).padStart(2, '0')).join('') === want; };
async function sameSite() {   // is the site still sending this version?
  const now = await fetch('sw.js', { cache: 'reload' }).then(r => r.ok ? r.text() : ''), name = /^sfc-shell-v\d+/.exec(SHELL)[0];
  if (now && !(now.includes(name) && now.includes(SITE.build))) throw new Error('the site changed meanwhile');   // files of two versions: the next check starts over
}
// install fetches every file fresh from the server (cache: 'reload'), so a new version never picks up old copies from the browser's HTTP cache
async function keepSet(cache = 'reload') {
  const got = await Promise.all(SET.map(async f => { const q = new Request(f, { cache }), r = await fetch(q); if (!r.ok || wrong(r, pathOf(f))) throw new Error(`${f}: ${r.status}`); const cp = await copyOf(r); if (!await right(f, cp)) throw new Error(`${f}: not this version's`); return [q, cp]; }));
  await sameSite(); const c = await caches.open(SHELL); await Promise.all(got.map(([q, r]) => c.put(q, r)));
}
async function keepData(f) {   // one that can't be had, or read, keeps the copy from the version before; with none (a first install), the install fails and is tried again
  const c = await caches.open(SHELL); let old; for (const k of [DATA, SHELL, ...(await caches.keys()).filter(k => k.startsWith('sfc-shell-') && k !== SHELL)]) old = old || await (await caches.open(k)).match(f, { ignoreSearch: true });
  const get = async signal => { const r = await fetch(new Request(f, { cache: 'reload', signal })); if (!old && (r.status === 401 || r.status === 402)) return null;   // not for this phone: the app says so
    if (!r.ok || !await readable(r, pathOf(f))) throw new Error(`${f}: ${r.status}`); return copyOf(r); };
  let r; try { r = await (old ? within(30000, get) : get()); } catch (e) { if (!old) throw e; r = old; }
  if (r) await c.put(f, r);
}
const keepAll = cache => Promise.all([keepSet(cache), ...ALL.filter(f => f.startsWith('data/')).map(keepData)]);
self.addEventListener('install', e => e.waitUntil(keepAll().then(() => self.skipWaiting())));
// this version's files can be thrown away while it runs (another app at this address clears what it doesn't know): the first one missed brings the whole set back, once at a time
let mending = null;
const mend = () => mending = mending || sameSite().then(() => keepAll('no-cache')).catch(() => {}).then(() => { mending = null; });
self.addEventListener('activate', e => e.waitUntil(caches.keys()   // drops old caches, including v0.1's opaque tile cache
  .then(ks => Promise.all(ks.filter(k => ![SHELL, DATA, TILES, KEEP, KEEP_ALL, OCR, PUSH].includes(k)).map(k => caches.delete(k))))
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
  if (u.origin === location.origin && SITE.skip.some(s => u.pathname.startsWith(s))) return;   // another site's server: always asked, never kept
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
  if (/\/data\/(app|currents|curfc|pastcur|now|history|wind|bait|landings|kelp|baja|storms|accuracy)\.json$/.test(u.pathname) || u.pathname.includes('/tiles/kelp/')) {   // newest data when online, last good copy offline (kelp: rebuilt weekly)
    // v0.18.4: the last good copy comes from the data cache first (the copy saved at install can be older), and a network that
    // hasn't answered in 9 seconds (a weak signal offshore) gives way to it, as in the iPhone app; the answer, if it ever comes,
    // still updates the saved copy for next time. With no saved copy there's nothing to fall back on, so it keeps waiting.
    const last = () => caches.open(DATA).then(c => c.match(req, { ignoreSearch: true })).then(hit => hit || caches.match(req, { ignoreSearch: true })).then(saved);
    const net = fetch(req).then(r => {
      if (r.status === 401 || r.status === 402) return r;   // another site's server says sign in, or not in the plan: the app says so, and the last good copy is neither shown nor lost
      if (!r.ok || wrong(r, u.pathname)) return last().then(hit => hit || (r.ok ? Response.error() : r));   // a server hiccup (404/500 during a deploy) never replaces the last good copy
      const cp = r.clone(); e.waitUntil(readable(cp, u.pathname).then(async ok => { if (!ok) return; const c = await caches.open(DATA);
        if (r.headers.get('X-SFC-Saved') == null || !await c.match(req, { ignoreSearch: true })) await c.put(req, cp); }).catch(() => {}));   // (one the server itself calls old doesn't replace a newer one)
      return r;
    });
    e.waitUntil(net.then(() => {}, () => {}));
    e.respondWith(new Promise(done => {
      const slow = setTimeout(() => last().then(hit => { if (hit) done(hit); }).catch(() => {}), DATA_WAIT);
      net.then(r => { clearTimeout(slow); done(r); }, () => { clearTimeout(slow); last().then(hit => done(hit || Response.error()), () => done(Response.error())); });
    }));
    return;
  }
  if (u.pathname.includes('/data/past/')) return;   // the Log book's past-day files: asked fresh each time, used once, never kept (they'd fill the phone and hide updates)
  e.respondWith(shellHit(u).then(hit => {
    if (LISTED.has(u.pathname)) { if (!hit) e.waitUntil(mend()); return hit || fetch(req); }   // the set stays as it was installed
    const net = fetch(req).then(r => { if (r.ok) { const cp = r.clone(); e.waitUntil(readable(cp, u.pathname).then(async ok => { if (ok) await (await caches.open(SHELL)).put(req, await copyOf(cp)); }).catch(() => {})); } return r; }).catch(() => hit || Response.error());
    if (hit) e.waitUntil(net); return hit || net;
  }));
});

// ---------- notifications (v0.23): a new chat message or hot bite from a code group, with the app closed ----------
// The server sends the group's message still scrambled; it's unscrambled here with the group's key (left by the page in the
// "sfc-push" cache) to show who said what. Without the key (notifications just turned off, or the group left) it says only that
// something new came in. Every push shows a notification: browsers require it. Tapping one opens that chat, or the bite on the map.
const ub = s => Uint8Array.from(atob(String(s).replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
const clip = (s, n) => (typeof s === 'string' ? s : '').replace(/[\u0000-\u001f\u007f]+/g, ' ').trim().slice(0, n);
async function pushNote(d) {
  if (!d || typeof d.g !== 'string' || !/^[\w-]{22}$/.test(d.g)) return { title: 'Saltwater Dashboard', body: 'Something new in your code group', tag: 'sfc', url: './' };
  const bite = d.k === 'bite', url = bite ? `./#bite=${d.g}${/^[\w-]{1,40}$/.test(d.id || '') ? ':' + d.id : ''}` : `./#chat=${d.g}`;
  let book = null, g = null; try { const r = await (await caches.open(PUSH)).match('push.json'); book = r && await r.json(); g = book && book.g[d.g]; } catch (err) { g = null; }
  const pal = !!g && g.f === 1;   // v0.30: a friend (g.n is their name): "Bennett: …", not as a group's
  const name = g ? clip(g.n, 40) || (pal ? 'Your friend' : 'Your group') : 'Your code group';
  // v0.23.1: each hot bite its own notification; a group's chat one notification that counts what came in
  const tag = bite ? `bite:${d.g}:${/^[\w-]{1,40}$/.test(d.id || '') ? d.id : 'x'}` : `chat:${d.g}`;
  let n = 1; if (!bite) try { const prev = await self.registration.getNotifications({ tag }); if (prev.length) n = ((prev[0].data && prev[0].data.n) || 1) + 1; } catch (err) { n = 1; }
  const out = { title: `${bite ? '🔥' : '💬'} ${name}${n > 1 ? ` · ${n} new` : ''}`, body: bite ? 'New hot bite' : 'New message', tag, url, n };
  if (pal) out.title = `${bite ? '🔥' : '💬'} Friend${n > 1 ? ` · ${n} new` : ''}`, out.body = `${bite ? 'New hot bite' : 'New message'} from ${name}`;   // (the words, below, read "Bennett: …")
  if (!g || book.w === false || typeof d.ct !== 'string' || typeof d.iv !== 'string') return out;   // w: off = the words stay in the app
  try {
    const key = await crypto.subtle.importKey('raw', ub(g.k), 'AES-GCM', false, ['decrypt']);
    const m = JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: ub(d.iv), additionalData: new TextEncoder().encode(bite ? d.g : `chat:${d.g}`) }, key, ub(d.ct))));
    const by = clip((g.ms && /^[\w-]{16}$/.test(d.m || '') && g.ms[d.m]) || (pal ? g.n : '') || m.by, 30) || 'Someone';   // the member list's name for the sender
    if (bite) { const c = Math.round(+m.c) || 0; out.body = `${by}: ${clip(m.sp, 40) || 'Fish'}${c > 0 ? ' ×' + c : ''}${clip(m.note, 120) ? ' · ' + clip(m.note, 120) : ''}`; }
    else out.body = `${by}: ${m.g && typeof m.g === 'object' ? `📨 Invite to “${clip(m.g.n, 40) || 'a code group'}”` : clip(m.x, 240)}`;   // v0.30: a group invite from a friend reads as one, never its link (the group's key)
  } catch (err) { /* not this group's key: the plain line stays */ }
  return out;
}
self.addEventListener('push', e => e.waitUntil((async () => {
  let d = null; try { d = e.data ? e.data.json() : null; } catch (err) { d = null; }
  const n = await pushNote(d);
  await self.registration.showNotification(n.title, { body: n.body, tag: n.tag, renotify: true, icon: 'icons/icon-192.png', badge: 'icons/icon-192.png', data: { url: n.url, n: n.n || 1 } });
  for (const w of await self.clients.matchAll({ type: 'window' })) w.postMessage({ sfc: 'push', g: d && d.g, k: d && d.k });   // an open app checks now
})()));
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || './', self.registration.scope).href;
  e.waitUntil((async () => {
    for (const w of await self.clients.matchAll({ type: 'window', includeUncontrolled: true })) if (w.url.startsWith(self.registration.scope)) {
      try { await w.focus(); } catch (err) { /* refused: the message still goes */ }
      w.postMessage({ sfc: 'open', url }); return;
    }
    await self.clients.openWindow(url);
  })());
});
// the browser replaced or dropped this phone's push address: an open app checks now (and tells its groups the new one, or says notifications stopped)
self.addEventListener('pushsubscriptionchange', e => e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(ws => ws.forEach(w => w.postMessage({ sfc: 'subchange' })))));
