/* Offline support: app shell cached on install, map and depth tiles cached as you look at them (or when you tap Save offline).
   Tiles are fetched with CORS, so the cache stores real responses (opaque ones count as megabytes each against storage). */
// Another site's build writes the next line: a name made from its files' contents, its own files to keep, and path starts that are never kept or answered here
const SITE = { build: '', files: [], skip: [] };
// tools/app_sums.py writes the next line when the app is sent out: what each file of this version must be. Empty: nothing is compared
const SUMS = {};
const SHELL = 'sfc-shell-v222' + (SITE.build && `-${SITE.build}`), DATA = 'sfc-data', TILES = 'sfc-tiles2', KEEP = 'sfc-keep', KEEP_ALL = 'sfc-keep-all', OCR = 'sfc-ocr-7', MAX_TILES = 4000;   // OCR: the screenshot text reader (15 MB of big files that only change with its version, so they outlive app updates)   // KEEP_ALL: "Save the whole map"   // KEEP: the tiles "Ready for the boat" saved (never trimmed; the page manages it)
const FISH = ['fish/albacore-360.webp', 'fish/albacore-96.webp', 'fish/barracuda-360.webp', 'fish/barracuda-96.webp', 'fish/black-sea-bass-360.webp', 'fish/black-sea-bass-96.webp', 'fish/bluefin-tuna-360.webp', 'fish/bluefin-tuna-96.webp', 'fish/bocaccio-360.webp', 'fish/bocaccio-96.webp', 'fish/bonefish-360.webp', 'fish/bonefish-96.webp', 'fish/bonito-360.webp', 'fish/bonito-96.webp', 'fish/calico-bass-360.webp', 'fish/calico-bass-96.webp', 'fish/chinook-salmon-360.webp', 'fish/chinook-salmon-96.webp', 'fish/coho-salmon-360.webp', 'fish/coho-salmon-96.webp', 'fish/crab-360.webp', 'fish/crab-96.webp', 'fish/dorado-360.webp', 'fish/dorado-96.webp', 'fish/fish.svg', 'fish/halibut-360.webp', 'fish/halibut-96.webp', 'fish/leopard-shark-360.webp', 'fish/leopard-shark-96.webp', 'fish/lingcod-360.webp', 'fish/lingcod-96.webp', 'fish/mackerel-360.webp', 'fish/mackerel-96.webp', 'fish/mako-shark-360.webp', 'fish/mako-shark-96.webp', 'fish/ocean-whitefish-360.webp', 'fish/ocean-whitefish-96.webp', 'fish/opah-360.webp', 'fish/opah-96.webp', 'fish/rockfish-360.webp', 'fish/rockfish-96.webp', 'fish/sand-bass-360.webp', 'fish/sand-bass-96.webp', 'fish/sardine-360.webp', 'fish/sardine-96.webp', 'fish/sculpin-360.webp', 'fish/sculpin-96.webp', 'fish/sheephead-360.webp', 'fish/sheephead-96.webp', 'fish/skipjack-360.webp', 'fish/skipjack-96.webp', 'fish/spiny-lobster-360.webp', 'fish/spiny-lobster-96.webp', 'fish/spotted-bay-bass-360.webp', 'fish/spotted-bay-bass-96.webp', 'fish/squid-360.webp', 'fish/squid-96.webp', 'fish/striped-bass-360.webp', 'fish/striped-bass-96.webp', 'fish/striped-marlin-360.webp', 'fish/striped-marlin-96.webp', 'fish/swordfish-360.webp', 'fish/swordfish-96.webp', 'fish/thresher-shark-360.webp', 'fish/thresher-shark-96.webp', 'fish/triggerfish-360.webp', 'fish/triggerfish-96.webp', 'fish/vermilion-rockfish-360.webp', 'fish/vermilion-rockfish-96.webp', 'fish/wahoo-360.webp', 'fish/wahoo-96.webp', 'fish/white-seabass-360.webp', 'fish/white-seabass-96.webp', 'fish/yellowfin-tuna-360.webp', 'fish/yellowfin-tuna-96.webp', 'fish/yellowtail-360.webp', 'fish/yellowtail-96.webp'];   // the fish drawings, kept for offline use; this line is written by tools/make_fish_art.py
const FILES = ['icons/bait-boat.webp', 'icons/ui/alerts-48.webp', 'icons/ui/alerts-96.webp', 'icons/ui/bait-48.webp', 'icons/ui/bait-96.webp', 'icons/ui/boat-48.webp', 'icons/ui/boat-96.webp', 'icons/ui/bottom-48.webp', 'icons/ui/bottom-96.webp', 'icons/ui/camera-48.webp', 'icons/ui/camera-96.webp', 'icons/ui/catch-48.webp', 'icons/ui/catch-96.webp', 'icons/ui/chart-48.webp', 'icons/ui/chart-96.webp', 'icons/ui/chat-48.webp', 'icons/ui/chat-96.webp', 'icons/ui/fishing-48.webp', 'icons/ui/fishing-96.webp', 'icons/ui/groups-48.webp', 'icons/ui/groups-96.webp', 'icons/ui/hotbite-48.webp', 'icons/ui/hotbite-96.webp', 'icons/ui/layers-48.webp', 'icons/ui/layers-96.webp', 'icons/ui/locate-48.webp', 'icons/ui/locate-96.webp', 'icons/ui/mark-48.webp', 'icons/ui/mark-96.webp', 'icons/ui/more-48.webp', 'icons/ui/more-96.webp', 'icons/ui/satellite-48.webp', 'icons/ui/satellite-96.webp', 'icons/ui/settings-48.webp', 'icons/ui/settings-96.webp', 'icons/ui/spot-48.webp', 'icons/ui/spot-96.webp', 'icons/ui/sun-48.webp', 'icons/ui/sun-96.webp', 'icons/ui/temps-48.webp', 'icons/ui/temps-96.webp', 'icons/ui/tide-48.webp', 'icons/ui/tide-96.webp', 'icons/ui/tripplan-48.webp', 'icons/ui/tripplan-96.webp', 'icons/ui/water-48.webp', 'icons/ui/water-96.webp', 'icons/ui/wind-48.webp', 'icons/ui/wind-96.webp', 'icons/ui/rod-400.webp', './', 'index.html', 'app.css', 'app.js', 'depth.js', 'relief.js', 'depthwork.js', 'native.js', 'vendor/leaflet.js', 'vendor/leaflet.css', 'manifest.webmanifest',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/apple-touch-icon.png', 'icons/maskable-512.png', 'icons/tab-32.png', 'icons/bottom-styles.webp', 'icons/bottom-3d.webp', 'fonts/oswald-latin-600-normal.woff2', 'fonts/oswald-latin-700-normal.woff2', 'fonts/barlow-latin-500-normal.woff2', 'fonts/barlow-latin-600-normal.woff2', 'boot.js', 'home.js', 'pages.js', 'logpage.js', 'home.css', 'logpage.css', 'friends.js', 'friends.css', 'data/spots.json', 'data/app.json', 'data/mpa.json', 'data/structure.json', 'data/pipes.json', 'data/blocks.json', 'data/places.json', 'data/rock.json', 'data/usgs.json', 'data/bottom.json', 'data/zones.json', 'data/grounds.json', 'privacy.html', 'terms.html', 'fish.js', 'drift.js', 'fish.css', 'woodcut.css', 'bottom3d.js', 'bottomlayer.js', 'bottomscreen.js', 'bottomscreen.css'].concat(FISH, SITE.files);
const PUSH = 'sfc-push';
const APP = '0.37.18';   // the VERSION in app.js that belongs to SHELL: change the two together (tools/test_offline_update.py compares them)
// The app's files are one set (requirements O1 and O7). They are gathered in a spare cache, and once all are there and belong together, a mark put in last makes that
// cache the set in use. A set without the mark is never served: one cut short waits aside, and the next opening fetches only what it still lacks. A file of a set in use is never replaced by itself, and a page gets all its files from one set.
const SPARE = SHELL + '-2', MARK = new URL('sfc-set.json', location).href, PART = new URL('sfc-part.json', location).href, at = f => new URL(f, location), isData = f => f.startsWith('data/');
// a page's two addresses: some servers send privacy.html on to privacy
const NAMES = p => p.endsWith('/index.html') ? [p.slice(0, -10)] : p.endsWith('.html') ? [p.slice(0, -5)] : p.endsWith('/') ? [p + 'index.html'] : /\/[^/.]+$/.test(p) ? [p + '.html'] : [];
const SET = FILES.filter(f => !isData(f)), LISTED = new Map([...SET.flatMap(f => NAMES(at(f).pathname).map(p => [p, at(f).href])), ...SET.map(f => [at(f).pathname, at(f).href])]);   // every address of a file of the set, and the one it is kept under
const CODE = SET.filter(f => f === './' || /\.(js|css|html|webmanifest)$|(^|\/)[^/.]+$/.test(f)), PIC = /\.(webp|png|woff2)$/;
const RECHECK = 15 * 60000, CALM = 8000, STALL = 30000;   // RECHECK: longer than the 10 minutes the content network may hand out an older file. CALM: the opening's own requests go first
let usingP = null;
const using = () => usingP || (usingP = (async () => {   // the set in use: { k: its cache, n: the higher of two is newer, at: when it was stored, ok: compared with the site since }
  let best = null;
  for (const k of [SHELL, SPARE]) if (await caches.has(k)) { const m = await (await caches.open(k)).match(MARK), j = m && await m.json(); if (j && (!best || j.n > best.n)) best = { ...j, k }; }
  return best;
})().catch(() => null));
const setMark = (c, j, k = MARK) => c.put(k, new Response(JSON.stringify(j), { headers: { 'Content-Type': 'application/json' } }));
async function readAll(r, alive) {   // the whole answer; alive() at every piece that arrives
  if (!r.body || !r.body.getReader) return new Uint8Array(await r.arrayBuffer());
  const rd = r.body.getReader(), got = []; let n = 0;
  for (;;) { const { done, value } = await rd.read(); if (done) break; alive(); got.push(value); n += value.length; }
  const b = new Uint8Array(n); n = 0; for (const v of got) { b.set(v, n); n += v.length; } return b;
}
const plain = (r, b) => { const h = new Headers(r.headers); h.delete('Content-Encoding'); h.delete('Content-Length'); return new Response(b, { status: r.status, statusText: r.statusText, headers: h }); };
function good(path, r, b) {   // what came is what was asked for: not a login page in a file's place, and data that can be read
  if (/^text\/html\b/i.test(r.headers.get('Content-Type') || '') && !/(\/|\.html|\/[^/.]+)$/.test(path)) return false;
  if ([at('./').pathname, at('index.html').pathname].includes(path) && !text(b).includes('app.js')) return false;   // the app's own page names its scripts, a login page doesn't
  if (path.endsWith('.json')) try {
    const data = JSON.parse(new TextDecoder().decode(b));
    // A bare {} must not displace a saved file. Empty lists can be a complete answer.
    if (data !== null && typeof data === 'object' && !Array.isArray(data) && Object.keys(data).length === 0) return false;
  } catch (e) { return false; }
  return b.length > 0;
}
const right = async (f, b) => { const want = SUMS[f === './' ? 'index.html' : f]; return !want || [...new Uint8Array(await crypto.subtle.digest('SHA-256', b))].map(x => x.toString(16).padStart(2, '0')).join('') === want; };   // an old file under the new number is refused; the next opening asks again
const refused = e => e.status === 401 || e.status === 402;   // another site's server: not for this phone, or not in the plan
function getter(cache, wait = STALL, beside = () => {}) {   // whole files, or an error; nothing at all arriving for 30 seconds ends every request of this getter. beside: another getter's, which these pieces keep going too
  const a = new AbortController(); let t = 0; const alive = () => { clearTimeout(t); t = setTimeout(() => a.abort(), wait); beside(); }; alive();
  const get = async f => { const r = await fetch(new Request(f, { cache }), { signal: a.signal }); alive(); if (!r.ok) throw Object.assign(new Error(`${f}: ${r.status}`), { status: r.status }); const b = await readAll(r, alive); if (!good(at(f).pathname, r, b) || !await right(f, b)) throw new Error(`${f}: not the file`); return { f, r, b }; };
  const size = async f => { const r = await fetch(new Request(f, { method: 'HEAD', cache: 'no-store' }), { signal: a.signal }); alive(); return r.ok && !r.headers.get('Content-Encoding') ? +r.headers.get('Content-Length') || 0 : 0; };   // a picture's size, without the picture
  return { get, size, alive, stop: () => { clearTimeout(t); a.abort(); } };
}
const text = b => new TextDecoder().decode(b), siteIsOurs = async get => { const js = text((await get('sw.js')).b); return new RegExp(/^sfc-shell-v\d+/.exec(SHELL)[0] + '(?![\\w-])').test(js) && js.includes(SITE.build); };
function ownVersion(b) {   // an app.js from another release, as the content network may still hand out just after a deploy
  const js = text(b), m = /\bVERSION\s*=\s*["']([\d.]+)["']/.exec(js); if (m ? m[1] !== APP : !js.includes(APP)) throw new Error(`app.js is ${m ? m[1] : 'another version'}, not ${APP}`);
}
const bytes = async r => new Uint8Array(await r.arrayBuffer());
const builtAt = b => Date.parse((/"built":\s*"([^"]+)"/.exec(new TextDecoder().decode(b.subarray(0, 300))) || [])[1]);   // when a chart was put together (near its start)
async function newerKept(c, req, b) {   // the chart kept on this phone is newer than the one that came: a server of the content network can be minutes behind. (Never one from the future: it would stay for good)
  const r = await c.match(req, { ignoreSearch: true }), t = r ? builtAt(await bytes(r)) : NaN; return t > builtAt(b) && t < Date.now();
}
async function copyRest(c, from) { const o = await caches.open(from.k); for (const q of await o.keys()) if (q.url !== MARK && !await c.match(q)) { const r = await o.match(q); if (r) await c.put(q, r); } }   // what the set in use has beside
async function newSet(cur) {   // every file asked of the server (cache: 'no-cache'), so a new version never picks up old copies from the browser's HTTP cache; one the page has just downloaded is answered "not changed" and isn't sent twice
  const isPart = async k => await caches.has(k) && !!await (await caches.open(k)).match(PART);
  const k = cur ? (cur.k === SHELL ? SPARE : SHELL) : !await caches.has(SHELL) || await isPart(SHELL) ? SHELL : SPARE;   // never one that may be in use
  let c = await caches.open(k), drop = false; const part = await c.match(PART).then(r => r && r.json()).catch(() => null), age = part ? Date.now() - part.at : -1;
  if (age < 0 || age > 864e5) { await caches.delete(k); c = await caches.open(k); await setMark(c, { at: Date.now() }, PART); }
  const { get, size, alive, stop } = getter('no-cache'), before = (await caches.keys()).filter(n => n !== k && /^sfc-shell-v/.test(n)), big = ['app.js', ...FILES.filter(f => !PIC.test(f) && f !== 'app.js')], pics = FILES.filter(f => PIC.test(f));
  const put = (f, r, b) => c.put(at(f).href, plain(r, b)).catch(e => { drop = true; throw e; });   // a full phone: what was gathered goes, what is in use stays
  const old = async f => { for (const n of before) { const r = await (await caches.open(n)).match(at(f).href); if (r) return { r, b: await bytes(r) }; } return null; };
  const dataFile = async f => {   // on another site one that fails, stalls or is refused never holds back an update: the copy from before stays. With none (a first install) only a refused one is left out, and the app says so. Here a release has all its files, or waits
    const o = SITE.build && await old(f); if (!o) return get(f).catch(e => { if (refused(e)) return null; throw e; });
    const own = getter('reload', STALL * 5 / 6, alive); try { return await own.get(f); } catch (e) { return o; } finally { own.stop(); alive(); }   // (it gives up before the others would)
  };
  const work = async todo => {
    for (let f; (f = todo.shift());) {
      const had = await c.match(at(f).href); if (had && await right(f, await bytes(had))) continue;   // (here since a try that was cut short: still the right one?)
      if (f === 'data/app.json') { const r = await (await caches.open(DATA)).match(at(f).href, { ignoreSearch: true }); if (r) { await put(f, r, await bytes(r)); continue; } }   // (each opening asks for the day's chart anyway)
      if (PIC.test(f)) { const o = await old(f); if (o && o.b.length === await size(f)) { await put(f, o.r, o.b); continue; } }   // a picture or font of the same size is the same one: not fetched again
      const x = await (isData(f) ? dataFile(f) : get(f)); if (x) await put(f, x.r, x.b);
    }
  };
  try {
    for (const [list, n] of [[big, 3], [pics, 16]]) await Promise.all(Array.from({ length: n }, () => work(list)));   // the big ones a few at a time: what has arrived whole counts if the app is closed meanwhile
    drop = true;
    ownVersion(await bytes(await c.match(at('app.js').href)));
    const last = getter('reload'), ours = await siteIsOurs(last.get).catch(e => { drop = false; throw e; }).finally(last.stop);
    if (!ours) throw new Error('the site changed meanwhile');   // files of two releases, or an old copy on the way: the next check starts over
    if (cur) await copyRest(c, cur);
    await setMark(c, { n: cur ? cur.n + 1 : 1, at: Date.now(), ok: 0 }); await c.delete(PART);
  } catch (e) { if (drop) await caches.delete(k).catch(() => {}); throw e; } finally { stop(); }
}
// Once, 15 minutes or more after a set was stored, its code is compared with the site's: a file that was still the old one at the install is found then, whichever it was,
// and the whole set is replaced. The page that is open keeps the set it has; the next opening gets the new one.
let checking = null;
const recheck = () => checking || (checking = (async () => {
  const cur = await using(), age = cur ? Date.now() - cur.at : 0, coming = () => self.registration.installing || self.registration.waiting;   // coming: a new release, which takes over once this worker has nothing left to do
  if (cur && (cur.ok || (age >= 0 && age < RECHECK))) return;
  await new Promise(ok => setTimeout(ok, CALM)); if (coming()) return;
  const other = cur && (cur.k === SHELL ? SPARE : SHELL); if (other && await caches.has(other)) await caches.delete(other);
  const { get, size, stop } = getter('no-cache');
  try {
    if (!await siteIsOurs(get)) return;   // another release is out: its own install brings a whole set
    if (!cur) return await newSet(null);   // the phone cleared the files
    const c = await caches.open(cur.k), got = []; let same = true, pages = true;   // (a picture is compared by its size). pages: only pages differ
    for (const f of CODE) { if (coming()) return; const x = await get(f), hit = await c.match(at(f).href), h = hit && await bytes(hit); got.push(x); if (!h || h.length !== x.b.length || h.some((v, i) => v !== x.b[i])) { same = false; if (f !== './' && !/(\.html|(^|\/)[^/.]+)$/.test(f)) pages = false; } }
    const rest = FILES.filter(f => !CODE.includes(f)), look = async () => { for (let f; (f = rest.shift());) { const hit = await c.match(at(f).href), n = hit && PIC.test(f) ? await size(f) : 0; if (!hit || (n && n !== (await bytes(hit)).length)) { const x = await get(f).catch(e => { if (isData(f) && refused(e)) return null; throw e; }); if (x) { got.push(x); same = pages = false; } } } };
    await Promise.all(Array.from({ length: 6 }, look));
    if (same || (pages && cur.re)) return await setMark(c, { n: cur.n, at: cur.at, ok: 1 });   // re: this set came from here, and a page that still isn't the same is one the server writes anew each time
    ownVersion(got.find(x => x.f === 'app.js').b); if (!await siteIsOurs(get)) return;
    const k = cur.k === SHELL ? SPARE : SHELL; await caches.delete(k);
    try { const n = await caches.open(k); for (const x of got) await n.put(at(x.f).href, plain(x.r, x.b)); await copyRest(n, cur); await setMark(n, { n: cur.n + 1, at: Date.now(), ok: 0, re: 1 }); } catch (e) { await caches.delete(k); }
  } finally { stop(); }
})().catch(() => {}).finally(() => { checking = null; }));
// v0.23.1: a page's request is answered from every cache but the notifications' one, so the group keys in it are never served
// as a web address (every GitHub Pages site on this account shares the address's storage)
async function shellHit(req) { const cur = await using(), ks = await caches.keys(); for (const k of cur ? [cur.k, ...ks.filter(k => k !== cur.k)] : ks) if (k !== PUSH) { const hit = await (await caches.open(k)).match(req, { ignoreSearch: true }); if (hit) return hit; } return undefined; }   // v0.23: each code group's key and name, left here by the page while notifications are on, so a push can say who wrote what
const TILE_HOSTS = ['gis.charttools.noaa.gov', 'gis.ngdc.noaa.gov', 'basemap.nationalmap.gov'];   // not Esri's imagery: its terms allow offline use only through Esri's own packages, so its tiles are never kept

// install: the whole set, or nothing (the browser asks again at the next opening, and the version before stays in use, whole)
self.addEventListener('install', e => e.waitUntil(using().then(newSet).then(() => { usingP = null; takeOver(); return self.skipWaiting(); })));
// Chrome now and then forgets the request when the install ends while the page is still busy loading: the new worker then waits although nothing holds it. So it is made again a few times.
function takeOver() { for (const s of [1, 2, 4, 8, 15]) setTimeout(() => { if (self.registration.waiting) self.skipWaiting().catch(() => {}); }, s * 1000); }
// The days opened on this phone (the row of days, Play) lie beside the old version's files. A new version leaves the ones the saved lists still name where they are and takes
// only the rest away, so an update at the dock doesn't cost them before a trip. Nothing is copied: it needs no room, and one cut short has lost nothing (a page is answered from every version's cache).
const DAYS = /\/data\/temp-loop\/(main|baja|color|color-baja)\/\d{4}-\d\d-\d\d\.[a-f0-9]{16}\.json$/;
async function onlyDays(k, cur) {   // true: some are left
  const o = await caches.open(k), c = await caches.open(cur), d = await caches.open(DATA), lists = {}, go = []; let left = false;
  for (const q of await o.keys()) {
    const cut = q.url.lastIndexOf('/') + 1, dir = q.url.slice(0, cut); let keep = DAYS.test(new URL(q.url).pathname);
    if (keep && !(dir in lists)) { const r = await d.match(dir + 'index.json', { ignoreSearch: true }); lists[dir] = r ? await r.text() : ''; }
    keep = keep && lists[dir].includes(q.url.slice(cut)) && !await c.match(q);
    if (keep) left = true; else go.push(q);
  }
  if (left) await Promise.all(go.map(q => o.delete(q))); return left;
}
self.addEventListener('activate', e => e.waitUntil(Promise.all([caches.keys(), using()])   // drops old caches, including v0.1's opaque tile cache
  .then(([ks, cur]) => Promise.all(ks.filter(k => ![...(cur ? [cur.k] : [SHELL, SPARE]), DATA, TILES, KEEP, KEEP_ALL, OCR, PUSH].includes(k)).map(async k => { if (!cur || !/^sfc-shell-v/.test(k) || !await onlyDays(k, cur.k).catch(() => true)) await caches.delete(k); })))
  // v0.6.7 loads relief as JPEG: the old PNG relief tiles (about 10x bigger) will never be asked for again
  .then(() => caches.open(TILES)).then(c => c.keys().then(ks => Promise.all(ks.filter(r => r.url.includes('DEM_global_mosaic_hillshade') && r.url.includes('format=png')).map(r => c.delete(r)))))
  .catch(() => {})
  .then(() => self.clients.claim())));
// a copy served because the network failed is marked, so ↻ Refresh can say "no connection" instead of "up to date"
const saved = r => { if (!r) return r; const h = new Headers(r.headers); h.set('X-SFC-Saved', '1'); return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h }); };

