/* SoCal Fish Charts: iPhone app support (Capacitor). On the website this file does nothing.

   Inside the app the page is served from the app itself (capacitor://localhost), where iOS runs no service worker, so this file
   does the service worker's jobs:
   - data files come from the live site (rebuilt every 2 hours); the last good copy is kept for no-signal days offshore, and the
     copy that shipped with the app is the last resort;
   - map and depth tiles are kept as you look at them (or when you tap Save offline) and reused without a connection; tiles from
     Save offline are kept ahead of ones you just scrolled past, and anything over a month old is refreshed when there's signal.
   It also adds what an app can do and a web page can't: the iPhone share sheet for exports, links in an in-app browser instead of
   replacing the app, light status-bar text on the navy header, the iPhone's own location service (one permission prompt instead of
   the web view's second, odd-looking one), and files inside the app for app.js's saved copy of your marks and log.
   Plugins are called through Capacitor's built-in bridge (Capacitor.nativePromise), so the page needs no build step. */
(() => {
  'use strict';
  const C = window.Capacitor;
  const on = !!(C && typeof C.isNativePlatform === 'function' && C.isNativePlatform() && typeof C.nativePromise === 'function');
  const N = window.SFCN = { on };
  if (!on) return;

  const SITE = N.site = 'https://kylenelson-git.github.io/socal-fish-charts/';
  const TILE_HOSTS = ['gis.charttools.noaa.gov', 'gis.ngdc.noaa.gov', 'basemap.nationalmap.gov'], DATA_WAIT = 9000;   // not Esri's imagery (its terms: offline only through Esri's own packages)
  // browsing keeps up to 3,000 tiles or 400 MB (oldest-used go first); Save offline tiles are exempt for 60 days
  const MAX_TILES = 3000, MAX_BYTES = 400 * 2 ** 20, PIN_MS = 60 * 864e5, FRESH_MS = 30 * 864e5, DAY = 864e5;
  const call = N.call = (plugin, method, opts = {}) => C.nativePromise(plugin, method, opts);
  document.documentElement.classList.add('native');

  // ---------- a small store for downloaded files (IndexedDB). iOS may clear it when the phone is full, so only things that can be
  // downloaded again live here; spots and the log get real files below.
  let dbP = null;
  const db = () => dbP || (dbP = new Promise((res, rej) => {
    const r = indexedDB.open('sfc-native', 1);
    r.onupgradeneeded = () => { const d = r.result; d.createObjectStore('data', { keyPath: 'u' }); d.createObjectStore('tiles', { keyPath: 'u' }).createIndex('t', 't'); };
    r.onsuccess = () => res(r.result); r.onerror = () => { dbP = null; rej(r.error); };
  }));
  const req = rq => new Promise((res, rej) => { rq.onsuccess = () => res(rq.result); rq.onerror = () => rej(rq.error); });
  async function get(store, u) { try { const d = await db(); return await req(d.transaction(store).objectStore(store).get(u)); } catch (e) { return null; } }
  async function put(store, u, b, extra) { try { const d = await db(), now = Date.now(); await req(d.transaction(store, 'readwrite').objectStore(store).put({ u, b, t: now, d: now, s: b.size || 0, ...extra })); return true; } catch (e) { return false; } }
  async function update(store, rec) { try { const d = await db(); await req(d.transaction(store, 'readwrite').objectStore(store).put(rec)); } catch (e) { /* not critical */ } }
  let puts = 0;
  async function trim() {   // over the limit: the least recently used tiles go first, except recent Save offline ones
    try {
      const d = await db(), s = d.transaction('tiles', 'readwrite').objectStore('tiles'), now = Date.now(), rows = []; let bytes = 0;
      await new Promise(res => { const c = s.index('t').openCursor(); c.onerror = () => res();
        c.onsuccess = () => { const x = c.result; if (!x) return res(); const v = x.value; if (!(v.p && now - v.p < PIN_MS)) { rows.push([x.primaryKey, v.s || 0]); bytes += v.s || 0; } x.continue(); }; });
      for (let i = 0, n = rows.length; i < rows.length && (n > MAX_TILES || bytes > MAX_BYTES); i++, n--) { s.delete(rows[i][0]); bytes -= rows[i][1]; }
    } catch (e) { /* storage trouble: tiles just download again */ }
  }
  N.kept = async urls => { const d = await db(), have = new Set(await req(d.transaction('tiles').objectStore('tiles').getAllKeys())); return urls.filter(u => have.has(u) || !TILE_HOSTS.includes(new URL(u, location.href).hostname)).length; };   // how many of these are really on the phone (the app's own tiles came with it)
  N.tileCount = async () => { try { const d = await db(); return await req(d.transaction('tiles').objectStore('tiles').count()); } catch (e) { return 0; } };

  // ---------- network: the service worker's jobs
  const net = window.fetch.bind(window);
  const saved = (b, t) => new Response(b, { status: 200, headers: { 'Content-Type': b.type || 'application/octet-stream', 'X-SFC-Saved': String(t || '') } });
  async function dataFile(rel, init) {   // newest from the live site, else the last good copy, else the one that shipped with the app
    const u = SITE + rel, ctl = new AbortController(); let timer = 0;
    const alive = () => { clearTimeout(timer); timer = setTimeout(() => ctl.abort(), DATA_WAIT); }; alive();   // the 9 seconds start over with every piece that arrives (as in sw.js): a slow download gets through, one that stops gives way to the saved copy
    try {
      const r = await net(u, { ...(init || {}), signal: ctl.signal });
      if (r.ok) {   // it counts once all of it is here and can be read: an answer cut short, or a login page, is never kept
        const type = r.headers.get('Content-Type') || 'application/json', got = []; alive();
        if (r.body && r.body.getReader) { const rd = r.body.getReader(); for (;;) { const { done, value } = await rd.read(); if (done) break; alive(); got.push(value); } } else got.push(await r.arrayBuffer());
        const b = new Blob(got, { type }); if (/\.json$/.test(rel)) JSON.parse(await b.text());
        put('data', u, b); return new Response(b, { status: 200, headers: { 'Content-Type': type } });
      }
    } catch (e) { /* no signal, or too slow to wait for */ } finally { clearTimeout(timer); }
    const hit = await get('data', u); if (hit) return saved(hit.b, hit.t);
    const r = await net(rel, init); return r.ok ? saved(await r.blob(), 0) : r;   // the copy that shipped with the app is as old as the app: marked saved, never taken for the site's answer
  }
  function keep(r, u, pin) {   // store a downloaded tile; every 200 new ones, check the limits
    if (r.ok && r.type !== 'opaque') r.clone().blob().then(b => put('tiles', u, b, pin ? { p: Date.now() } : {})).then(ok => { if (ok && ++puts % 200 === 0) trim(); }).catch(() => {});
  }
  async function tile(input, init, u) {   // the saved copy first (charts and relief barely change), else download it and keep it
    const pin = !!(init && init.sfcPin), hit = await get('tiles', u);
    if (hit) {
      const now = Date.now();
      if (now - (hit.d || hit.t) > FRESH_MS && navigator.onLine !== false) net(input, init).then(r => keep(r, u, pin || (hit.p && now - hit.p < PIN_MS))).catch(() => {});   // over a month old: refresh quietly
      else if (now - hit.t > DAY || (pin && !(hit.p && now - hit.p < DAY))) update('tiles', { ...hit, t: now, ...(pin ? { p: now } : {}) });   // mark as used (and saved)
      return saved(hit.b, hit.d || hit.t);
    }
    const r = await net(input, init); keep(r, u, pin);
    return r;
  }
  window.fetch = function (input, init) {
    const u = typeof input === 'string' ? input : input instanceof URL ? input.href : input && input.url;
    const method = String((init && init.method) || (input && typeof input === 'object' && input.method) || 'GET').toUpperCase();
    if (!u || method !== 'GET') return net(input, init);
    const rel = u.replace(/^\.\//, '');
    if (/^data\/[\w.-]+$/.test(rel)) return dataFile(rel, init);
    if (/^data\/past\/[\w./-]+$/.test(rel)) return net(SITE + rel, init);   // past days (the Log book's fill-in): from the live site, used once, not kept
    let host = ''; try { host = new URL(u, location.href).hostname; } catch (e) { /* not a URL */ }
    if (TILE_HOSTS.includes(host) && !/\/identify\b/.test(u)) return tile(input, init, u);
    return net(input, init);
  };

  // ---------- files inside the app ("DATA" is the app's Documents folder: part of the iPhone's own backup, never shown to anyone else)
  const D = 'DATA';
  N.write = (path, text) => call('Filesystem', 'writeFile', { path, data: text, directory: D, encoding: 'utf8', recursive: true });
  N.read = path => call('Filesystem', 'readFile', { path, directory: D, encoding: 'utf8' }).then(r => r.data);
  N.list = path => call('Filesystem', 'readdir', { path, directory: D }).then(r => (r.files || []).map(f => typeof f === 'string' ? f : f.name));
  N.remove = path => call('Filesystem', 'deleteFile', { path, directory: D });
  N.rename = (from, to) => call('Filesystem', 'rename', { from, to, directory: D, toDirectory: D });

  // ---------- the share sheet (an export goes through a temporary file); resolves false if you close it without sharing
  N.share = async ({ title, text, url, file }) => {
    const o = { title, dialogTitle: title };
    if (text) o.text = text;
    if (url) o.url = url;
    if (file) o.files = [(await call('Filesystem', 'writeFile', { path: 'share/' + file.name, data: file.text, directory: 'CACHE', encoding: 'utf8', recursive: true })).uri];
    try { await call('Share', 'share', o); return true; } catch (e) { if (/cancel/i.test(String((e && e.message) || e))) return false; throw e; }
  };
  N.open = url => call('Browser', 'open', { url }).catch(() => { location.href = url; });

  // ---------- links: web pages open in an in-app browser with a Done button, instead of replacing the app with no way back
  document.addEventListener('click', e => {
    const a = e.target && e.target.closest ? e.target.closest('a[href]') : null; if (!a) return;
    const href = a.getAttribute('href') || '';
    if (!href || href[0] === '#' || /^(javascript|blob|data):/i.test(href) || a.hasAttribute('download')) return;
    let u; try { u = new URL(href, location.href); } catch (x) { return; }
    if (u.protocol === location.protocol && u.host === location.host) {   // one of the app's own pages
      if (/\.html$/.test(u.pathname) && !/\/index\.html$/.test(u.pathname)) { e.preventDefault(); N.open(SITE + u.pathname.replace(/^\//, '') + u.hash); }   // the privacy page: the live copy
      return;
    }
    if (/^https?:$/.test(u.protocol)) { e.preventDefault(); N.open(u.href); }
  }, true);

  // ---------- location: the iPhone's own location service. In a web view, navigator.geolocation adds a second prompt
  // ("localhost would like to use your current location") on top of iOS's own, and can ask again later; the plugin asks once, as iOS.
  if (typeof C.nativeCallback === 'function') {
    const pos = p => ({ timestamp: p.timestamp, coords: { latitude: p.coords.latitude, longitude: p.coords.longitude, accuracy: p.coords.accuracy,
      altitude: p.coords.altitude ?? null, altitudeAccuracy: p.coords.altitudeAccuracy ?? null, heading: p.coords.heading ?? null, speed: p.coords.speed ?? null } });
    const err = e => { const m = String((e && (e.message || e.errorMessage)) || e || 'Location unavailable');
      return { code: /denied|permission|not authorized|disabled/i.test(m) ? 1 : /time ?out/i.test(m) ? 3 : 2, message: m, PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3 }; };
    const opts = o => ({ enableHighAccuracy: !!(o && o.enableHighAccuracy), timeout: (o && o.timeout) || 10000, maximumAge: (o && o.maximumAge) || 0 });
    // Receipt time cannot establish fix age. Report POSITION_UNAVAILABLE for
    // an undated fix, and preserve the observation time for each caller's age check.
    function deliver(p, ok, fail) {
      if (p?.coords && Number.isFinite(p.timestamp) && p.timestamp > 0) ok(pos(p));
      else if (fail) fail(err(null));
    }
    const geo = {
      getCurrentPosition(ok, fail, o) { call('Geolocation', 'getCurrentPosition', opts(o)).then(p => deliver(p, ok, fail), e => { if (fail) fail(err(e)); }); },
      watchPosition(ok, fail, o) { return C.nativeCallback('Geolocation', 'watchPosition', opts(o), (p, e) => { if (e) { if (fail) fail(err(e)); } else if (p && p.coords) deliver(p, ok, fail); }); },
      clearWatch(id) { if (id != null) call('Geolocation', 'clearWatch', { id: String(id) }).catch(() => {}); },
    };
    try { Object.defineProperty(navigator, 'geolocation', { value: geo, configurable: true }); } catch (e) { /* keep the web view's */ }
  }

  call('StatusBar', 'setStyle', { style: 'DARK' }).catch(() => {});
  // one line in the app's log: which web features this iPhone's web view offers (checked in the simulator build)
  console.log('[sfc] web view: ' + JSON.stringify({ secure: window.isSecureContext, caches: 'caches' in window, wakeLock: 'wakeLock' in navigator,
    share: 'share' in navigator, clipboard: !!(navigator.clipboard && navigator.clipboard.writeText), persist: !!(navigator.storage && navigator.storage.persist) }));
  // ask iOS to keep the saved tiles and data even when the phone runs low on space (the answer is logged; spots and log have files anyway)
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().then(ok => console.log('[sfc] storage kept when space is low: ' + ok)).catch(() => {});   // "DARK" means a dark background: white clock and battery
})();