const NO = new URL('sfc-no.json', location).href;   // there while the last word on the day's data was no
const DATA_WAIT = 9000;   // how long the data may take to start answering before the saved copy is used (the iPhone app waits the same)
async function trim(extra = 0) {   // oldest first
  const c = await caches.open(TILES), keys = await c.keys(), n = keys.length - MAX_TILES + extra;
  for (let i = 0; i < n && i < keys.length; i++) await c.delete(keys[i]);
}
let puts = 0, stalledAt = 0;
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
  // These names are reused across builds. Dated history files still use the cache first.
  if (/\/data\/(app|currents|curfc|pastcur|now|history|wind|bait|landings|kelp|baja|storms|daypass|daypass-baja|sea-height|accuracy|tides)\.json$/.test(u.pathname) ||
      /\/data\/temp-loop\/(main|baja|color|color-baja)\/index\.json$/.test(u.pathname) ||
      /\/data\/fine\/(main|baja-\d+-\d+)\.json$/.test(u.pathname) ||
      u.pathname.includes('/tiles/kelp/')) {   // newest data when online, last good copy offline (kelp: rebuilt weekly)
    // v0.18.4: the last good copy comes from the data cache first (the copy saved at install can be older), and a network that
    // hasn't answered in 9 seconds (a weak signal offshore) gives way to it, as in the iPhone app; the answer, if it ever comes,
    // still updates the saved copy for next time. With no saved copy there's nothing to fall back on, so it keeps waiting.
    const openFile = ['storms','accuracy','tides'].some(name => u.pathname === at('data/' + name + '.json').pathname);
    const last = async () => SITE.build && !openFile && await caches.open(DATA).then(c => c.match(NO)) ? undefined : caches.open(DATA).then(c => c.match(req, { ignoreSearch: true })).then(hit => hit || caches.match(req, { ignoreSearch: true })).then(saved);
    // O2: the answer counts once all of it is here. The 9 seconds start over with every piece that arrives, so a slow download gets through and one that stops doesn't.
    // Once one file has given way, the others asked for in the next minute wait 3 seconds; the day's chart always gets its 9 (the rest is asked for while it's still coming, and its next try is half a minute later).
    let done, t = 0; const answer = new Promise(ok => { done = ok; });
    const alive = () => { clearTimeout(t); t = setTimeout(() => last().catch(() => null).then(hit => { if (hit) { stalledAt = Date.now(); done(hit); } else t = setTimeout(() => done(Response.error()), STALL - DATA_WAIT); }), Date.now() - stalledAt < 60000 && !u.pathname.endsWith('/data/app.json') ? DATA_WAIT / 3 : DATA_WAIT); };
    alive();
    const net = fetch(req).then(async r => {
      const day = u.pathname.endsWith('/data/app.json'), told = no => caches.open(DATA).then(c => no ? c.put(NO, new Response('')) : c.delete(NO)).catch(() => {});
      if (r.status === 401 || r.status === 402) { if (SITE.build && day) await told(true); return r; }   // another site's server says sign in, or not in the plan: the app says so. The last good copy isn't lost, but no copy shows from now on, also with no signal, until the day's data comes again
      if (!r.ok) return await last() || r;   // a server hiccup (404/500 during a deploy) never replaces the last good copy
      alive(); const b = await readAll(r, alive);
      if (!good(u.pathname, r, b)) throw new Error('not the data');   // a login page, or an answer cut short: never kept
      if (SITE.build && day) await told(false);
      if (/\bno-store\b/i.test(r.headers.get('Cache-Control') || '')) return plain(r, b);
      const cp = plain(r, b), old = r.headers.get('X-SFC-Saved') != null; e.waitUntil(caches.open(DATA).then(async c => { const had = old && await c.match(req, { ignoreSearch: true }), day = async x => { try { return Date.parse((await x.json()).built) || 0; } catch (e) { return 0; } }; if ((!had || await day(plain(r, b)) > await day(had)) && !(u.pathname.endsWith('/data/app.json') && await newerKept(c, req, b))) await c.put(req, cp); }).catch(() => {})); return plain(r, b);   // (one the server itself calls old doesn't replace a newer one)
    }).catch(() => last().then(hit => hit || Response.error(), () => Response.error())).then(r => { clearTimeout(t); t = -1; done(r); });
    e.waitUntil(net);
    e.respondWith(answer);
    return;
  }
  if (u.pathname.includes('/data/past/')) return;   // the Log book's past-day files: asked fresh each time, used once, never kept (they'd fill the phone and hide updates)
  if (req.mode === 'navigate') { usingP = null; e.waitUntil(recheck()); }   // which set is in use is settled when a page opens, not in the middle of it
  if (LISTED.has(u.pathname)) {   // the app's own files: from the set in use, as it was stored. No set at all (the phone cleared it): all of them from the network
    e.respondWith(using().then(async cur => {
      if (!cur) return fetch(req);
      const c = await caches.open(cur.k), hit = await c.match(LISTED.get(u.pathname)); if (hit) return hit;
      e.waitUntil(setMark(c, { n: cur.n, at: 0, ok: 0 }).catch(() => {})); return fetch(req);   // one is gone: the set is made whole at the next opening
    }).catch(() => fetch(req)));
    return;
  }
  // Only dated chart files may be kept here with a private response. No-store always wins.
  const dated = DAYS.test(u.pathname);
  e.respondWith(shellHit(req).then(hit => {
    const net = fetch(req).then(r => {
      const policy = r.headers.get('Cache-Control') || '';
      if (r.ok && !/\bno-store\b/i.test(policy) && (dated || !/\bprivate\b/i.test(policy))) { const cp = r.clone(); e.waitUntil(readAll(cp, () => {}).then(async b => { if (good(u.pathname, r, b)) { const cur = await using(); if (cur) await (await caches.open(cur.k)).put(req, plain(r, b)); } }).catch(() => {})); } return r; }).catch(() => hit || Response.error());
    if (hit) e.waitUntil(net); return hit || net;
  }));
});

// ---------- notifications (v0.23): a new chat message or hot bite from a code group, with the app closed ----------
// The server sends the group's message still scrambled; it's unscrambled here with the group's key (left by the page in the
// "sfc-push" cache) to show who said what. Without the key (notifications just turned off, or the group left) it says only that
// something new came in. Every push shows a notification: browsers require it. Tapping one opens that chat, or the bite on the map.
const ub = s => Uint8Array.from(atob(String(s).replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
const clip = (s, n) => (typeof s === 'string' ? s : '').replace(/[\u0000-\u001f\u007f]+/g, ' ').trim().slice(0, n);
// the same name to a reader's eye (app.js has the same three lines)
const LOOKS = Object.fromEntries('ɑa ɡg ӏl ӀI вb нh аa еe оo рp сc уy хx іi јj ѕs һh ԁd ԛq ԝw кk мm тt АA ВB ЕE КK МM НH ОO РP СC ТT УY ХX ІI ЈJ ЅS αa οo ρp νv ιi κk υu χx ΑA ΒB ΕE ΖZ ΗH ΙI ΚK ΜM ΝN ΟO ΡP ΤT ΥY ΧX'.split(' ').map(x => [x[0], x[1]]));
const nameKey = (s, shape) => { const f = x => x.replace(/[\u0251\u0261\u0370-\u052f]/g, y => LOOKS[y] || y); const t = f(String(s || '').normalize('NFKC').replace(/[\s\u2800\p{Cf}\p{Default_Ignorable_Code_Point}]+/gu, '')); return f(shape ? t.replace(/[I1|]/g, 'l').replace(/[^L]/g, x => x.toLowerCase()) : t.toLowerCase()); };
const nameSame = (a, b) => nameKey(a) === nameKey(b) || nameKey(a, 1) === nameKey(b, 1);   // the second: a capital I or a 1 for an l, in any case but a capital L's (Ian isn't Lan)
async function pushNote(d) {
  if (!d || typeof d.g !== 'string' || !/^[\w-]{22}$/.test(d.g)) return { title: 'Saltwater Dashboard', body: 'Something new in your code group', tag: 'sfc', url: './' };
  const bite = d.k === 'bite', url = bite ? `./#bite=${d.g}${/^[\w-]{1,40}$/.test(d.id || '') ? ':' + d.id : ''}` : `./#chat=${d.g}`;
  let book = null, g = null; try { const r = await (await caches.open(PUSH)).match('push.json'); book = r && await r.json(); g = book && book.g[d.g]; } catch (err) { g = null; }
  const pal = !!g && g.f === 1;   // v0.30: a friend (g.n is their name): "Testpal: …", not as a group's
  const name = g ? clip(g.n, 40) || (pal ? 'Your friend' : 'Your group') : 'Your code group';
  // v0.23.1: each hot bite its own notification; a group's chat one notification that counts what came in
  const tag = bite ? `bite:${d.g}:${/^[\w-]{1,40}$/.test(d.id || '') ? d.id : 'x'}` : `chat:${d.g}`;
  let n = 1; if (!bite) try { const prev = await self.registration.getNotifications({ tag }); if (prev.length) n = ((prev[0].data && prev[0].data.n) || 1) + 1; } catch (err) { n = 1; }
  const out = { title: `${bite ? '🔥' : '💬'} ${name}${n > 1 ? ` · ${n} new` : ''}`, body: bite ? 'New hot bite' : 'New message', tag, url, n };
  if (pal) out.title = `${bite ? '🔥' : '💬'} Friend${n > 1 ? ` · ${n} new` : ''}`, out.body = `${bite ? 'New hot bite' : 'New message'} from ${name}`;   // (the words, below, read "Testpal: …")
  if (!g || book.w === false || typeof d.ct !== 'string' || typeof d.iv !== 'string') return out;   // w: off = the words stay in the app
  try {
    const key = await crypto.subtle.importKey('raw', ub(g.k), 'AES-GCM', false, ['decrypt']);
    const m = JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: ub(d.iv), additionalData: new TextEncoder().encode(bite ? d.g : `chat:${d.g}`) }, key, ub(d.ct))));
    // the member list's name for the sender. Not on the list the app left here: someone who joined since, by the name they typed, unless a member has it
    const ms = g.ms && typeof g.ms === 'object' ? g.ms : null, mid = typeof d.m === 'string' && /^[\w-]{16}$/.test(d.m) ? d.m : '';
    let by = clip((ms && mid && ms[mid]) || (pal ? g.n : ''), 40);
    if (!by) { by = clip(m.by, 30) || 'Someone'; if (ms && mid) by = `${Object.values(ms).some(n => nameSame(n, by)) ? 'Someone' : by} (new in the group)`; }
    if (bite) { const c = Math.round(+m.c) || 0; out.body = `${by}: ${clip(m.sp, 40) || 'Fish'}${c > 0 ? ' ×' + c : ''}${clip(m.note, 120) ? ' · ' + clip(m.note, 120) : ''}`; }
    else out.body = `${by}: ${m.g && typeof m.g === 'object' ? `📨 Invite to “${clip(m.g.n, 40) || 'a code group'}”` : clip(m.a && typeof m.x === 'string' ? m.x.replace(/ \(Not showing\?.*$/, '') : m.x, 240)}`;   // v0.30: a group invite from a friend reads as one, never its link (the group's key)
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
